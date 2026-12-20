import numpy as np
from itertools import product
from scipy.signal import find_peaks, butter,sosfiltfilt
d=np.load('sunday.npz');a=d['today']
w=d['weights']
tr=np.load('training.npz');X=tr['X'];Ytr=tr['Y']
coef=np.linalg.solve(X.T@X+1.*np.eye(X.shape[1]),X.T@Ytr)
cases=list(product([1.46,1.86,2.2],[2,3,4],[.35,.65],[0,.25]))
G,L,H,F=np.array(cases).T[:,:,None]
names=['null','prior adaptive','early release','2x release','4x release','oracle 200ms','oracle 400ms','forecast 200ms','forecast 400ms','combined 400ms']
def simulate(a):
 T,V,O,D,M,P,U,Yaw,OK,Lane,Conf,GPS=a.T
 R=1+(np.interp(V,[0,10,20,30],[15,13,10,5])/V)**2
 def prop(e):return .78*e*(.5+np.clip(abs(e)-.3,0,.5))
 assert np.max(abs(R*prop(D-M)-P))<.001 and min(OK)>0 and max(np.diff(T))<.13
 Z=np.zeros((len(cases),len(names),len(T)));B=np.zeros_like(Z);pred=np.zeros_like(Z)
 # Noncausal diagnostic only. Pull the declining portion of a slow correction forward.
 wave=sosfiltfilt(butter(3,[.06,.23],fs=10,btype='bandpass',output='sos'),O)
 slow=fast=D[0];bias=O[0]
 for k in range(len(T)):
  slow+=.1*(D[k]-slow);fast+=.4*(D[k]-fast)
  straight=max(abs(slow),abs(fast))<.24
  bias+=(O[k]-bias)/30
  if k<8:continue
  past=Z[np.arange(len(cases)),:,k-L[:,0].astype(int)]
  B[...,k]=(1-H)*B[...,k-1]+H*G*past
  hist=O[k-6:k+1]+Z[...,k-7:k]
  pred[...,k]=np.diff(hist,axis=-1)[...,::-1]@w
  pending=pred[...,k-7:k+1][...,::-1]@np.array([.08,.08,0,0,0,0,.06,.1])
  if not straight:
   pending[:]=0
   if abs(fast)-abs(slow)<-.06:pending[:,1]=pred[:,1,k]*.12
  pending[:,0]=0
  def cmd(adj):return .5*R[k]*(prop(D[k]-M[k]-adj)-prop(D[k]-M[k]))-F*adj
  base=cmd(B[...,k]);delta=cmd(B[...,k]+pending)-base
  # Only trim the growing predicted correction relative to a running bias.
  dev=U[k]+base[:,2:5]-bias
  delta[:,2:5]=-np.sign(dev)*np.clip(-np.sign(dev)*delta[:,2:5]*[1,2,4],0,abs(dev))
  for i,h in [(5,2),(6,4)]:
   s=np.sign(wave[k])
   delta[:,i]=-s*max(0,abs(wave[k])-max(0,s*wave[min(k+h,len(T)-1)]))
  prior=delta[:,9].copy();delta[:,7:]=0
  if k>=41:
   # Forecast from already observed output and yaw. Smooth the change over time.
   history=np.concatenate((O[k-39:k+1]+Z[:,7:,k-40:k],Yaw[k-40:k]+B[:,7:,k-40:k]*57.29578/V[k-40:k]),axis=-1)
   forecast=history@coef
   now=forecast[:,:,0];after=np.stack([forecast[:,0,1],forecast[:,1,2],forecast[:,2,2]],axis=1)
   trim=-np.sign(now)*np.maximum(0,abs(now)-np.maximum(0,np.sign(now)*after))
   if k==41: sm=trim
   sm=sm+.35*(trim-sm)
   delta[:,7:]=sm;delta[:,9]+=prior
  Z[...,k]=np.clip(U[k]+base+delta,-1,1)-U[k]
 assert np.max(abs(B[:,0]))<1e-10 and np.max(abs(Z[:,0]))<1e-10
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
def test(start,end):
 x=a[(a[:,0]>=start-10)&(a[:,0]<end)]
 B,Z=simulate(x);T,V,O,D,M,P,U,Y,OK,Lane,Conf,GPS=x.T
 y=Y*GPS/2.23694*np.pi/1.8
 m=y+B*100
 ix=np.searchsorted(T,start)
 print('interval',start,end,'GPS',GPS[ix:].mean().round(2),'duration',len(T[ix:])/10)
 for off in (0,40,80):
  js=np.array([j for j in range(ix+off,len(T)-159,160) if min(Conf[j:j+160])>.65 and max(abs(Y[j:j+160]))<1.5])
  if not len(js):continue
  jj=js[:,None]+np.arange(160)
  def change(v,b):return np.median(100*(band(v[...,jj])/band(b[jj])-1),axis=-2)
  delta=change(m,y);cmd=change(Z+U,U)
  if off==0:print("absolute combined",np.median(np.median(band(m[:,-1,jj]),axis=1),axis=0).round(3))
  print('offset',off,len(js),'recorded',np.median(band(y[jj]),0).round(3),'lane cm',np.median(np.ptp(Lane[jj],axis=1)).round(2))
  for i in range(1,len(names)):
   q=delta[:,i]
   print(names[i],np.median(q,0).round(3),'all improve',sum((q<0).all(1)),'range',q.min(0).round(2),q.max(0).round(2),'cmd',np.median(cmd[:,i],0).round(2))
 def slow(v):return sosfiltfilt(butter(3,[.06,.23],fs=10,btype='bandpass',output='sos'),v)[...,ix:-30]
 s=slow(m);deltas=100*(s.std(-1)/slow(y).std()-1)
 print('continuous slow % median/min/max',np.percentile(deltas,[50,0,100],axis=0).round(3))
 print('peak counts median', [np.median([sum(len(find_peaks(sign*v,prominence=10,distance=30)[0]) for sign in [-1,1]) for v in mode]) for mode in s.transpose(1,0,2)])
 # Compare nearby maxima on same direction lobes in sent output. 
 u=slow(O+Z);orig=slow(O)
 pairs=[];amplitude=[]
 for sign in [-1,1]:
  for j in find_peaks(sign*orig,prominence=50/350,distance=30)[0]:
   if j<12 or j+12>=len(orig):continue
   z=sign*u[...,j-10:j+11]
   pairs.append((z.argmax(-1)-10)*100)
   amplitude.append(z.max(-1)/(sign*orig[j])*100-100)
 print("sent peaks",len(pairs),"median shift ms",np.median(pairs,axis=(0,1)),"percent earlier",np.mean(np.array(pairs)<0,axis=(0,1)).round(3)*100,"amplitude %",np.median(amplitude,axis=(0,1)).round(2))
 print('max change in normalized torque',np.max(abs(Z),axis=(0,2)).round(3))
if __name__=='__main__':
 ref()
 test(960,1140)
 test(1200,1315)
