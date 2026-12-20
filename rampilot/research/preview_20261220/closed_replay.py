"""Offline paired perturbation experiment. No runtime dependencies or outputs."""
import csv
from itertools import product
import numpy as np
from scipy.signal import butter, sosfiltfilt, find_peaks
from controller.plant import dynamics
from paired_replay import ROOT, fit_reference
from response_forecast import adapt, DT
from shadow_preview import compare_preview

MODES = ('dec7','dec18','current','v4','ifc','combined','no_extra','no_pose')
GRID = list(product((3,5,7,8),(.0638178,.092),(.2,.35),(.8,1.2),(.75,1.25)))
# Development clips, sign into curve. Separate score windows from approach.
CLIPS = [('bend',1,34,6,21,-1),('bend',30,55,35,45,-1),
         ('bend',82,132,88,115,1),('am',1020,1140,None,None,0),
         ('pm',20717,21017,None,None,0),('dec',47985,48017,None,None,0)]


def pending(u, model, speed, wheel):
    """Vectorized queued_targets + yaw relaxation including wheel-to-yaw lag.
    Integrate residual displacement relative to current yaw, never absolute yaw.
    """
    w = y = angle = distance = 0.
    history = list(wheel-wheel[-1])
    for j in range(10):
        next_y = y + (model.coupling*history[-1-model.yaw_lag]-y)*(-np.expm1(-DT/model.yaw_tau))
        da = .5*(next_y+y)*DT/speed
        distance += speed*DT*np.sin(angle+.5*da)
        angle += da
        y = next_y
        demand = u[:, min(-1,j-model.delay-1)]-u[:, -model.delay-2]
        w = w + (model.gain*demand-w)*(-np.expm1(-DT/model.wheel_tau))
        history.append(w)
    return y, distance


def road_change(cam, now, v):
    if cam is None:
        return 0.
    rows = compare_preview(now,v,cam,horizons=(0.,1.))
    k0,k1 = [r['camera_curvature'] for r in rows]
    return 0. if None in (k0,k1) else (k1-k0)*v*v


def simulate(a, ref, grid=GRID, road=None, frozen_plan=False):
    """Reference trajectory plus deviations, held disturbances. Calibrate only
    on the independent prefix. Adapt on recorded background before each decision.
    """
    idx,mode = np.indices((len(grid),len(MODES))).reshape(2,-1)
    lag,gain,tau,stiff,fb = np.array(grid)[idx].T
    n = len(idx)
    pairs = [dynamics(a[0,8],tc,s) for tc,s in zip(tau,stiff)]
    F,G = [np.stack(v) for v in zip(*pairs)]
    state = np.zeros((n,7))
    integ = np.zeros(n)
    row = np.arange(n)
    lag = lag.astype(int)
    delta,x,b,sent = (np.zeros((n,len(a)+12)) for _ in range(4))
    old = a.shape[1]==18
    fit = ref
    weight = np.clip((34.9-a[0,8])/3.6,0.,1.)
    for i,line in enumerate(a):
        j = i+12
        t,u,_,d,w,_,_,_,v,roll,_,out,y,_,_,shift,boost = line[:17]
        if old:
            shift = np.clip(-v*y-w,-.5,.5)
        if i>=300 and i%50==0:
            z = a[i-300:i]
            hist = np.column_stack((z[:,0],z[:,8],z[:,11],-z[:,4],z[:,12],z[:,9]))
            fit = adapt(hist,z[-1,0],ref)
        state = np.einsum('ijk,ik->ij',F,state)+G*(gain*delta[row,j-lag-1])[:,None]
        x[:,j],b[:,j] = state[:,6],v*state[:,1]
        q = fb*(-.20852*x[:,j-1]-.92306*(x[:,j-1]-x[:,j-6])/.5+.27772*b[:,j-1])
        if frozen_plan:
            q *= 0
        R = 1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2
        target = np.clip((34.9-v)/3.6,0.,1.)
        weight += np.clip(target-weight,-.2,.2)
        pose = np.where(mode==3,weight,np.isin(mode,[2,4,5,6]).astype(float))
        share = np.where(mode==7,.78,1-.22*pose)
        err = d-q-w+b[:,j]-pose*shift
        if i>=11:
            # The last returned output is t-1. Do not read this tick's sent value.
            dy,_ = pending(sent[:,j-11:j],fit,v,-a[i-11:i,4])
            future = road_change(road(t,v) if road else None,t,v)
            # One error replacement before P, I and friction. No command overlay.
            err += np.where(mode==4,dy,np.where(mode==5,dy-future,0.)).clip(-.15,.15)
        base = d-w-(0. if old else shift)
        scale = lambda e: .5+np.clip(abs(e)-.3,0,.5)
        share0 = 1. if old else .78
        prop = err*share*np.where(mode==0,1.,scale(err))-base*share0*(1. if old else scale(base))
        integ += .03*R*(share*err-share0*base)
        friction = .1*(np.clip(err/.3,-1,1)-np.clip(base/.3,-1,1))
        extra = (1.-np.isin(mode,[0,6])-float(not old))*boost
        change = -.5*(R*prop+integ-q+friction+extra)
        # Rate envelope on changes about recorded output, then absolute bound.
        delta[:,j] = delta[:,j-1]+np.clip(change-delta[:,j-1],-30/350,30/350)
        sent[:,j] = np.clip(out+delta[:,j],-1,1)
        delta[:,j] = sent[:,j]-out
    shape = (len(grid),len(MODES),len(a))
    dx,db,z = [r[:,12:].reshape(shape) for r in (x,b,sent)]
    assert np.max(abs(dx[:,0 if old else 2]))<1e-8
    fail = (np.max(abs(dx),-1)>.75)|(np.max(abs(db),-1)>.75)
    return a[:,13]+100*dx,a[:,12]*a[:,8]+db,z,fail


