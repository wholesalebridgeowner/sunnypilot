from bandpass import *
from scipy.optimize import linear_sum_assignment
sel=((start-5)%160==0)&(mph>=75)&(mph<=82)
a,b=[np.where(sel&(day==i))[0] for i in (7,19)]
gap=abs(mph[a,None]-mph[b])
for threshold in [.5,1,1.5]:
 i,j=linear_sum_assignment(np.where(gap<=threshold,gap,1000))
 ok=gap[i,j]<=threshold
 print(threshold,sum(ok))
 for k in (a[i[ok]],b[j[ok]]):
  print(mph[k].mean(),np.median(band(lat[k]),0),np.median(lane[k]))
 if threshold==1:
  np.save('paired.npy',b[j[ok]])
  for spec in [(1,1,0),(1,1,1/3),(.6,1,1/3),(1.5,1,1/3)]:
   replay(spec,part='matched')
