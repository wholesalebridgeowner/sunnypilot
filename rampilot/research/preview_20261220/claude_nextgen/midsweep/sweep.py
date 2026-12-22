"""Offline incremental sensitivity study. No vehicle interfaces.
Run with python sweep.py /path/to/decoded_log_directory
Directory needs read_local.py, schema/ and r472_31 ... r472_40 (zstd).
Uses the fitted plant_45_now.npz from the sibling sim directory.
"""
import os
from pathlib import Path
import sys
import numpy as np
from scipy.signal import detrend

def extract(path):
    sys.path.insert(0, str(path))
    os.chdir(path)
    from read_local import read
    data = {k: [] for k in ['carState','controlsState','carControl','carOutput','drivingModelData','livePose','liveParameters']}
    for j in range(31,41):
        for e in read('r472_'+str(j)):
            k=e.which()
            if k not in data or not e.valid: continue
            x=getattr(e,k)
            if k=='carState':
                v=[x.vEgo,x.leftBlinker or x.rightBlinker or x.steeringPressed or x.brakePressed]
            elif k=='controlsState':
                if x.lateralControlState.which()!='torqueState':continue
                q=x.lateralControlState.torqueState
                v=[q.error,q.p,q.i,q.f,q.desiredLateralAccel,q.saturated]
            elif k=='carControl':v=[x.latActive,-x.actuators.torque]
            elif k=='carOutput':v=[-x.actuatorsOutput.torqueOutputCan/350]
            elif k=='liveParameters':v=[x.roll*9.81]
            elif k=='livePose':v=[x.angularVelocityDevice.z,x.angularVelocityDevice.valid and x.inputsOK and x.sensorsOK and x.posenetOK]
            else:
                m=x.laneLineMeta
                v=[-(m.leftY+m.rightY)/2,min(m.leftProb,m.rightProb),str(x.meta.laneChangeState)!='off']
            data[k].append([e.logMonoTime/1e9,*v])
    data={k:np.array(v) for k,v in data.items()}
    t=np.arange(max(x[0,0] for x in data.values()),min(x[-1,0] for x in data.values()),.01)
    good=np.ones(len(t),bool)
    def sample(k):
        x=data[k]
        i=np.clip(np.searchsorted(x[:,0],t,'right')-1,0,len(x)-1)
        good[t-x[i,0]>.12]=False
        return x[i,1:].T
    v,driver=sample('carState')
    err,p,i,f,des,sat=sample('controlsState')
    active,req=sample('carControl')
    sent,=sample('carOutput')
    bank,=sample('liveParameters')
    yaw,valid=sample('livePose')
    lane,conf,lc=sample('drivingModelData')
    good &= (driver+lc+sat==0)&(active*valid>0)&(v*2.23694>=45)&(v*2.23694<=float(os.getenv("MAX_MPH","55")))&(abs(des)<.6)
    # Nonoverlapping clips, 5 s settling plus 20 s scoring. Keep weak lines.
    idx=[]; j=0
    while j+2500<=len(t):
        if good[j:j+2500].all():idx.append(j);j+=2500
        else:j+=1
    assert idx
    print('clips, seconds from segment 31:',np.round(np.array(idx)*.01,2))
    return np.stack([np.stack([x[j:j+2500] for j in idx],axis=1) for x in
                     (v,err,p,i,f,des,req,sent,bank,yaw*v,lane,conf)])

def rms(x,lo,hi):
    y=detrend(x[500:],axis=0)
    f=np.fft.rfftfreq(len(y),.01)
    return np.sqrt(2*np.sum(abs(np.fft.rfft(y,axis=0)[(f>=lo)&(f<hi)])**2,axis=0))/len(y)

