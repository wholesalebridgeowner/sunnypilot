"""Offline steering residual optimization. No hardware I/O."""
import numpy as np
from functools import lru_cache

@lru_cache(None)
def feedback(delay=7, horizon=25):
    # Columns are position, velocity, acceleration, pending relative commands,
    # prior trim, then a sequence of five future trims held for 0.5 s each.
    count = 4+delay
    eye = np.eye(count+5)
    pos,vel,acc = eye[:3]
    last = eye[count-1]
    cost=[]
    for k in range(horizon):
        j=k-delay
        u=eye[3+k] if j<0 else eye[count+j//5]
        pos=pos+.1*vel+.005*acc
        vel=vel+.1*acc
        acc=.75*acc+.25*.72*u
        cost.extend([pos/.18,vel/.15,acc/.22])
    for u in eye[count:]:
        cost.extend([u/.035,(u-last)/.025])
        last=u
    H=np.array(cost)
    return -np.linalg.lstsq(H[:,count:],H[:,:count],rcond=None)[0][0]

class Preview:
    def __init__(self,n):
        self.x,self.vel,self.a,self.bias,self.trim,self.energy,self.mean=np.zeros((7,n))
        self.stamp=np.full(n,-np.inf)

    def step(self,stamp,lane,acc,hist,good,mode):
        dt=stamp-self.stamp
        fresh=(dt>.2)&(dt<.8)
        dv=(lane-self.x)/np.where(fresh,dt,1)
        self.vel=np.where(fresh,.5*self.vel+.5*dv,self.vel)
        self.x=lane
        self.stamp=stamp
        u=hist[:,-1]
        self.mean=.965*self.mean+.035*u
        self.bias=.97*self.bias+.03*acc
        self.a=.75*self.a+.25*(acc-self.bias)
        self.energy=.95*self.energy+.05*abs(self.vel)
        # Predict incremental acceleration from changes already sent relative
        # to the steering command just reaching the actuator.
        pending=hist[:,1:]-hist[:,0:1]
        pending=np.where((mode==1)[:,None],pending,0.)
        features=np.column_stack((lane,self.vel,self.a,pending,self.trim))
        opt=features@feedback()
        strength=np.clip(self.energy/.075,0,1)
        target=np.where(good & (mode!=0),strength*np.clip(opt,-.055,.055),0)
        # Only back off a transient. Prevent extra effort or reversal.
        transient=u-self.mean
        target=np.clip(target,np.minimum(-.4*transient,0),np.maximum(-.4*transient,0))
        self.trim+=np.clip(target-self.trim,-.004,.004)
        self.trim=np.clip(self.trim,np.minimum(-.4*transient,0),np.maximum(-.4*transient,0))
        return self.trim
