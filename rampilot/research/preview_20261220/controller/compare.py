"""Conditional controller replay. Positive output is left, acceleration inputs positive right."""
from __future__ import annotations
import numpy as np, ast, math, hashlib
from types import SimpleNamespace as NS
from pathlib import Path
from abc import ABC,abstractmethod
from src.dec_pid import PIDController
from src.now_rampilot_bend_strength import BendStrength

def source(name):
    return Path('src/'+name+'.py').read_text()

def extract(name,keep=None):
    tree=ast.parse(source(name))
    tree.body=[a for a in tree.body if not isinstance(a,(ast.Import,ast.ImportFrom))
               and (keep is None or getattr(a,'name','') in keep)]
    return compile(tree,name,'exec')

log=NS(ControlsState=NS(LateralTorqueState=NS(new_message=NS)))
DT_CTRL=.01
ACCELERATION_DUE_TO_GRAVITY=9.81
FRICTION_THRESHOLD=.3
exec(extract('dec_lateral',['get_friction','apply_center_deadzone']))
exec(extract('dec_latcontrol'))
soft={'math':math}
exec(extract('now_rampilot_soft_pushback'),soft)
rampilot_p_scale=soft['p_scale']
class LatControlTorqueExt:
    _nnlc_enabled=False
    def __init__(self,*args):pass
    def update(self,*args):return args[5],args[-1]
cp=NS(steerLimitTimer=.4,lateralTuning=NS(torque=NS(as_builder=lambda:NS(
    kp=1.,ki=.3,kf=1.,friction=.05,latAccelFactor=2.,steeringAngleDeadzoneDeg=0.))))
ci=NS(torque_from_lateral_accel=lambda:lambda x,p:x/p.latAccelFactor,
      lateral_accel_from_torque=lambda:lambda x,p:x*p.latAccelFactor)
def controller(name,sha):
    f=name+'_latcontrol_torque'
    raw=source(f).encode()
    assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()==sha
    env=globals().copy()
    exec(extract(f),env)
    return env['LatControlTorque'](cp,None,ci)
old=controller('dec','e4554ae464dd3656652e6a2b2cb606139f6bc24d')
new=controller('now','2a47b14b2c44c6d783d31c52168c6b40019debfb')
traces=np.load('traces.npz')
bounds={'dec':(47985,48017),'full':(47985,48017),'am':(960,1140),'pm':(20717,21017),'bend':(0,132)}
def run(key):
    x=traces[key]
    a,b=bounds[key]
    extra=BendStrength(2.)
    rows=[]
    for t,d,w,e,p,i,f,u,on,sat,v,prs,tq,bl,roll,fac,out,y,lane,conf,lc in x:
        if t>=b:break
        if t<a-20:continue
        for _ in range(1 if key=='full' else 10):
            boost=extra.update(bool(on),v,d,roll*9.81,fac,bool(lc))
        if t<a:continue
        assert on and not prs and not lc and not bl and v>20
        R=1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2
        shift=d-e/R-w
        cs=NS(vEgo=v,steeringPressed=False,steeringAngleDeg=1.)
        vm=NS(calc_curvature=lambda angle,speed,bank:-w/v**2 if angle else 0.)
        params=NS(angleOffsetDeg=0.,roll=roll)
        def action(ctrl,mask):
            ctrl.pid.i=i
            ctrl.rampilot_bend_ff=boost if mask&1 else 0.
            ctrl.rampilot_soft=bool(mask&2)
            ctrl.rampilot_curvature_shift=shift/v**2 if mask&4 else 0.
            ctrl.rampilot_push_share=.78 if mask&8 else 1.
            # Freeze I to compare decisions from the same recorded controller state.
            return ctrl.update(True,cs,vm,params,True,d/v**2,None,False)[0]
        baseline=action(old,0)
        allm=[action(new,k) for k in ([0] if key in ('dec','full') else range(16))]
        assert abs(baseline-allm[0])<1e-10
        rows.append([t,u,baseline,d,w,e,i,f,v,roll,fac,out,y,lane,conf,shift,boost,*allm])
    z=np.array(rows)
    err=z[:,-1]-z[:,1]
    print(key,len(z),'RMSE, abs p95, max in CAN-equivalent units',np.round(350*np.array([np.mean(err**2)**.5,np.percentile(abs(err),95),max(abs(err))]),3))
    return z
if __name__=='__main__':
    np.savez_compressed('outputs.npz',**{k:run(k) for k in bounds})
