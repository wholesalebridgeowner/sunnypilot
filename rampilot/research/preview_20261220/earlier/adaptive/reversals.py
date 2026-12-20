from score import *
for held in (False,True):
    w=[r for r in extract() if (r[0]>=25)==held]
    print('Holdout' if held else 'Development')
    score(w,0,0)
    for e in (0,.12):
        _,z,b,p,a=replay(w,K,0,e)
        v=a[:,:,1];o=a[:,:,2];y=a[:,:,7]
        m=y+b[:,0]/v*57.29578
        pairs=[]
        for i,(_,_,category) in enumerate(w):
            if category!='straight':continue
            last=-20
            for k in range(14,156):
                s=np.sign(o[i,k-1])
                if k-last<10 or not s or o[i,k]*s>0 or s*y[i,k]<.1:continue
                if max(s*o[i,k-5:k])<.045 or min(s*o[i,k:k+5])>-.045 or max(s*o[i,k:k+3])>0:continue
                def area(x):return .1*np.maximum(0,s*x[...,i,k:k+7]).sum(-1)
                pairs.append((area(y),np.median(area(m))))
                last=k
        if pairs:print('exit weight',e,'reversal count',len(pairs),'baseline, replay degrees',np.median(pairs,axis=0),'median paired delta',np.median(np.diff(pairs,axis=1)))
    # null control
    diff,z,b,_,_=replay(w,[[0]*8])
    assert max(np.max(abs(x)) for x in (diff,z,b))<1e-9
