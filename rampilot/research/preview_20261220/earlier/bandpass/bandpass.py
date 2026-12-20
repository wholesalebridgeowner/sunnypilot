"""Offline signal replay, Python 3, NumPy and SciPy. No vehicle or network access."""
import numpy as np
from itertools import product
from scipy.signal import butter, freqz,group_delay,tf2ss,lfilter
d=np.load('comparison.npz')
day,seg,start,mph,lane=d['meta'].T
lat,v,des,wheel,shift,cmd,raw,p=d['signals'].transpose(2,0,1)
old=3/3.01
base=(np.array([old,-old]),np.array([1.,-old]))
def cascade(x,y):return tuple(np.convolve(i,j) for i,j in zip(x,y))
def filters(fc,order,lower):
 a=old if lower==0 else (1-np.tan(np.pi*lower/100))/(1+np.tan(np.pi*lower/100))
 lp=butter(order,fc,fs=100) if fc else ([1],[1])
 rel=cascade(lp,([a/old,-a],[1,-a])) if lower else lp
 full=cascade(lp,([a,-a],[1,-a]))
 return rel,full
def timing(rel):
 f=np.arange(4,12)/16
 _,h=freqz(*rel,worN=f,fs=100)
 _,gd=group_delay(rel,w=f,fs=100)
 return -np.angle(h)*1000/(2*np.pi*f),gd*10
# Map the 100Hz difference equation to a 10Hz grid, assuming linear variation
# between logged samples. No future samples beyond the current output time.
def stepper(tf):
 A,B,C,D=tf2ss(*tf);B=B.ravel();C=C.ravel()
 L=np.zeros_like(B);R=L.copy()
 for k in range(1,11):
  L=A@L+B*(1-k/10); R=A@R+B*k/10
 A10=np.linalg.matrix_power(A,10)
 # state is just after the last input. Output at current time uses state before input.
 pre=C@np.linalg.matrix_power(A,9)
 l=r=0.
 for k in range(1,10):
  z=C@np.linalg.matrix_power(A,9-k)@B
  l+=z*(1-k/10);r+=z*k/10
 r+=D.item()
 def update(s,last,x):
  y=sum(c*a for c,a in zip(pre,s))+l*last+r*x
  state=[sum(c*a for c,a in zip(row,s))+b*last+e*x for row,b,e in zip(A10,L,R)]
  return state,y
 return [0.]*len(B),update
def band(x):
 f=np.fft.rfft((x-x.mean(-1,keepdims=True))*np.hanning(160))*np.sqrt(2/.375)/160
 return np.stack([np.linalg.norm(f[...,i:j],axis=-1) for i,j in [(1,4),(4,12),(12,25)]],-1)
def upfilter(x,tf):
 line=(x[:,1:]-x[:,:-1])[:,:,None]*np.arange(10)/10+x[:,:-1,None]
 return lfilter(*tf,np.c_[line.reshape(len(x),-1),x[:,-1]],axis=-1)[:,::10]
def replay(spec,off=5,lo=75,hi=82,part='main'):
 rel,full=filters(*spec)
 sel=((start-off)%160==0)&(mph>=lo)&(mph<=hi)
 ref=sel&(day==7)
 ix=sel&(day==19)
 if part=='matched':ix&=np.isin(np.arange(len(day)),np.load('paired.npy'))
 if part=='other':ix&=((seg<51)|(seg>54))
 if part=='early':ix&=seg<45
 if part=='late':ix&=seg>=45
 if part=='clean':ix&=(np.max(abs(shift),axis=1)<.49)&(start>5)
 V=v[ix];v2=V**2;S=shift[ix];U=cmd[ix];Y=lat[ix];D=des[ix];W=wheel[ix]
 alt=upfilter(S/v2,rel)*v2
 if part=='direct':
  gap=raw[ix]/v2-raw[ix,:1]/v2[:,:1]
  alt=S+(upfilter(gap,full)-upfilter(gap,base))*v2
 cases=list(product([1.46,1.86,2.2],[2,3,4],[.35,.65],[0,.25],[0,2]))
 gain,lag,alpha,extra,delay=np.array(cases).T[:,:,None]
 n=np.arange(len(cases));Z=np.zeros((len(cases),*U.shape));B=np.zeros_like(Z)
 def prop(e):return .78*e*(.5+np.clip(abs(e)-.3,0,.5))
 E=D-W-S
 state,advance=stepper(full);prev=0
 for i in range(160):
  u=Z[n,:,i-lag[:,0].astype(int)]
  B[:,:,i]=(1-alpha)*B[:,:,i-1]+alpha*gain*u
  turn=B[:,:,i];wh=B[n,:,i-delay[:,0].astype(int)]
  gap=(turn-wh)/v2[:,i]
  state,delta=advance(state,prev,gap);prev=gap
  change=wh+np.clip(alt[:,i]+delta*v2[:,i],-.5,.5)-S[:,i]
  z=.5*(1+25/v2[:,i])*(prop(E[:,i]-change)-prop(E[:,i]))-extra*change
  Z[:,:,i]=np.clip(U[:,i]+z,-1,1)-U[:,i]
 if spec[0]==0:
  print('null error',np.max(abs(B)))
  assert np.max(abs(B))<.00001
 def measure(x,dx):
  return np.median(100*(band(x+dx)/band(x)-1),axis=1)
 diff=measure(Y,B*100);commands=measure(U,Z)
 # relative timing near 0.5 Hz from pooled steering command spectra
 def spectrum(x):
  return np.fft.rfft((x-x.mean(-1,keepdims=True))*np.hanning(160),axis=-1)[...,7:10]
 cross=spectrum(U+Z)*spectrum(U).conj()
 lagms=-1000*np.angle(cross.sum(1))/(2*np.pi*np.arange(7,10)/16)
 mild=np.max(abs(B),axis=(1,2))<.5
 print("command phase ms .4375,.5,.5625",np.median(lagms,0).round(1),"small perturbations",sum(mild),np.median(diff[mild],0).round(2),"meander min",round(diff[mild,1].min(),2))
 phase,gd=timing(rel)
 print(spec,part,off,'windows',ix.sum(),'paired',np.median(diff,0).round(2),'both',sum((diff[:,1:]<0).all(1)),'cmd',np.median(commands,0).round(2),'phase ms',phase[[0,4,-1]].round(1),'group ms',gd[[0,4,-1]].round(1))
 if off==5 and part=='main':
  print('Dec7',ref.sum(),np.median(band(lat[ref]),0).round(3),'recorded',np.median(band(Y),0).round(3),'sim',np.median(np.median(band(Y+100*B),1),0).round(3),'range',diff.min(0).round(2),diff.max(0).round(2))
if __name__=='__main__':
 for spec in [(0,1,0),(.6,1,1/3),(.8,1,1/3),(.8,1,0),(1,1,0),(1.5,1,0),(2,1,0),(1,2,0),(1.5,2,0),(1,1,.25),(1,1,1/3),(1.5,1,1/3)]:
  replay(spec)
