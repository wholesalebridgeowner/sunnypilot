from bandpass import *
x=np.sin(np.arange(160)*.33)
for spec in [(1,1,0),(1,2,0),(1,1,1/3)]:
 tf=filters(*spec)[1]
 state,update=stepper(tf)
 ys=[0.]
 for a,b in zip(x,x[1:]):
  state,y=update(state,a,b)
  ys.append(y)
 err=np.max(abs(upfilter(x[None,:],tf)-ys))
 print('step error',err)
 assert err<1e-7
for spec in [(1,1,0),(1,1,1/3),(.6,1,1/3)]:
 for options in [dict(part=k) for k in ['direct','other','early','late','clean']]+[dict(off=45),dict(off=85),dict(lo=62,hi=86)]:
  replay(spec,**options)
