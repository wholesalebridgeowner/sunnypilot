from adaptive20 import *
specs=[(0,.55,0,3),(2,.55,1,3)]
periods=[(780,960),(960,1140),(1200,1311),(1352,1426),(1482,1574),(1608,1632),(1668,1693)]
def collect(period):
 return {off:(v,u,b,c,t,l) for off,v,u,b,c,t,l in block(*period,specs)}
def report(data,off):
 group=[z[off] for z in data if off in z]
 if not group:return
 v,u,b,c,t,l=[np.concatenate(x,axis=-2 if i<4 else -1) for i,x in enumerate(zip(*group))]
 assert np.allclose(v[:,0],b) and np.allclose(u[:,0],c)
 q=stats(v[:,1],b);cmd=stats(u[:,1],c)
 print('offset',off,'n',len(b),'motion',np.median(q,0).round(2),'cmd',np.median(cmd,0).round(2),'all3',sum((q<0).all(1)),'all6',sum((np.c_[q,cmd]<0).all(1)))
 if not off:
  print('base',np.median(b,0).round(3),'sim',np.median(np.median(v[:,1],1),0).round(3),'ranges',q.min(0).round(2),q.max(0).round(2),'lane',np.median(l).round(1))
  print('window count improved by band',np.sum(np.median(v[:,1],0)<b,0),'starts',t.round(1))
if __name__=='__main__':
 ref();r=[collect(p) for p in periods]
 for name,group in [*zip(periods,[[z] for z in r]),('all after 9:16',r[1:]),('new after 9:22',r[3:]),('all morning',r)]:
  print(name)
  for off in [0,40,80]:report(group,off)
