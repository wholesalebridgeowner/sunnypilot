from pulse_sim import *
from attenuate import features,coef
def check(group):
 windows=[x for p in group for x in samples(*p)]
 c=grid([3.5]);out=simulate(windows,c)
 f=simulate([w[:-45] for w in windows],c)
 for k in f: np.testing.assert_allclose(f[k],out[k][...,:-45],atol=1e-9)
 assert np.max(abs(out['displacement'][:,:,0]))<1e-9
 print('windows',len(windows),'prefix/null passed')
 rows=[]
 for x in windows:
  for k in range(95,len(x),5):
   z=x[k-39:k+1];l=lanes[np.searchsorted(lanes[:,0],z[:,0],'right')-1,1]
   pred=(features(l[None,:],z[None,:,12],z[None,:,2],z[None,:,3])@coef)[0]
   dev=z[-1,2]-z[:,2].mean()
   if abs(dev)>.05:rows.append([dev,pred])
 dev,pred=np.array(rows).T
 print('forecast opposes command excursion',sum(dev*pred<0),'of',len(dev))
 for i in (1,2):
  a=abs(out['weight'][:,:,i]);print('mode',i,'fraction trimmed',(a>1e-7).mean().round(3),'median trim when used',np.median(a[a>1e-7]).round(4))
if __name__=='__main__':
 check([(960,1140)]);check(late)
