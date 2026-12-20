from Adaptive import *
K=[[.08,.08,0,0,0,0,.06,.1]]
def score(w,entry,exit_share,detail=False):
 diff,z,b,phase,A=replay(w,K,entry,exit_share)
 T,V,O,D,M,P,U,Yaw,OK,Lane,Conf=A.transpose(2,0,1)
 straight=np.array([r[2]=='straight' for r in w])
 if straight.any():
  a=np.median(diff[:,0][:,straight],axis=1)
  print('straight',sum(straight),'median',np.median(a,0).round(3),'range',np.round([a.min(0),a.max(0)],2),'both',sum((a<0).all(1)))
  if detail:print('per window',np.median(diff[:,0][:,straight],axis=0).round(2))
 err=Yaw*V/57.29578-D
 for p in (1,2,3):
  mask=(phase==p)&(~straight[:,None]);mask[:,:8]=False
  if mask.any():
   base=np.mean(abs(err[mask]))
   e=np.mean(abs(err[mask]+b[:,0][:,mask]),1)
   print(['','entry','exit','steady'][p],round(mask.sum()/10,1),'s MAE baseline',round(base,4),'% change',np.percentile(100*(e/base-1),[0,50,100]).round(3))
 print('max command delta',np.max(abs(z)).round(4))
if __name__=='__main__':
 for e,x in [(0,0),(.04,.12),(.08,.16),(.12,.08)]:
  print(e,x);score([r for r in extract() if r[0]<25],e,x)
