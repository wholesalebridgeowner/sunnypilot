"""Sensitivity around measured drive, not a camera or real-car replay."""
import numpy as np
from itertools import product
from plant import dynamics
from score import runs
def sim(k,begin,end):
 z=runs[k];a=z[(z[:,0]>=begin)&(z[:,0]<end)]
 cases=list(product([3,5,7,8],[.0638178,.092],[.2,.35],[.8,1.,1.2],[.75,1.25]))
 idx,mode=np.indices((len(cases),16)).reshape(2,-1)
 lag,gain,tau,stiff,feedback=np.array(cases)[idx].T
 lag=lag.astype(int)
 n=len(idx)
 row=np.arange(n)
 v0=a[:,8].mean()
 matrices=[dynamics(v0,tc,s) for tc,s in zip(tau,stiff)]
 F=np.stack([j[0] for j in matrices]);G=np.stack([j[1] for j in matrices])
 state=np.zeros((n,7)); integral=np.zeros(n)
 dz,x,b=(np.zeros((n,len(a)+10)) for _ in range(3))
 share=np.where(mode&8,.78,1)
 for j,line in enumerate(a,10):
  t,u,dec,d,w,e,i,f,v,roll,fac,out,y,lane,conf,shift,boost=line[:17]
  state=np.einsum('ijk,ik->ij',F,state)+G*(gain*dz[row,j-lag-1])[:,None]
  b[:,j]=v*state[:,1]; x[:,j]=state[:,6]
  # Same fitted 62 mph planner surrogate in all cases; extrapolated for curves.
  q=feedback*(-.20852*x[:,j-1]-.92306*(x[:,j-1]-x[:,j-6])/.5+.27772*b[:,j-1])
  R=1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2
  # Inputs positive right, torque and simulated motion positive left.
  err=d-q-w+b[:,j]-np.where(mode&4,shift,0.)
  small=np.where(mode&2,.5+np.clip(abs(err)-.3,0,.5),1.)
  P=err*R*share*small
  base=d-w-shift
  P0=base*R*.78*(.5+np.clip(abs(base)-.3,0,.5))
  integral+=.03*R*(share*err-.78*base)
  friction=.1*(np.clip(err/.3,-1,1)-np.clip(base/.3,-1,1))
  change=-.5*(P-P0+integral-q+friction-np.where(mode&1,0.,boost))
  dz[:,j]=np.clip(u+change,-1,1)-u
 shape=(len(cases),16,len(a))
 offset=x[:,10:].reshape(shape)
 motion=b[:,10:].reshape(shape)
 fail=(abs(offset).max(-1)>.75)|(abs(motion).max(-1)>.75)
 assert np.max(abs(offset[:,15]))<1e-9
 return a,a[:,13]+100*offset,fail
if __name__=='__main__':
 for key,lo,hi,turn,finish,sign in [('bend',1,34,6,21,-1),('bend',30,55,35,45,-1),('bend',82,132,88,115,1),('am',960,1140,960,1140,1),('pm',20717,21017,20717,21017,1)]:
  a,lane,fail=sim(key,lo,hi)
  time=a[:,0]
  print(key,turn,'mode failed/96, median range cm, inside peak, opposite exit peak, cases improving both')
  inside=(time>=turn)&(time<finish)
  exit=(time>=finish)&(time<finish+13)
  use=inside|exit
  pp=np.ptp(lane[:,:,use],axis=-1)
  ip=np.max(lane[:,:,inside]*sign,axis=-1)
  op=np.max(-lane[:,:,exit]*sign,axis=-1) if exit.any() else ip*0
  for m in [15,0,14,13,11,7]:
   good=~fail[:,m]
   print(m,fail[:,m].sum(),np.round(np.median(np.stack([pp,ip,op])[:,good,m],axis=1),1) if good.any() else 'invalid',
     np.sum(good&(ip[:,m]<ip[:,15]-.01)&(op[:,m]<op[:,15]-.01)))
