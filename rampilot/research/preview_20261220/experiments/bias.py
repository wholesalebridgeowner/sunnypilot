from timing20 import *
for f,s,e in groups:
 if f=='full':continue
 p=np.load(f+'.npz')['pid'];p=p[(p[:,0]>s+2)&(p[:,0]<e-2)]
 r=np.load('roll.npz')[f];roll=np.interp(p[:,0],r[:,0],r[:,1])*9.81
 print(f,s,'mean command, P/2, I/2, F/2, roll/2, residual/2',np.round([p[:,2].mean(),*p[:,3:6].mean(0)/2,roll.mean()/2,(p[:,5]-roll-p[:,1]).mean()/2],4))
 print('slow std command P/2 I/2 F/2 roll/2 residual/2',np.round([bp(u).std()/2 for u in [p[:,2]*2,p[:,3],p[:,4],p[:,5],roll,p[:,5]-roll-p[:,1]]],4))
 print('roll deg, steer ratio, offset, stiffness',np.round([roll.mean()/9.81*57.296,*r[(r[:,0]>s+2)&(r[:,0]<e-2),2:].mean(0)],3))
