from scipy.signal import find_peaks
import report20 as r
import adaptive20 as ad
from adaptive20 import *
r.specs=[(0,.55,0,3),(2,.55,1,3),(2,.55,1,5),(2,.55,1,2),(2,.55,0,3)]
def compare():
 out=[r.collect(p)[0] for p in r.periods[1:]]
 v,u,b,c,t,l=[np.concatenate(x,axis=-2 if i<4 else -1) for i,x in enumerate(zip(*out))]
 for i,label in enumerate(['adaptive','fixed 75%','current only','without prior'],1):
  q=stats(v[:,i],b);cmd=stats(u[:,i],c)
  print(label,'motion',np.median(q,0).round(2),'command',np.median(cmd,0).round(2),'all6',sum((np.c_[q,cmd]<0).all(1)))
  if i==1:
   motion=np.median(100*(v[:,i]/b-1),0);command=np.median(100*(u[:,i]/c-1),0)
   print('worst motion and command',motion.max(0).round(2),command.max(0).round(2),'windows increasing',np.sum(motion>0,0),np.sum(command>0,0))
   print('faster motion worst window start',t[motion[:,1].argmax()])
def check():
 x=a[(a[:,0]>=950)&(a[:,0]<1140)]
 B,Z=run(x,r.specs[:2]); b,z=run(x[:900],r.specs[:2])
 assert np.allclose(z,Z[...,:900],atol=1e-10,rtol=0)
 print('prefix test passed')
 def slow(s):return sosfiltfilt(butter(3,[.06,.23],fs=10,btype='bandpass',output='sos'),s)[...,100:-30]
 s=slow(x[:,7]*x[:,11]/2.23694*np.pi/1.8+B*100)
 print('continuous slow RMS change',np.median(100*(s[:,1].std(-1)/s[:,0].std(-1)-1)))
 for k in range(2):print('median turning extrema',np.median([sum(len(find_peaks(sign*v,prominence=10,distance=30)[0]) for sign in [-1,1]) for v in s[:,k]]))
 u=slow(x[:,2]+Z);orig=u[0,0];shifts=[];amps=[]
 for sign in [-1,1]:
  for j in find_peaks(sign*orig,prominence=50/350,distance=30)[0]:
   if j<12 or j+12>=len(orig):continue
   z=sign*u[:,1,j-10:j+11]
   shifts.append((z.argmax(-1)-10)*100)
   amps.append(z.max(-1)/(sign*orig[j])*100-100)
 print(len(shifts),'peaks median shift ms',np.median(shifts),'amplitude percent',np.median(amps))
check();compare()
print('wider sensitivity')
ad.cases=list(product([1.2,1.86,2.5],[2,4,6,8],[.25,.55],[0,.25]))
ad.G,ad.L,ad.H,ad.F=np.array(ad.cases).T[:,:,None]
compare()
