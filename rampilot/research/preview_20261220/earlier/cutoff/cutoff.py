"""Offline, recorded-trajectory sensitivity analysis. No device interface."""
import numpy as np
from scipy.signal import lfilter
from itertools import product
d=np.load('comparison.npz')
day,seg,start,mph,lane=d['meta'].T
lat,v,des,wheel,shift,cmd,raw,p=d['signals'].transpose(2,0,1)
old=3/3.01
k=np.tan(np.pi/300)
new=(1-k)/(1+k)
def response(a,period):
 z=np.exp(-2j*np.pi*.01/period)
 return abs(a*(1-z)/(1-a*z))
for period in [.7,1,1.4,2,3,5,10,20]:
 print('period',period,'old/new',*[round(response(a,period),5) for a in (old,new)])
assert abs(response(new,3)/response(new,.02)-1/np.sqrt(2))<1e-10
def bands(x):
 f=np.fft.rfft((x-x.mean(-1,keepdims=True))*np.hanning(160))*np.sqrt(2/.375)/160
 return np.stack([np.linalg.norm(f[...,i:j],axis=-1) for i,j in [(1,4),(4,12),(12,25)]],-1)
def compare(off=5,lo=75,hi=82,method='ratio',part='all',a=new):
 sel=((start-off)%160==0)&(mph>=lo)&(mph<=hi)
 ref=sel&(day==7)
 ix=sel&(day==19)
 if part=='wind':ix&=(seg>=51)&(seg<=54)
 if part=='other':ix&=((seg<51)|(seg>54))
 if part=='early':ix&=seg<45
 if part=='late':ix&=seg>=45
 if part=='clean':ix&=(np.max(abs(shift),axis=1)<.49)&(start>5)
 V=v[ix];v2=V**2;S=shift[ix];U=cmd[ix];Y=lat[ix];D=des[ix];W=wheel[ix]
 # Evaluate 100 Hz filter on linearly interpolated curvature, then sample back at 10 Hz.
 def high(x,aa,bb):
  line=(x[:,1:]-x[:,:-1])[:,:,None]*np.arange(10)/10+x[:,:-1,None]
  interp=np.c_[line.reshape(len(x),-1),x[:,-1]]
  return lfilter(aa,bb,interp,axis=-1)[:,::10]
 # Hnew / Hold cancels the shared DC zero; applies to inferred gyro contribution.
 if method=='ratio':
  alt=high(S/v2,np.array([1,-old])*a/old,[1,-a])*v2
 else:
  def hp(b):return high(raw[ix]/v2-raw[ix,:1]/v2[:,:1],[b,-b],[1,-b])*v2
  alt=S+hp(a)-hp(old)
 alt=np.clip(alt,-.5,.5)
 if a==old:alt=S
 delta=alt-S
 cases=list(product([1.46,1.86,2.2],[2,3,4],[.35,.65],[0,.25],[0,2]))
 gain,lag,alpha,extra,delay=np.array(cases).T[:,:,None]
 n=np.arange(len(cases))
 Z=np.zeros((len(cases),*U.shape));B=np.zeros_like(Z);bias=0
 def prop(e):return .78*e*(.5+np.clip(abs(e)-.3,0,.5))
 E=D-W-S
 for i in range(160):
  u=Z[n,:,i-lag[:,0].astype(int)]
  B[:,:,i]=(1-alpha)*B[:,:,i-1]+alpha*gain*u
  turn=B[:,:,i];wh=B[n,:,i-delay[:,0].astype(int)]
  bias=a**10*bias+(1-a**10)*(turn-wh)
  change=delta[:,i]+turn-bias
  z=.5*(1+25/v2[:,i])*(prop(E[:,i]-change)-prop(E[:,i]))-extra*change
  Z[:,:,i]=np.clip(U[:,i]+z,-1,1)-U[:,i]
 def measure(x,dx):
  base=bands(x);cand=bands(x+dx)
  return np.median(base,axis=0),np.median(cand,axis=1),np.median(100*(cand/base-1),axis=1)
 base,sim,diff=measure(Y,B*100)
 if a==old:
  assert abs(B).max()<1e-12
  return
 print(off,lo,hi,method,part,'n',sum(ix),sum(ref),'Dec7',np.median(bands(lat[ref]),axis=0).round(3),'today',base.round(3),'sim',np.median(sim,0).round(3))
 print('paired %',np.median(diff,0).round(2),'min/max',diff.min(0).round(2),diff.max(0).round(2),'both',sum((diff[:,1:]<0).all(1)),'cmd%',np.median(measure(U,Z)[2],0).round(2),'max delta',round(abs(Z).max(),3))
compare(a=old)
for off in [5,45,85]:compare(off)
compare(method='direct')
for part in ['clean','early','late']:compare(part=part)
compare(lo=62,hi=86)
for part in ['wind','other']:compare(part=part)
