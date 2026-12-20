"""Sequential yaw forecasting on reduced logs only. No steering outputs."""
import numpy as np
from collections import deque

def samples(name, begin, end, steps):
    r = dict(np.load(name+'.npz'))
    t, y = r['pose'].T
    def prev(key, col=1):
        z = r[key]
        idx = np.searchsorted(z[:,0],t,'right') - 1
        return z[idx,col], t-z[idx,0]
    torque, ta = prev('sent')
    speed, sa = prev('gps')
    active, pa = prev('pid',6)
    clean, ca = prev('cs',2)
    lane, la = prev('lane')
    conf, _ = prev('lane',2)
    off, _ = prev('lane',5)
    ok = ((ta<.16)&(sa<1.6)&(ca<.16)&(pa<.16)&(la<.6)&(active>0)&(clean>0)&
          (off>0)&(conf>.65)&(speed>=60)&(speed<=64))
    rows = []
    for i in range(10,len(y)-steps):
        j = i+steps
        if t[i-10]<begin or t[j]>=end or not ok[i-10:j+1].all():continue
        if np.max(abs(np.diff(t[i-10:j+1])-.2))>.045:continue
        # Standard engineering units. Remove slow command trim using only past samples.
        gy = y[i-4:i+1]/.2
        cmd = (torque[i-5:i+1]-torque[i-10:i+1].mean())/.1
        drift = (lane[i]-lane[i-5])/12.
        rows.append((t[i], t[j], np.r_[1.,gy,drift,cmd], y[j], y[i]))
    return rows

def predict(train, test, tau=None, inputs=13):
    X = np.stack([s[2][:inputs] for s in train])
    y = np.array([s[3] for s in train])
    # Exponentially weighted ridge. Update only after the target timestamp.
    A = X.T@X
    b = X.T@y
    queue = deque()
    last = test[0][0]
    out = []
    for t, due, x, label, now in test:
        if tau is not None:
            decay = np.exp(-(t-last)/tau)
            A *= decay
            b *= decay
            while queue and queue[0][0]<=t:
                u, history, observed = queue.popleft()
                w = np.exp(-(t-u)/tau)
                A += w*np.outer(history,history)
                b += w*history*observed
        last = t
        out.append(x[:inputs]@np.linalg.solve(A+10*np.eye(inputs),b))
        queue.append((due,x[:inputs],label))
    return np.array(out)

def run():
    for h in [2,5]:
        train=samples('today',780,958,h)
        for label,source,start,end in [('Dec20 main','today',960,1140),('Dec20 later','today',1886,2015),('Dec7 transfer','ref',47994,48032)]:
            test=samples(source,start,end,h)
            y = np.array([s[3] for s in test])
            pred = np.stack([[s[4] for s in test],predict(train,test,inputs=7),predict(train,test),
                             *[predict(train,test,tau=tau) for tau in (15,30,60)]])
            # Withhold all future targets and ensure earlier predictions are unchanged.
            fake=[(t,due,x,val if due<=test[len(test)//2][0] else val+10,now) for t,due,x,val,now in test]
            n=len(test)//2+1
            assert np.allclose(pred[4,:n],predict(train,fake,30)[:n])
            rmse=np.sqrt(np.mean((pred-y)**2,axis=1))
            print(label,'horizon',h*.2,'train/test',len(train),len(test),'RMSE deg/s',rmse.round(4),
                  'adaptive30 vs fixed %',round(float(100*(rmse[4]/rmse[2]-1)),2))
if __name__=='__main__':run()
