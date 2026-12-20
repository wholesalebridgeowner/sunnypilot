"""Yaw error audit. All coefficients fitted only on the 17 calibration windows."""
import numpy as np
import physics as p


def dm(x):
    return x-x.mean(axis=1,keepdims=True)

def design(w,ref=False):
    a=np.load('angle433.npy' if ref else 'angle466.npy')
    i=np.searchsorted(a[:,0],w[:,:,0],'right')-1
    assert np.max(w[:,:,0]-a[i,0])<.21
    wheel=dm(a[i,1][:,95:])
    ratio=16.65 if ref else 14.66
    base=np.degrees(p.predict(w,7,.2,ratio=ratio)*.06381780666)
    y=np.degrees(p.observed(w))
    taps=np.stack([dm(w[:,95-j:255-j,2]) for j in range(31)],-1)
    return y,base,wheel,taps

def solve(x,y):
    x=x.reshape(y.size,-1)
    return np.linalg.solve(x.T@x+.25*np.eye(x.shape[1]),x.T@y.ravel())

def power(x):
    z=abs(np.fft.rfft(x,axis=1)/160)**2
    z[:,1:-1]*=2
    return np.array([z[:,a:b].sum()/len(x) for a,b in [(1,4),(4,12),(12,25),(25,81)]])

def audit():
    y,b,h,x=design(p.segments(p.train))
    coeff=solve(x,y)
    delayed=solve(x[:,:,7:],y)
    hybrid=solve(np.stack([b,h],-1),y)
    hw=solve(h[...,None],y)
    for name,w in [('train',p.segments(p.train)),('main',p.segments(p.main)),('later',p.segments(p.later)),('lower',p.segments(p.lower)),('Dec7',p.reference())]:
        y,b,h,x=design(w,name=='Dec7')
        print(name,'SD actual',y.std().round(5),'wheel SD',h.std().round(4),'wheel r',np.corrcoef(h.ravel(),y.ravel())[0,1].round(3))
        for lab,m in [('base',b),('wheel',h*hw),('hybrid',np.stack([b,h],-1)@hybrid),('FIR',x@coeff),('delayed',x[:,:,7:]@delayed)]:
            print(lab,'SD, RMSE, r',np.round([m.std(),np.mean((y-m)**2)**.5,np.corrcoef(y.ravel(),m.ravel())[0,1]],5))
        slope=(b*y).sum()/(b*b).sum()
        print('oracle scalar',round(slope,4),'SD after',round((b*slope).std(),5),'residual SD',round((y-slope*b).std(),5))
        print('variance shortfall by frequency %',np.round(100*(power(y)-power(b))/(y.var()-b.var()),2))
        print('error energy %',np.round(100*power(y-b)/np.mean((y-b)**2),2))
        print('matched amplitude rmse',np.mean((y-b*y.std()/b.std())**2)**.5)
if __name__=='__main__': audit()
