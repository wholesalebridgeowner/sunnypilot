import numpy as np
from scipy.signal import butter,sosfiltfilt
runs=np.load('outputs.npz')
def band(x,lo,hi):
 return np.std(sosfiltfilt(butter(3,[lo,hi],fs=10,btype='bandpass',output='sos'),x,axis=0)[30:-30],axis=0)
def changes(k):
 x=runs[k]
 vals=x[:,17:]*350
 print(k,'mask, slow 0.06-0.23, fast .25-.7, jitter .75-1.5, mean absolute change from current')
 stats=np.c_[band(vals,.06,.23),band(vals,.25,.70),band(vals,.75,1.5),np.mean(abs(vals-vals[:,15:]),0)]
 for m,row in enumerate(stats):print(m,*row.round(3))
def curves():
 z=runs['bend']
 t,u,dec,d,w,e,i,f,v,roll,fac,out,y,lane,conf,shift,boost=z[:,:17].T
 vals=z[:,17:]*350
 for start,end,sign in [(6,21,-1),(35,45,-1),(88,115,1)]:
  print('curve',start)
  q=(t>=start)&(t<end)
  print('mean current minus dec into bend',np.mean(sign*(vals[q,-1]-vals[q,0])))
  print('mean contribution of each change at current and peak absolute')
  for name,j in [('bend',1),('soft',2),('gyro',4),('share',8)]:
   a=sign*(vals[q,-1]-vals[q,15-j])
   print(name, np.round([np.mean(a),np.max(abs(a))],2))
  for a,b in [(start,start+4),(start+4,end-3),(end-3,end+1),(end+1,end+5)]:
   q=(t>=a)&(t<b)
   print(a,b,'mean old/current/noBoost/noGyro/sent',np.round(np.r_[vals[q][:,[0,15,14,11]].mean(0),350*out[q].mean()]*sign,2))
  for var in [-d*sign,y*v*sign]:
   q=np.where((t>=start-3)&(t<end+5))[0]
   print('cross .4 sustained for 3 ticks',np.round(t[q[np.flatnonzero(np.convolve((var[q]>.4).astype(int),np.ones(3),'valid')==3)[[0,-1]]+[0,2]]],2))
  print('sec req actual measured current Dec boost lane')
  for j in range(start-1,end+3):
   q=(t>=j)&(t<j+1)
   print(j,*np.round([np.mean(r[q]) for r in [-d*sign,y*v*sign,sign*(-d+e/(1+(np.interp(v,[0,10,20,30],[15,13,10,5])/v)**2)),vals[:,15]*sign,vals[:,0]*sign,-boost*175*sign,lane*sign]],2))
if __name__=='__main__':
 changes('am');changes('pm');curves()
