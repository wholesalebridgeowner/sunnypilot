from four import *
def check():
    for name in ('morning','smooth','dec','later','amall','pmall'):
        w=data[name]
        assert np.max(np.diff(w[:,95:,0],axis=1))<.13
        levels,fail,z=simulate(w,1,0,cases=cases[:1],modes=[0,1])
        assert np.allclose(z,0)
        base=levels[0,0]
        print(name, len(w), 'base',np.median(base,0).round(4), 'imu temperature',np.median(w[:,95:,19]).round(2))
        if name in ('amall','pmall'):
            for start,end in [(0,1200),(1200,1800),(1800,1e5)]:
                ind=(w[:,95,0]-(144 if name=='amall' else 18677))
                a=(ind>=start)&(ind<end)
                if a.any():print(start,len(ind[a]),'slow jitter lane',np.median(base[a],0)[[0,2,3]].round(3),'temp stiffness verticalSD',np.round([np.median(w[a,95:,19]),np.median(w[a,95:,12]),np.median(w[a,95:,17].std(1))],3))
    w=data['morning']
    a,f,z=simulate(w,1.3872391,144)
    assert not f.any() and np.isfinite(a).all()
    print("null command error",abs(z[:,0]).max()); assert np.max(abs(z[:,0])) < 1e-10
    w[:,200:,[2,3,4,7,12,14,16,17]]+=.03
    assert np.allclose(simulate(w,1.3872391,144,cases=cases[:1])[2][:,:,:,:105],z[:1,:,:,:105])
    print('morning median across cases', np.median(a,axis=(0,2))[:,:4].round(3))
    print('best jitter and range individually',np.min(np.median(a,axis=2)[:,:,:4],axis=(0,1)))
if __name__=='__main__':check()
