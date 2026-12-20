import numpy as np
def predict(plan,h):
 v=plan[:,0];rate=plan[:,1];y=plan[:,2:35]
 raw=np.array([np.interp(h,np.arange(33)**2*10/1024,row) for row in y])*2/h/v-rate/v
 smooth=np.exp(-.05/.1)
 return smooth*plan[:,35]+(1-smooth)*raw
if __name__=='__main__':
 p=np.load('plan.npy')
 for h in [.277,.377,.427177,.449,.498773,.55,.65]:
  out=predict(p,h)
  print(h,len(p),'RMSE',np.sqrt(np.mean(((out-p[:,36])*p[:,0]**2)**2)), 'std',np.std(out*p[:,0]**2),'r',np.corrcoef(out,p[:,36])[0,1])
