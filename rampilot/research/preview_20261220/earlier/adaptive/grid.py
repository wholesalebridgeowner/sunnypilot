from Adaptive import *
w=[r for r in extract() if r[0]<25 and r[2]=='straight']
K=np.eye(8)*.12
diff,z,*_=replay(w,K)
for k in range(len(K)):
 a=np.median(diff[:,k],axis=1)
 print(k,np.median(a,axis=0).round(3),np.max(a,axis=0).round(2),sum((a<0).all(1)))
K=np.array([[.12,.08,0,0,0,0,0,x] for x in [.08,.12,.16,.2]]+[[.08,.08,0,0,0,0,.06,.1],[.1,.1,0,0,0,0,.08,.12]])
diff,z,*_=replay(w,K)
for k in range(len(K)):
 a=np.median(diff[:,k],axis=1)
 print(k,np.median(a,axis=0).round(3),np.max(a,axis=0).round(2),sum((a<0).all(1)),np.max(abs(z[:,k])).round(3))
