from compare import *
# December 7 full-rate run. Only the first stored integral is used.
x=traces['full']
x=x[(x[:,0]>=47985)&(x[:,0]<48017)]
old.pid.reset()
old.pid.i=x[0,5]
out=[]
for j,(t,d,w,e,p,i,f,u,on,sat,v,prs,tq,bl,roll,fac,sent,y,lane,conf,lc) in enumerate(x):
    cs=NS(vEgo=v,steeringPressed=False,steeringAngleDeg=1.)
    vm=NS(calc_curvature=lambda angle,speed,bank:-w/v**2 if angle else 0.)
    params=NS(angleOffsetDeg=0.,roll=roll)
    val,_,logstate=old.update(True,cs,vm,params,j==0,d/v**2,None,False)
    out.append([val-u,logstate.i-i])
err=np.array(out)
print('free integral 100Hz Dec 7 RMSE CAN units',np.mean(err[:,0]**2)**.5*350,'max absolute I error',abs(err[:,1]).max())
assert np.mean(err[:,0]**2)**.5*350 < 1.0
