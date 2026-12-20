import numpy as np
from itertools import product
from scipy.signal import butter,sosfiltfilt
d=np.load("morning.npz")
a=d["today"];w=d["weights"]
tr=np.load("training.npz");X=tr["X"];Ytr=tr["Y"]
coef=np.linalg.solve(X.T@X+np.eye(80),X.T@Ytr)
cases=list(product([1.46,1.86,2.2],[2,3,4],[.35,.65],[0,.25]))
G,L,H,F=np.array(cases).T[:,:,None]
def run(x,specs):
 T,V,O,D,M,P,U,Yaw,OK,Lane,Conf,GPS,pose=x.T
 R=1+(np.interp(V,[0,10,20,30],[15,13,10,5])/V)**2
 def prop(e):return .78*e*(.5+np.clip(abs(e)-.3,0,.5))
 assert np.max(abs(R*prop(D-M)-P))<.001 and min(OK)>0 and max(np.diff(T))<.13
 Z=np.zeros((len(cases),len(specs),len(T)));B=np.zeros_like(Z);pred=np.zeros_like(Z)
 strength,rate,prior,shape=np.array(specs).T
 sm=0.;sm2=0.;energy=0.;noise=0.;prev=0.;gate=0.
 for k in range(8,len(T)):
  past=Z[np.arange(len(cases)),:,k-L[:,0].astype(int)]
  B[...,k]=(1-H)*B[...,k-1]+H*G*past
  hist=O[k-6:k+1]+Z[...,k-7:k]
  pred[...,k]=np.diff(hist,axis=-1)[...,::-1]@w
  pending=pred[...,k-7:k+1][...,::-1]@np.array([.08,.08,0,0,0,0,.06,.1])
  def cmd(adj):return .5*R[k]*(prop(D[k]-M[k]-adj)-prop(D[k]-M[k]))-F*adj
  if k<41:continue
  history=np.concatenate((O[k-39:k+1]+Z[...,k-40:k],pose[k-39:k+1]+B[...,k-40:k]*57.29578/V[k-40:k]),axis=-1)
  now,near,far=np.moveaxis(history@coef,-1,0)
  energy+=.045*(abs(now)-energy)
  noise+=.08*(abs(hist[...,-1]-hist[...,-2])-noise)
  gate+=.08*(np.clip((energy-.01)/(.045+noise*2),0,1)-gate)
  gate=np.where(shape==5,.75,gate)
  after=near+np.where(shape==5,.75,gate)*(far-near)
  trim=-np.sign(now)*np.maximum(0,abs(now)-np.maximum(0,np.sign(now)*after))
  adj=gate*strength*np.where(shape==0,trim,np.where(shape==1,(after-now)*.5,-.15*(now+(np.where(shape==5,3,shape)-2)*.5*(after-now))))
  sm=sm+rate*(adj-sm);sm2=sm2+rate*(sm-sm2)
  Z[...,k]=np.clip(U[k]+cmd(B[...,k]+pending*prior)+sm2,-1,1)-U[k]
 return B,Z
def band(x):
 f=np.fft.rfft((x-x.mean(-1,keepdims=True))*np.hanning(160))*np.sqrt(2/.375)/160
 return np.stack([np.linalg.norm(f[...,i:j],axis=-1) for i,j in [(1,4),(4,12),(12,25)]],-1)
def ref():
 b=d['ref']
 for hi in [64,67]:
  starts=[]
  for i in range(len(b)-160):
   x=b[i:i+160]
   if starts and i<starts[-1]+160:continue
   if x[:,8].min() and x[:,10].min()>.65 and np.max(np.diff(x[:,0]))<.13 and 60<=x[:,11].mean()<=hi and max(abs(x[:,7]))<1.5:starts.append(i)
  z=np.stack([b[i:i+160] for i in starts])
  print('Dec7',hi,len(z),z[:,:,11].mean(1).round(2),np.median(band(z[:,:,7]*z[:,:,11]/2.23694*np.pi/1.8),0).round(3),np.median(np.ptp(z[:,:,9],axis=1)))
def block(start,end,specs):
 x=a[(a[:,0]>=start-10)&(a[:,0]<end)]
 B,Z=run(x,specs)
 T,V,O,D,M,P,U,Y,OK,Lane,Conf,GPS,pose=x.T
 y=Y*GPS/2.23694*np.pi/1.8
 ix=np.searchsorted(T,start)
 for off in (0,40,80):
  js=np.array([j for j in range(ix+off,len(T)-159,160) if min(Conf[j:j+160])>.65 and max(abs(Y[j:j+160]))<1.5 and 60<=np.mean(GPS[j:j+160])<=64])
  if not len(js):continue
  jj=js[:,None]+np.arange(160)
  yield off,band((y+100*B)[...,jj]),band((U+Z)[...,jj]),band(y[jj]),band(U[jj]),T[js],np.ptp(Lane[jj],axis=1)
def stats(v,b):return np.median((v/b-1)*100,axis=-2)
