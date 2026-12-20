"""Offline road preview and pending-motion diagnostics. No control or device APIs.

Time in seconds, distance in metres, yaw positive left in radians, curvature
in inverse metres. Use local monotonic timestamps on a single clock.
"""
from dataclasses import dataclass
from math import isfinite
import numpy as np


@dataclass(frozen=True)
class Observation:
    stamp: float
    seconds: tuple[float, ...]
    curvature: tuple[float, ...]
    confidence: float


@dataclass(frozen=True)
class RouteMatch:
    stamp: float
    along_m: float
    cross_track_m: float
    heading_error_deg: float
    same_carriageway: bool
    ambiguous: bool


def historical_curve(now, match, distance, heading, speed, horizon):
    """Interpolate an earlier drive only. Reject unsupported geometry and gaps."""
    if match is None or match.ambiguous or not match.same_carriageway:
        return None
    if not all(map(isfinite, (now, match.stamp, match.along_m, match.cross_track_m,
                              match.heading_error_deg, speed, horizon))):
        return None
    if not (0 <= now-match.stamp <= 1.25 and 0 < speed and 0 <= horizon <= 10):
        return None
    if abs(match.cross_track_m)>6 or abs(match.heading_error_deg)>15:
        return None
    s=np.asarray(distance, float)
    h=np.asarray(heading, float)
    if s.ndim!=1 or s.shape!=h.shape or len(s)<3 or not np.all(np.isfinite([s,h])):
        return None
    if np.any(np.diff(s)<=0):
        return None
    x=match.along_m+speed*(now-match.stamp+horizon)
    if match.along_m<s[0] or x-15<s[0] or x+15>s[-1]:
        return None
    relevant=(s[:-1]<x+15)&(s[1:]>min(match.along_m,x-15))
    if np.any(np.diff(s)[relevant]>45):
        return None
    edges=np.interp([x-15,x+15],s,np.unwrap(h))
    return float((edges[1]-edges[0])/30)


def compare_preview(now, speed, camera, prior=None, horizons=(.5,1.,2.,3.,5.,10.)):
    """Keep camera and history separate. Return disagreement, never a command."""
    if not (isfinite(now) and isfinite(speed) and speed>0):
        raise ValueError("invalid clock or speed")
    t=np.asarray(camera.seconds,float)
    c=np.asarray(camera.curvature,float)
    age=now-camera.stamp
    valid=(t.ndim==1 and t.shape==c.shape and len(t)>=2 and
           np.all(np.isfinite([t,c])) and np.all(np.diff(t)>0) and
           0<=age<=.2 and .65<=camera.confidence<=1)
    result=[]
    for h in horizons:
        if not 0<=h<=10:
            raise ValueError("invalid horizon")
        cam=float(np.interp(age+h,t,c)) if valid and t[0]<=age+h<=t[-1] else None
        road=historical_curve(now,*prior,speed,h) if prior is not None else None
        diff=None if cam is None or road is None else (cam-road)*speed**2
        result.append(dict(horizon_s=h,camera_curvature=cam,prior_curvature=road,
                           disagreement_mps2=diff))
    return result


def pending_motion(speed, heading_error, offset, yaw_rate, queued_yaw, road_curvature, dt, tau):
    """Project lateral error while earlier inputs take effect.

    queued_yaw must be a causal model forecast, not future measurements.
    The output is an error trajectory for offline scoring. Positive offset is left.
    """
    y=np.asarray(queued_yaw,float)
    k=np.asarray(road_curvature,float)
    if (y.ndim!=1 or y.shape!=k.shape or not len(y) or not np.all(np.isfinite([y,k]))
        or not all(map(isfinite,(speed,heading_error,offset,yaw_rate,dt,tau)))
        or min(speed,dt,tau)<=0 or len(y)*dt>3.000001):
        raise ValueError("invalid short horizon")
    out=[]
    for target,bend in zip(y,k):
        change=(target-yaw_rate)*(-np.expm1(-dt/tau))
        delta_heading=(yaw_rate+.5*change-speed*bend)*dt
        offset+=speed*dt*np.sin(heading_error+.5*delta_heading)
        yaw_rate+=change
        heading_error+=delta_heading
        out.append((offset,heading_error,yaw_rate))
    return np.array(out)
