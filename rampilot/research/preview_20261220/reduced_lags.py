"""Lower-rate diagnostic. Does not infer sub-sample delays or CAN acknowledgements."""
import csv
import sys
from pathlib import Path
import numpy as np
from stage_lags import peaks,butter,sosfiltfilt
from paired_bends import last


def estimate(z):
    c = z['carState']
    results = []
    filt = butter(2,[.18,.7],fs=10,btype='bandpass',output='sos')
    for start in np.arange(c[0,0]+1,c[-1,0]-20,20):
        t = start+np.arange(200)/10
        try:
            car = last(c,t,.18)
            cc = last(z['carControl'],t,.18)
            sent = last(z['carOutput'],t,.18)
            pose = last(z['livePose'],t,.31)
            lane = last(z['drivingModelData'],t,.65)
            ctrl = last(z['controlsState'],t,.18)
        except ValueError:
            continue
        if (min(car[:,1])<20 or car[:,4:6].any() or not cc[:,2].all() or
            lane[:,4].any() or not pose[:,5].all() or np.std(cc[:,1])<.012):
            continue
        x = sosfiltfilt(filt,[cc[:,1],sent[:,1],car[:,2],pose[:,1],lane[:,1],ctrl[:,1]])
        results.append([peaks(x[i],x[j],.1,l,h) for i,j,l,h in
                        [(0,1,0,.2),(1,2,0,1.3),(2,3,-.6,.6),(1,3,0,1.5),
                         (3,4,0,1.6),(5,0,-.5,.5)]])
    return np.array(results)


if __name__=='__main__':
    with open('reduced_results.csv','w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow('drive pair total confident p25_s median_s p75_s median_r'.split())
        for k in ('433','459','462','464','466','46b'):
            rows = estimate(dict(np.load(Path(sys.argv[1])/(k+'.npz'))))
            for name,a in zip(('request-output','output-wheel','wheel-yaw','output-yaw','yaw-lane',
                               'target-request'),rows.transpose(1,0,2)):
                good = a[a[:,1]>=.5,0]
                q = np.round(np.percentile(good,[25,50,75]),3) if len(good) else ['']*3
                w.writerow([k,name,len(a),len(good),*q,round(np.median(a[:,1]),3)])
