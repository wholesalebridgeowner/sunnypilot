"""Paired road-condition proxy, separate from the bend experiment."""
import csv
import sys
from pathlib import Path
import numpy as np
from scipy.signal import find_peaks
from scipy.optimize import linear_sum_assignment
from paired_bends import last
from closed_replay import band


def reversals(angle):
    return sum(len(find_peaks(sign*angle,prominence=.4,distance=4)[0]) for sign in (-1,1))


def windows(z):
    c = z['carState']
    rows = []
    for start in np.arange(c[0,0]+1,c[-1,0]-20,20):
        t = start+np.arange(200)*.1
        try:
            car = last(c,t,.18)
            p = last(z['livePose'],t,.31)
            lane = last(z['drivingModelData'],t,.65)
            cc = last(z['carControl'],t,.18)
        except ValueError:
            continue
        v = car[:,1]
        yaw = p[:,1]
        if (not 60<=np.mean(v)*2.23694<=65 or np.ptp(v)>2 or
            not cc[:,2].all() or car[:,4:6].any() or lane[:,4].any() or
            min(lane[:,2])<.75 or not p[:,5].all() or max(abs(yaw*v))>.5):
            continue
        rows.append([np.mean(v)*2.23694,abs(np.mean(yaw*v)),np.std(p[:,3]),
                     3*reversals(car[:,2]),np.ptp(lane[:,1])*100,
                     band(yaw*v,.25,.7)*100,band(yaw*v,.75,1.5)*100])
    return np.array(rows).reshape(-1,7)


if __name__=='__main__':
    with open('straight_matches.csv','w',newline='') as f:
        writer = csv.writer(f,lineterminator='\n')
        writer.writerow('reference test drive available pairs mph mean_abs_bias_mss vertical_sd wheel_extrema_min lane_range_cm fast_cmss jitter_cmss'.split())
        cases = {k:windows(dict(np.load(Path(sys.argv[1])/(k+'.npz')))) for k in ('433','462','466','46b')}
        for ref,test in [('433','462'),('433','466'),('433','46b'),('466','46b')]:
            a,b = cases[ref],cases[test]
            dif = abs(a[:,None,:3]-b[None,:,:3])/[1.,.08,.12]
            valid = np.max(dif,axis=2)<=1.
            i,j = linear_sum_assignment(np.where(valid,np.linalg.norm(dif,axis=2),1e5))
            keep = valid[i,j]
            for name,x,k in ((ref,a,i[keep]),(test,b,j[keep])):
                med = np.round(np.median(x[k],axis=0),4) if len(k) else ['']*7
                writer.writerow([ref,test,name,len(x),len(k),*med])
