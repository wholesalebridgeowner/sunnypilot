"""Verify the local v4 implementation separately. No unpublished code included."""
import hashlib
import subprocess
import sys
import types
import numpy as np
from paired_replay import ROOT

V4 = '7aefb8a22687d9b0d9ffda67bd05c9e39d06a0b7'


def load_local(repo):
    path = 'selfdrive/controls/lib/rampilot_pose_feedback.py'
    src = subprocess.check_output(['git','-C',repo,'show',V4+':'+path])
    print('v4 pose sha256',hashlib.sha256(src).hexdigest())
    name = 'openpilot.selfdrive.controls.lib.rampilot_bend_strength'
    env = {}
    saved = sys.modules.get(name)
    try:
        sys.modules[name] = types.SimpleNamespace(applies=None)
        exec(compile(src,path,'exec'),env)
    finally:
        if saved is None:
            del sys.modules[name]
        else:
            sys.modules[name] = saved
    return env


def replay(a,env):
    obj = env['PoseFeedback']()
    rows = []
    for i,x in enumerate(a):
        v,w,yaw = x[8],x[4],-x[12]
        for j in range(10):
            ms = 1000+i*100+j*10
            obj.update(True,v,w/v**2,yaw,True,False,(ms//100)*100000000,ms/1000)
        rows.append((obj.weight,obj.push_share,obj.shift))
    return np.array(rows)


def faults(env):
    for gap in (0,150):
        obj = env['PoseFeedback']()
        for i in range(200):
            ms = 1000+10*i
            obj.update(True,28,0.,0.,True,False,(ms//50)*50000000,ms/1000)
            if i==99:
                assert obj.weight==0
        obj.update(True,28,0.,.025,True,False,3000000000,3.)
        assert abs(obj.shift-.5)<1e-9
        measured = []
        for j in range(1,51):
            obj.update(True,28,-.2/784,0.,False,False,3000000000,
                       3.+j*.01+(gap/1000 if j>1 else 0))
            measured.append(obj.shift-.2)
        assert measured[9]==-.2 and obj.push_share==1.
        print('gap ms, first negative tick',gap,np.flatnonzero(np.array(measured)<0)[0]+1)


if __name__=='__main__':
    env = load_local(sys.argv[1])
    faults(env)
    runs = np.load(ROOT/'controller/outputs.npz')
    for key in ('dec','am','pm','bend'):
        x = runs[key]
        y = replay(x,env)
        target = np.clip((34.9-x[:,8])/3.6,0.,1.)
        assert np.allclose([env['motion_share'](v) for v in x[:,8]],target)
        assert np.allclose(y[:,1],1-.22*y[:,0])
        print(key,'target range, weight discrepancy after 2s, peak shift',
              np.round([target.min(),target.max(),max(abs(y[20:,0]-target[20:])),max(abs(y[:,2]))],5))
