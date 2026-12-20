"""Offline prior-road test. Uses a different day, direction and carriageway."""
import numpy as np
from scipy.ndimage import gaussian_filter1d
d=np.load('prior.npz')
s,heading,t,pos,err,v=(d[k] for k in ['s','heading','t','pos','err','v'])
r=np.load('outputs.npz')['bend']
tt=r[:,0]
actual=r[:,12]*r[:,8]
def forecast(H,width=40):
    a=np.arange(0,s[-1],2.)
    curv=-np.gradient(gaussian_filter1d(np.deg2rad(np.interp(a,s,heading)),width/2),2)
    ahead=pos+H*v
    good=(err<65)&(ahead<a[-1]-120)&(ahead>120)&(v>25)&(v<45)
    return np.where(good,np.interp(ahead,a,curv)*v*v,np.nan)
if __name__=='__main__':
 for H in [0,2,5,10]:
    pred=forecast(H)
    target=np.interp(t+H,tt,actual)
    sel=(t+H>=0)&(t+H<=130)&np.isfinite(pred)
    print(H,'N',sel.sum(),'r',round(np.corrcoef(pred[sel],target[sel])[0,1],3),'rmse',round(np.mean((pred[sel]-target[sel])**2)**.5,3))
    for start,end,sign in [(6,21,-1),(35,45,-1),(88,115,1)]:
        q=(t+H>=start-3)&(t+H<=end+4)&(sign*pred>.4)
        if q.any():print('start',start,'first/last forecast issued',t[q][[0,-1]].round(1),'predicted time',(t[q]+H)[[0,-1]].round(1),'peak',np.round(np.max(sign*pred[q]),2))
