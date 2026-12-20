from adaptive20 import *
specs=list(product([1],[.18,.32,.55],[0,1,2,3],[0,1,2]))
result=list(block(780,960,specs))
for i,s in enumerate(specs):
 x=np.array([[np.median(stats(v[:,i],b),0),np.median(stats(u[:,i],c),0)] for _,v,u,b,c,*_ in result])
 print(i,s,np.median(x,0).round(2).flatten(),x[:,0,1:].max(0).round(2))
