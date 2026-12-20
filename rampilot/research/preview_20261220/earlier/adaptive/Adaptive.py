"""In-Flight Comp. Offline analysis only. Run with Python 3 and NumPy beside adaptive.npz."""
import numpy as np
from itertools import product
data=np.load('adaptive.npz')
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
cases=list(product([1.46,1.86,2.2],[2,3,4],[.35,.65],[0,.25]))
G,L,H,F=np.array(cases).T[:,:,None,None]
def extract(start=10):
    windows=[]
    for key in sorted(data):
        if not key.startswith('test'):continue
        seg=int(key[4:])
        assert seg not in (20,21)
        a=data[key]
        for j in range(start,len(a)-159,160):
            b=a[j:j+160]
            if not min(b[:,8]) or max(np.diff(b[:,0]))>.13 or max(abs(b[:,7]))>3:continue
            label='straight' if max(abs(b[:,7]))<1.4 and abs(b[:,7].mean())<.18 else 'bend'
            windows.append((seg,j,label))
    return windows
def replay(windows,kernels,entry=0,exit_share=0,steady=0):
    A=np.stack([data['test'+str(g)][j-8:j+160] for g,j,_ in windows])
    T,V,O,D,M,P,U,Yaw,OK,Lane,Conf=A.transpose(2,0,1)
    R=1+(np.interp(V,[0,10,20,30],[15,13,10,5])/V)**2
    def prop(e):return .78*e*(.5+np.clip(abs(e)-.3,0,.5))
    assert np.max(abs((R*prop(D-M)-P)[:,8:]))<.001
    Z=np.zeros((len(cases),len(kernels),len(A),168));B=np.zeros_like(Z);pred=np.zeros_like(Z)
    K=np.array(kernels)
    phase=np.zeros_like(D,dtype=int)
    # Classify only from requests already observed. Rise/fall of turn magnitude.
    slow=D[:,0].copy(); fast=slow.copy()
    for k in range(168):
        slow+=.1*(D[:,k]-slow);fast+=.4*(D[:,k]-fast)
        trend=abs(fast)-abs(slow)
        phase[:,k]=np.where(np.maximum(abs(slow),abs(fast))<.24,0,np.where(trend>.06,1,np.where(trend<-.06,2,3)))
        if k<8:continue
        past=Z[np.arange(len(cases)),:,:,k-L[:,0,0].astype(int)]
        B[...,k]=(1-H)*B[...,k-1]+H*G*past
        hist=O[:,k-6:k+1]+Z[...,k-7:k]
        pred[...,k]=np.diff(hist,axis=-1)[...,::-1]@weights[:,0]
        pending=np.einsum('cmni,mi->cmn',pred[...,k+1-K.shape[1]:k+1][...,::-1],K)
        shares=np.array([0,entry,exit_share,steady])[phase[:,k]]
        pending=np.where(phase[:,k]==0,pending,pred[...,k]*shares)
        adj=B[...,k]+pending
        change=.5*R[:,k]*(prop(D[:,k]-M[:,k]-adj)-prop(D[:,k]-M[:,k]))-F*adj
        Z[...,k]=np.clip(U[:,k]+change,-1,1)-U[:,k]
    def bands(a):
        a=a[...,8:]
        f=np.fft.rfft((a-a.mean(-1,keepdims=True))*np.hanning(160),axis=-1)
        return np.stack([np.linalg.norm(f[...,i:j],axis=-1) for i,j in [(4,12),(12,25)]],-1)
    motion=Yaw+B/V*57.29578
    return 100*(bands(motion)/bands(Yaw)-1),Z,B,phase,A
if __name__=='__main__':
    print(extract())
