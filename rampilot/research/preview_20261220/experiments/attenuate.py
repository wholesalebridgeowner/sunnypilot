"""Offline research only. Fit a signed five-sample pulse from modeled future responses."""
import numpy as np
import replay as rp
from policy import fit,train
from closed import samples,late,grid

def kernel(delay,gain,alpha,friction):
 # Linearize for small corrections at a constant 62 mph.
 D=np.zeros(32);B=D.copy();Z=D.copy();vel=0
 for k in range(32):
  lag=int(delay);w=delay-lag
  B[k]=(1-alpha)*B[k-1]+gain*alpha*((1-w)*Z[k-lag]+w*Z[k-lag-1])
  vel+=.1*B[k-1];D[k]=D[k-1]+.1*vel
  q=beta@np.array([D[k-1],(D[k-1]-D[k-6])/.5,B[k-1]])
  Z[k]=.5*q+(.205+friction)*(q-B[k])+(k<5)
 return np.r_[D[:26]/.1,B[:26]/.1]

def features(lane,yaw,torque,req):
 # Most recent lane observations only. Input is normalized, signed left positive.
 return np.stack([(lane[:,-1]-lane.mean(1))/12,(lane[:,-1]-lane[:,-6])/6,(lane[:,-1]-lane[:,-11])/12,
 yaw[:,-1]/.2,yaw[:,-5:].mean(1)/.2,yaw[:,-10:].mean(1)/.2,
 (torque[:,-1]-torque.mean(1))/.12,(torque[:,-1]-torque[:,-6])/.1,
 req[:,-1]/.15,req[:,-5:].mean(1)/.15],1)
beta=fit()
def fit_pulse():
 r=np.load('today.npz')['lane']
 rows=[];futures=[]
 for _,start,end in train:
  for x in samples(start,end):
   for k in range(95,230,2):
    history=x[k-39:k+1]
    l=r[np.searchsorted(r[:,0],history[:,0],'right')-1,1]
    rows.append(features(l[None,:],history[None,:,12],history[None,:,2],history[None,:,3])[0])
    fut=x[k:k+26]
    futures.append(np.r_[(fut[:,9]-l.mean())/10,np.radians(fut[:,7])*fut[:,1]/.1])
 K=np.stack([kernel(*case[:4]) for case in grid([3.5,4,6])])
 # Penalize a large change to the recorded command.
 y=-np.array(futures)@K.mean(0)/(np.mean(np.sum(K*K,1))+5/.05**2)
 X=np.array(rows)
 return np.linalg.solve(X.T@X+len(X)*.1*np.eye(X.shape[1]),X.T@y)
coef=fit_pulse()
def pulse(lane,yaw,torque,req,mode):
 pred=features(lane,yaw,torque,req)@coef
 dev=torque[:,-1]-torque.mean(1)
 return np.where(mode==1,np.clip(-np.sign(dev)*pred,0,.35*abs(dev))*np.sign(dev),.15*dev)
