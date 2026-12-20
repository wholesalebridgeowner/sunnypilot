from timing20 import *
from horizon import predict
from scipy.signal import lfilter
p=np.load('plan.npy');s=np.exp(-.5)
for h in [.427177,.498773]:
 a=lfilter([1],[1,-s],predict(p,h)-s*p[:,35],zi=[s*p[0,35]])[0]
 print('recursive',h,np.std(a*p[:,0]**2),np.sqrt(np.mean(((a-p[:,36])*p[:,0]**2)**2)))
for f,start,end in [('ref',47994,48032),('full',47994,48032),('today',958,1142),('today',1886,1954),('today',1967,2015)]:
 t,v,c,g,X,d=signals(f,start,end)
 sel=(t>=start+2)&(t<end-2)&(c>.65)&g
 print(f,start,'speed',v[sel].mean().round(2),'delay',np.median(d[sel]).round(4))
 for l,h in [(.06,.23),(.25,.7)]:
  m,r,u,x,y,cam,gps,P,F,width,cmd=bp(X,l,h)
  print(l,'target->yaw',lag(r,y,sel,14),'torque->yaw',lag(u,y,sel,14),'torque->cam',lag(u,cam,sel,14),'yaw/torque',round(y[sel].std()/u[sel].std(),3),'sd lane request torque yaw P F',np.std(np.array([x,m,u,y,P,F])[:,sel],1).round(4))
 # Measured changes in yaw for matched local torque swings. Compare rising and falling changes.
 z=[]
 for sign in [-1,1]:
  for k in find_peaks(sign*(X[2]-np.roll(X[2],5)),distance=20,prominence=.075)[0]:
   swing=sign*(X[2,k]-X[2,k-5])
   if not sel[k] or not .075<swing<.2 or k<10 or k+15>=len(t):continue
   z.append([swing,*[sign*(X[4,k+i]-X[4,k-5]) for i in (0,3,5,9)]])
 if z:print('torque swings',len(z),np.median(z,0).round(3))
