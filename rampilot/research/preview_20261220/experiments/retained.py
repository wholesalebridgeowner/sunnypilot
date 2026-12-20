from four import *
print('Recorded startup prior was exactly 1.0. With the stationary session retained, S does nothing.')
for prior in [1.,1.3872391]:
 for name,origin in [('morning',144),('later',144)]:
    a,f,z=simulate(data[name],prior,origin)
    for i in [0,1,2,4,8,14,15]:
        delta=100*(a[:,i]/a[:,0]-1)
        print(name,prior,i,'levels',np.median(a[:,i],axis=(0,1))[:4].round(4),'paired slow jitter lane command jitter',np.median(delta,axis=(0,1))[[0,2,3,6]].round(3),'both',np.sum((np.median(a[:,i,:,2],1)<=1.18625)&(np.median(a[:,i,:,3],1)<=30.7104)))
    assert not f.any()
    if prior==1:assert np.allclose(a[:,0::2],a[:,1::2])
