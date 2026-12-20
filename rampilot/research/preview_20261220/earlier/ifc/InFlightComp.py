"""In-Flight Comp. Offline analysis only. Run with Python 3 and NumPy beside signals.npz."""
import numpy as np
from itertools import product
data=np.load('signals.npz')
def examples(prefix):
    X=[];Y=[]
    for key in sorted(data):
        if not key.startswith(prefix): continue
        a=data[key]
        for i in range(4,len(a)-2):
            if a[i-4:i+3,2].min()<1 or abs(a[i+2,0]-a[i,0]-.4)>.05:continue
            X.append(-np.diff(a[i,3:]))
            Y.append(a[i+1:i+3,1]-a[i,1])
    return np.array(X),np.array(Y)
X,Y=examples('fit')
weights=np.linalg.solve(X.T@X+.1*np.eye(6),X.T@Y)
x,y=examples('pose')
print('fit/test counts',len(X),len(x))
print('200/400 ms MAE persistence vs forecast',abs(y).mean(0),abs(y-x@weights).mean(0))
# All inputs to the forecast are past changes in logged output. Select clean highway windows.
curves=[(14,300),(15,110),(23,70),(24,210)]
straight=[]
for key in sorted(data):
    if not key.startswith('test'):continue
    a=data[key];seg=int(key[4:])
    for j in range(10,len(a)-160,160):
        b=a[j:j+160]
        if min(b[:,8]) and min(b[:,1])>30 and max(abs(b[:,7]))<1.4 and abs(b[:,7].mean())<.18 and max(np.diff(b[:,0]))<.13 and all(seg!=i or abs(j-k)>=160 for i,k in curves):
            straight.append((seg,j))
print('highway windows',straight)
windows=straight+curves
A=np.stack([data['test'+str(g)][j-8:j+160] for g,j in windows])
T,V,O,D,M,P,U,Yaw,OK,Lane,Conf=A.transpose(2,0,1)
R=1+(np.interp(V,[0,10,20,30],[15,13,10,5])/V)**2
def prop(e):return .78*e*(.5+np.clip(abs(e)-.3,0,.5))
print('baseline P maximum error',np.max(abs((R*prop(D-M)-P)[:,8:])))
N=len(straight)
# First zero crossing after sustained opposing torque, one event per second at most.
events=[]
for i in range(N):
    last=-20
    for k in range(14,156):
        sg=np.sign(O[i,k-1])
        if k-last<10 or not sg or O[i,k]*sg>0 or sg*Yaw[i,k]<.1: continue
        if max(sg*O[i,k-5:k])<.045 or min(sg*O[i,k:k+5])>-.045 or max(sg*O[i,k:k+3])>0:continue
        events.append((i,k,sg));last=k
print('reversals',len(events))
# Evaluate forecast on native pose samples nearest the event, no future inputs.
for which in ['reversals','exits']:
    E=[];head=[]
    samples=events if which=='reversals' else [(i,k,1) for i in range(N,N+4) for k in range(48,148,2)]
    for i,k,sg in samples:
        pose=data['pose'+str(windows[i][0])]
        h=np.searchsorted(pose[:,0],T[i,k],side='right')-1
        if h<0 or h+2>=len(pose):continue
        actual=pose[h+1:h+3,1]-pose[h,1]
        pred=-np.diff(pose[h,3:])@weights
        # integrate yaw-rate change from native 5 Hz samples, vehicle speed held locally
        v0=V[i,k]
        conv=.2*57.29578/v0
        head.append([abs(d[0]+.5*d[1])*conv for d in (actual,actual-pred)])
        E.append([*abs(actual),*abs(actual-pred)])
    print(which,'0.4s heading MAE (deg)',np.mean(head,axis=0))
    print(which,'200/400 ms errors before, after',np.mean(E,axis=0))
# Local closed-loop perturbation. The recorded trajectory carries the original disturbances.
# Keep path requests, I and driver inputs fixed. Bracket extra response of friction compensation.
cases=list(product([1.46,1.86,2.2],[2,3,4],[.35,.65],[0,.25]))
G,L,H,F=np.array(cases).T[:,:,None,None]
modes=[(0,0),(0,.25),(0,.5),(0,1),(1,.25),(1,.5)]
modes=modes+[(0,.25)]*4
W=np.stack([weights[:,h]*share for h,share in modes])
Z=np.zeros((len(cases),len(modes),len(A),168));B=np.zeros_like(Z)
av=B[...,0].copy();av2=av.copy()
for k in range(8,168):
    past=Z[np.arange(len(cases)),:,:,k-L[:,0,0].astype(int)]
    B[...,k]=(1-H)*B[...,k-1]+H*G*past
    # Approximate actuator transfer of command changes one sample later.
    hist=O[:,k-6:k+1]+Z[...,k-7:k]
    pending=np.einsum('cmni,mi->cmn',np.diff(hist,axis=-1)[...,::-1],W)
    av=.35*pending+.65*av
    av2=.35*(pending-av)+.65*av2
    pending[:,6]-=av[:,6]
    pending[:,7]-=av[:,7]+av2[:,7]
    pending[:,8]+=av[:,8]
    pending[:,9]+=av[:,9]+av2[:,9]
    adj=B[...,k]+pending
    change=.5*R[:,k]*(prop(D[:,k]-M[:,k]-adj)-prop(D[:,k]-M[:,k]))-F*adj
    Z[...,k]=np.clip(U[:,k]+change,-1,1)-U[:,k]
assert np.max(abs(Z[:,0]))<1e-10
def bands(a):
    a=a[...,:N,8:]
    f=np.fft.rfft((a-a.mean(-1,keepdims=True))*np.hanning(160),axis=-1)
    return np.stack([np.linalg.norm(f[...,i:j],axis=-1) for i,j in [(4,12),(12,25)]],-1)
motion=Yaw+B/V*57.29578
for name,base,sim in [('command',U,U+Z),('turn',Yaw,motion)]:
    diff=100*(bands(sim)/bands(base)-1)
    median=np.median(diff,axis=2)
    print(name,'median % change in wander,jitter; scenarios improving both; jitter range')
    for m,mode in enumerate(modes):
        a=median[:,m]
        print(m,mode,np.round(np.median(a,0),2),sum((a<0).all(1)),np.round([min(a[:,1]),max(a[:,1])],2))
def residual(a):
    return np.stack([np.clip(sg*a[...,i,k:k+7],0,None).sum(-1)*.1 for i,k,sg in events],-1)
print('same-direction degrees over 0.7 s at original reversals',np.median(residual(Yaw)),np.median(np.median(residual(motion),axis=2),axis=0))
# Signed heading over next 0.8 s from fixed exit landmarks. 10 Hz approximate integration.
for i,(seg,j) in enumerate(curves,N):
    k=8+next(k for k in range(30,150) if max(abs(Yaw[i,8+k:8+k+5]))<.55)
    sgn=np.sign(np.mean(Yaw[i,8:k]))
    def carry(a):return .1*sgn*a[...,i,k:k+8].sum(-1)
    print('curve',seg,'mean mph',round(V[i,8:].mean()*2.23694,1),'peak deg/s',round(max(abs(Yaw[i,8:])),2),'carry degrees',round(carry(Yaw),4),'simulated delta',np.round(np.median(carry(motion)-carry(Yaw),0),4))
print("peak command deviations",np.max(abs(Z),axis=(0,2,3)))

print('scenarios with >50 percentage point command deviation',np.sum(np.max(abs(Z),axis=(2,3))>.5,axis=0))
np.savetxt("weights.csv",weights,delimiter=",",header="delta_200ms,delta_400ms",comments="")
