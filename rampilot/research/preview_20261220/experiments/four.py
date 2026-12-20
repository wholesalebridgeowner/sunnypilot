"""Offline, relative replay on derived telemetry. No vehicle interface."""
import numpy as np
from itertools import product
from physics import dynamics
from replay import band
from policy import fit
data=np.load('four.npz')
beta=fit()
cases=list(product([3,5,7,8],[.06381780666,.092],[.2,.35],[.8,1.,1.2]))
def simulate(w,prior,origin,decay=1200,cases=cases,modes=range(16),integrate=True):
    # S: preserve stiffness, T: learned torque, V: vibration, A: response scaling
    n=len(w)
    shape=(len(cases),len(modes),n)
    cc,mm,ii=np.indices(shape).reshape(3,-1)
    lag,gain,tau,stiff=np.array(cases)[cc].T
    lag=lag.astype(int)
    mode=np.array(list(modes))[mm]
    S,T,V,A=[(mode&j)>0 for j in (1,2,4,8)]
    row=np.arange(len(ii))
    speed=np.round(w[:,95:,11].mean(1)/2.23694,1)
    models=[dynamics(speed[i],t,f) for i,t,f in zip(ii,tau,stiff)]
    F=np.array([a for a,b in models]);G=np.array([b for a,b in models])
    state=np.zeros((len(row),7))
    z,x,b,hist,resp=[np.zeros((len(row),255)) for _ in range(5)]
    bias,low,vib,vertical,integral,trend,slow,ys,us,yrms,urms,adjust=np.zeros((12,len(row)))
    sf=2629*(322493*1.7072-400554*2.1728)/(3.88**2*322493*400554)
    for k in range(255):
        t,v,out,d,m,p,u,y,ok,l,conf,gps,st,roll,fac,fr,wheel,vert,valid,temp,delay=w[ii,k].T
        if k>=95:
            force=gain*z[row,k-lag-1]
            state=np.einsum('ijk,ik->ij',F,state)+G*force[:,None]
            x[:,k]=state[:,6]
            b[:,k]=v*state[:,1]
        q=beta[0]*x[:,k-1]+beta[1]*(x[:,k-1]-x[:,k-6])/.5+beta[2]*b[:,k-1]
        # Shift the inferred wheel measurement only, never the physical tires.
        new=st+S*(prior-1)*np.exp(-np.maximum(t-origin,0)/decay)
        a0=sf*v*v/st
        a1=sf*v*v/new
        delta=(wheel+9.81*roll)*(a1-a0)/(1-a1)
        if k==0:
            bias=delta.copy();vertical=vert.copy();low=m-wheel;trend=out.copy()
        bias+=(delta-bias)*.1/3.1
        # Reduce rapid gyro contribution only in vertically disturbed intervals.
        vertical+=.15*(vert-vertical)
        vib+=.12*(abs(vert-vertical)-vib)
        shift=m-wheel+b[:,k-1]
        low+=.45*(shift-low)
        atten=.55*V*np.clip((vib-.035)/.085,0,1)
        measured=m+b[:,k]+bias-atten*(shift-low)
        # Adapt to filtered motion per command using past observations only.
        hist[:,k]=out+z[:,k-1]
        resp[:,k]=np.deg2rad(y)*gps/2.23694+b[:,k]
        if k>10:
            us+=.25*(hist[:,k-10]-us)
            ys+=.25*(resp[:,k-2]-ys)
            trend+=.035*(us-trend)
            slow+=.035*(ys-slow)
            urms+=.04*((us-trend)**2-urms)
            yrms+=.04*((ys-slow)**2-yrms)
            target=np.clip(.7/np.sqrt((yrms+.001225)/(urms+.0025))-1.0,-.18,.18)
            adjust+=.06*(target-adjust)
        if k<95: continue
        e0=d-m
        e=d+q-measured
        R=1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2
        def prop(err):
            return R*.78*err*(.5+np.clip(abs(err)-.3,0,.5))
        factor=np.where(T&(valid>0),fac,2.)
        friction=np.where(T&(valid>0),fr,.05)
        friction_delta=factor*friction*np.clip(e/.3,-1,1)-.1*np.clip(e0/.3,-1,1)
        if integrate:integral+=.03*.78*R*(e-e0)
        cmd=(2*u+q+prop(e)-prop(e0)+integral+friction_delta)/factor
        cmd+=A*adjust*(cmd-trend)
        z[:,k]=np.clip(cmd,-1,1)-u
    def view(a):return a[:,95:].reshape(*shape,160)
    off=view(x)
    motion=view(resp)*100
    lane=off*100+w[:,95:,9]
    fail=(np.max(abs(off),axis=-1)>.75)|(np.max(abs(view(b)),axis=-1)>.75)
    levels=np.concatenate([band(motion),np.ptp(lane,axis=-1)[...,None],band(view(z)+w[:,95:,2])],axis=-1)
    return levels,fail,view(z)
def score(name,prior,origin,**kw):
    w=data[name]
    L,f,z=simulate(w,prior,origin,**kw)
    assert np.max(abs(z[:,0]))<1e-10
    print(name,prior,len(w),'slow fast jitter range torqueSlow fast jitter')
    for j in range(L.shape[1]):
        a=L[:,j]
        change=100*(a/L[:,0]-1)
        print(j,'levels',np.round(np.median(a,axis=(0,1)),4),'paired%',np.round(np.median(change,axis=(0,1)),2),
              'slow range%',np.round(np.percentile(np.median(change[:,:,0],1),[0,100]),3),
              'fails',f[:,j].sum(),'both',np.sum((np.median(a[:,:,2],1)<=1.1863)&(np.median(a[:,:,3],1)<=30.7104)))
if __name__=='__main__':
    score('morning',1.3872391,144)
    score('smooth',1.07626235,18677)
    score('later',1.3872391,144,modes=[0,1,2,4,8,15])
    for prior,d in [(1,1200),(1.3872391,1e10),(1.3872391,300)]:
        score('morning',prior,144,decay=d,modes=[0,1])
    score('morning',1.3872391,144,modes=[0,1,2,4,8,15],integrate=False)