def sweep(data,plant,kh=1.1,ky=.5,delay_shift=0):
    v,err,p,i,f,des,req,sent,bank,ay,lane,conf=data
    # Rows 0-6 vary K0 only. Rows 7-12 vary both parameters.
    frac=np.r_[np.arange(7)/6,np.arange(1,7)/6][:,None]
    share=np.r_[np.full(7,.78),.78+.22*np.arange(1,7)/6][:,None]
    k0=.7+.3*frac
    K,delay,s,F,B=plant
    delay=int(round(delay))+delay_shift
    shape=(len(k0),v.shape[1])
    zero=np.zeros(shape)
    x=zero+ay[0];z=zero.copy(); dh=zero.copy();dy=zero.copy();di=zero.copy()
    past=[zero]*delay;plan=[zero]*6;poses=[zero]*8
    change=zero; bias=zero; echo=zero
    out=[]
    def scale(e,k):return k+(1-k)*np.clip((abs(e)-.3)/.5,0,1)
    for j in range(len(v)):
        speed=v[j]
        mult=1+(np.interp(speed,[0,10,20,30],[15,13,10,5])/speed)**2
        target=plan.pop(0)
        if j%5==0:change=poses[0]
        # Linearized wheel response, fast pose with slow bias correction.
        bias=bias+.01/3.01*((x-x[0])-change-bias)
        raw=err[j]/mult
        e=raw+target-change-bias
        dp=mult*(share*scale(e,k0)*e-.78*scale(raw,.7)*raw)
        di=di+.003*mult*(share*e-.78*raw)
        delta=(dp+di+target)/2+.05*(np.clip(e/.3,-1,1)-np.clip(raw/.3,-1,1))
        u=np.clip(req[j]+delta,-1,1)
        if j%2==0:
            desired=np.round(u*350)/350
            new=echo+np.clip(desired-echo,-6/350,6/350)
            echo=new-new[0]+sent[j]
        past.append(echo-sent[j])
        drive=sent[max(0,j-delay)]+past.pop(0)
        dx=(K*drive-(x-bank[j])-s*z)/B
        z=z+.01*dx*(1-np.clip(z*np.sign(dx)*s/F,-1,1))
        x=x+.01*dx
        da=x-x[0]
        poses.pop(0);poses.append(da)
        dh-=.01*da;dy+=.01*dh
        plan.append(kh*dh+ky*dy)
        out.append(np.stack([lane[j]-dy,ay[j]+da,u,dy.copy()]))
    off,motion,u,path=np.array(out).transpose(1,0,2,3)
    assert np.allclose(off[:,0],lane) and np.allclose(u[:,0],req,atol=.00001)
    assert np.isfinite(path).all()
    slow=rms(off,.06,.24)*100
    quick=rms(motion,.25,.7)*100
    jitter=rms(u,.75,1.5)*100
    print('K0 share slow_cm quick_cm/s2 jitter_x100 slow_wins quick_up jitter_up max_abs_path_delta_cm')
    for a in range(len(k0)):
        vals=[np.median(y[a]) for y in (slow,quick,jitter)]
        counts=[sum(slow[a]<slow[0]),sum(quick[a]>quick[0]),sum(jitter[a]>jitter[0])]
        print('%.2f %.4f %.3f %.3f %.3f %d %d %d %.2f'%(k0[a,0],share[a,0],*vals,*counts,100*np.max(abs(path[:,a]))))

if __name__=='__main__':
    plant=np.load(Path(__file__).resolve().parent.parent/'sim/plant_45_now.npz')['p']
    data=extract(Path(sys.argv[1]).resolve())
    print("median abs P reconstruction error",round(float(np.median(abs(data[2]-.546*data[1]))),7))
    print("median abs sign-adjusted request minus (P+I+F) over 2",round(float(np.median(abs(data[6]-(data[2]+data[3]+data[4])/2))),6))
    print('median mph',np.round(np.median(data[0],axis=0)*2.23694,2))
    print('fraction confidence below .7',np.round(np.mean(data[-1]<.7,axis=0),2))
    for case in [(1.1,.5,0),(.8,.35,-5),(1.4,.65,5)]:
        print('heading, position, delay shift (ticks)',case)
        sweep(data,plant,*case)
