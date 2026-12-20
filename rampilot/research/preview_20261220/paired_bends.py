"""Private exports only. Run with Claude's preview_adapter on PYTHONPATH.
No coordinates or per-frame rows written. Clock is monotonic seconds.
"""
from pathlib import Path
import sys
import csv
import numpy as np
from controller.src.now_rampilot_bend_strength import BendStrength
from paired_replay import ROOT,fit_reference
from closed_replay import MODES,simulate,metrics,delay_file,paired_counts
from response_forecast import forecast
from shadow_preview import compare_preview


def last(a,t,limit):
    i = np.searchsorted(a[:,0],t,side='right')-1
    if np.any(i<0) or np.max(t-a[i,0])>limit:
        raise ValueError('missing stream')
    return a[i]


def prepare(z,plans,o,old):
    from preview_adapter import from_path_poly,observation
    t = o+np.arange(-60,121)*.1
    c = last(z['carState'],t,.18)
    ctrl = last(z['controlsState'],t,.18)
    cc = last(z['carControl'],t,.18)
    out = last(z['carOutput'],t,.18)[:,1]
    pose = last(z['livePose'],t,.31)
    lp = last(z['liveParameters'],t,.39)
    fac = last(plans['fac'],t,.39)[:,1]
    lane = last(z['drivingModelData'],t,.65)
    poly = last(plans['poly'],t,.65)
    v = c[:,1]
    d,w = -ctrl[:,1],-ctrl[:,2]
    R = 1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2
    shift = d-w-ctrl[:,6]/R
    extra = BendStrength(2.)
    boost = []
    cams = {}
    for j,now in enumerate(t):
        for _ in range(10):
            b = extra.update(True,v[j],d[j],9.81*lp[j,3],fac[j],False)
        boost.append(b)
        p = poly[j]
        if p[0]==lane[j,0] and now-p[0]<=.2:
            sample = from_path_poly(p[0],p[1:6],p[6:])
            cam = observation(sample,lane[j,2],np.arange(0.,3.31,.05))
            if cam and compare_preview(now,v[j],cam,horizons=(0.,1.))[-1]['camera_curvature'] is not None:
                cams[now] = cam
    # Same schema as controller/outputs, with unused masks padded.
    a = np.column_stack((t,cc[:,1],cc[:,1],d,w,ctrl[:,6],ctrl[:,5],0*t,v,
                         lp[:,3],fac,out,pose[:,1],100*lane[:,1],lane[:,2],
                         shift,boost,np.zeros((len(t),1 if old else 16))))
    flags = (int(np.sum(cc[:,2]==0)),int(np.sum(c[:,4]!=0)),int(np.sum(c[:,5]!=0)),
             int(np.sum(lane[:,4]!=0)),int(np.sum(ctrl[:,4]!=0)),int(np.sum(pose[:,5]==0)))
    return a,cams,flags


def evaluate(folder,anchors):
    ref = fit_reference(np.load(ROOT/'controller/traces.npz'))
    with open('bend_checks.csv','w',newline='') as f,open('bend_grid.csv','w',newline='') as out,open('bend_delays.csv','w',newline='') as delays:
        dw = delay_file(delays)
        wr = csv.writer(f,lineterminator='\n')
        grid = csv.writer(out,lineterminator='\n')
        wr.writerow(('pair drive mph max_mph fade_target confidence approach_left_cm range_cm peak_in_cm '
                     'in_from_approach_cm exit_out_cm previews eligible inactive pressed blink change saturated '
                     'bad_pose pending_1s_cm lane_prediction_rmse_cm hold_rmse_cm').split())
        grid.writerow('pair drive mode failed total metric valid median min max'.split())
        for drive in ('46b','433'):
            z = dict(np.load(folder/(drive+'.npz')))
            plans = dict(np.load(folder/('plan'+drive+'.npz')))
            for label,now,earlier,sign,duration in anchors:
                o = now if drive=='46b' else earlier
                a,cams,flags = prepare(z,plans,o,drive=='433')
                t = a[:,0]-o
                x = a[(t>=0)&(t<12)]
                approach = np.mean(a[(t>=-3)&(t<0),13])
                inside = np.max(x[x[:,0]<o+duration,13]*sign)
                outside = np.max(-sign*x[x[:,0]>=o+duration,13])
                v = x[:,8]
                history = np.column_stack((a[:,0],a[:,8],a[:,11],-a[:,4],a[:,12],a[:,9]))
                e = []
                for j in range(60,len(a)-10):
                    cam = cams.get(a[j,0])
                    if cam is None:
                        continue
                    # Zero initial heading proxy. Compare with persistence on the same camera timestamps.
                    pred = forecast(history,a[j,0],ref,cam,offset=a[j,13]/100,steps=10)
                    e.append([pred['path'][-1,0]*100-a[j,13],pred['path'][-1,0]*100-a[j+10,13],a[j,13]-a[j+10,13]])
                rms = np.sqrt(np.mean(np.square(e),axis=0)) if e else [np.nan]*3
                wr.writerow([label,drive,*np.round([v.mean()*2.23694,max(v)*2.23694,
                             np.clip((34.9-v)/3.6,0.,1.).mean(),min(x[:,14]),approach,
                             np.ptp(x[:,13]),inside,inside-sign*approach,outside],3),
                             len(e),len(a)-70,*flags,*np.round(rms,3)])
                res = simulate(a,ref,road=lambda stamp,speed:cams.get(stamp))
                paired_counts(dw,label+'-'+drive,res,0 if drive=='433' else 2)
                fail = res[-1]
                for metric,vv in metrics(a,res,o,o+duration,sign).items():
                    for k,name in enumerate(MODES):
                        good = vv[~fail[:,k],k]
                        good = good[np.isfinite(good)]
                        stats = np.round([np.median(good),good.min(),good.max()],4) if len(good) else ['']*3
                        grid.writerow([label,drive,name,sum(fail[:,k]),len(fail),metric,len(good),*stats])


if __name__=='__main__':
    # private CSV (no header): label,46b monotonic,433 monotonic,sign,entry-to-exit seconds
    with open(sys.argv[2]) as f:
        anchors = [(name,float(a),float(b),int(s),float(d)) for name,a,b,s,d in csv.reader(f)]
    evaluate(Path(sys.argv[1]),anchors)
