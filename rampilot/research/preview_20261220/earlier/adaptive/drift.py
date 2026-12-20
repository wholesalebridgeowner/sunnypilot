from score import *
for held in (False,True):
 w=[r for r in extract() if (r[0]>=25)==held and r[2]=='straight']
 _,z,b,p,a=replay(w,K,0,.12)
 y=a[:,8:,7]; m=y+b[:,0,:,8:]/a[:,8:,1]*57.29578
 def low(x):
  return np.linalg.norm(np.fft.rfft((x-x.mean(-1,keepdims=True))*np.hanning(160),axis=-1)[...,1:4],axis=-1)
 print('holdout',held,'slow band percent min median max',np.percentile(np.median(100*(low(m)/low(y)-1),axis=-1),[0,50,100]))