def band(z,l,h):
    return np.std(sosfiltfilt(butter(3,[l,h],fs=10,btype='bandpass',output='sos'),z)[...,20:-20],-1)


def metrics(a,result,start,end,sign):
    lane,ay,torque,fail = result
    t = a[:,0]
    values = dict(rms_cm=np.sqrt(np.mean(lane**2,-1)),range_cm=np.ptp(lane,-1),
                  peak_cm=np.max(abs(lane),-1),weave_cm=band(lane,.06,.23),
                  jitter_cmss=100*band(ay,.75,1.5),yaw_fast_deg=np.rad2deg(band(ay/a[:,8],.25,.7)),
                  torque_fast=350*band(torque,.25,.7),sat_pct=100*np.mean(abs(torque)>=.999,-1))
    def turns(u):
        return sum(len(find_peaks(k*u,prominence=.025,distance=3)[0]) for k in (-1,1))*600/len(u)
    values['reversals_min'] = np.apply_along_axis(turns,-1,torque)
    if sign:
        inward = lane*sign
        entry = (t>=start)&(t<start+3)
        sustain = (t>=start+3)&(t<end)
        exit_ = t>=end
        approach = np.median(inward[...,t<start],-1)
        values.update(entry_cm=inward[...,entry].max(-1)-approach,
                      sustained_cm=inward[...,sustain].mean(-1),
                      exit_opposite_cm=(-inward[...,exit_]).max(-1))
        stable = np.lib.stride_tricks.sliding_window_view(abs(inward[...,exit_]-approach[...,None])<=10,20,-1).all(-1)
        values['settle_s'] = np.where(stable.any(-1),stable.argmax(-1)*DT,np.nan)
    return values


def paired_counts(writer,label,res,base):
    lane,ay,_,fail = res
    jitter = band(ay,.75,1.5)
    extent = np.ptp(lane,axis=-1)
    peak = np.max(abs(lane),axis=-1)
    for lag in sorted(set(g[0] for g in GRID)):
        rows = np.array([g[0]==lag for g in GRID])
        for k,name in enumerate(MODES):
            good = rows & ~fail[:,k] & ~fail[:,base]
            better = (extent[:,k]<extent[:,base]-.01)&(peak[:,k]<=peak[:,base])&(jitter[:,k]<=jitter[:,base])
            writer.writerow([label,name,lag/10,sum(rows),sum(rows&fail[:,k]),sum(good),sum(good&better)])


def delay_file(f):
    wr = csv.writer(f,lineterminator='\n')
    wr.writerow('clip model input_delay_s total failed paired range_down_peak_jitter_not_up'.split())
    return wr


if __name__=='__main__':
    runs = np.load(ROOT/'controller/outputs.npz')
    ref = fit_reference(np.load(ROOT/'controller/traces.npz'))
    with open('closed_results.csv','w',newline='') as f,open('delay_grid.csv','w',newline='') as delays:
        dw = delay_file(delays)
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow('clip model failed total metric valid median min max'.split())
        for key,lo,hi,start,end,sign in CLIPS:
            z = runs[key]
            a = z[(z[:,0]>=lo)&(z[:,0]<hi)]
            res = simulate(a,ref)
            fail = res[-1]
            paired_counts(dw,key+str(lo),res,0 if key=='dec' else 2)
            print(key,lo,fail.sum(0),flush=True)
            for metric,v in metrics(a,res,start,end,sign).items():
                for k,name in enumerate(MODES):
                    good = v[~fail[:,k],k]
                    good = good[np.isfinite(good)]
                    stats = np.round([np.median(good),good.min(),good.max()],5) if len(good) else ['']*3
                    writer.writerow([key+str(lo),name,sum(fail[:,k]),len(GRID),metric,len(good),*stats])
