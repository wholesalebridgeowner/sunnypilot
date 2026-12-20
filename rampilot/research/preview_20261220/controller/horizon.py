import numpy as np
plan=np.load('plan.npy')
# Check the planner extraction using a rolling previous curvature, no teacher forcing.
for h in [.427177,.498773,1,2,5,10]:
    pred=plan[0,35]
    a=[]
    for p in plan:
        yaw=np.interp(h,np.arange(33)**2*10/1024,p[2:35])
        raw=(2*yaw/h-p[1])/p[0]
        pred=pred*np.exp(-.05/.1)+raw*(1-np.exp(-.05/.1))
        a.append(pred)
    rms=np.mean(((a-plan[:,36])*plan[:,0]**2)**2)**.5
    print(h,'Dec 7 acceleration RMS difference from recorded command',rms)
    if h==.427177:assert rms<.0001
