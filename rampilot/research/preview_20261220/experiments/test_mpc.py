import unittest
import numpy as np
from mpc import feedback, Preview
from mpc_twin import simulate, segments, main, grid
from diagnose import design, power

class ReplayChecks(unittest.TestCase):
    def test_variance(self):
        y,b,_,_=design(segments(main))
        for x in (y,b,y-b):
            self.assertAlmostEqual(x.var(),power(x).sum())

    def test_queue(self):
        gain=feedback()
        self.assertLess(gain[0],0)
        self.assertLess(gain[1],0)
        self.assertGreater(np.linalg.norm(gain[3:10]),0)
        self.assertLess(gain[3:10].sum(),0)

    def test_trim(self):
        model=Preview(3)
        rng=np.random.default_rng(23)
        for j in range(100):
            u=rng.normal(0,.12,(3,8))
            z=model.step(np.full(3,j*.5),rng.normal(size=3),
                         rng.normal(size=3),u,np.ones(3,bool),np.arange(3))
            transient=u[:,-1]-model.mean
            self.assertTrue(np.all(z*transient<=0))
            self.assertTrue(np.all(abs(z)<=.4*abs(transient)+1e-10))
            self.assertEqual(z[0],0)

    def test_identity_and_queue(self):
        w=segments(main)[:2]
        r=simulate(w,grid()[:2])
        self.assertTrue(np.allclose(r['lane'][:,:,0],w[:,95:,9]))
        self.assertTrue(np.allclose(r['change'][...,:8],0))
        self.assertGreater(abs(r['weight'][:,:,1]-r['weight'][:,:,2]).max(),.001)
        self.assertLessEqual(abs(r['cmd']).max(),1)

    def test_prefix(self):
        w=segments(main)[:2]
        r=simulate(w,grid()[:2])
        w[:,175:,[2,6,7,12]]+=.2
        changed=simulate(w,grid()[:2])
        for key in ('weight','lane','cmd'):
            self.assertTrue(np.allclose(r[key][...,:80],changed[key][...,:80]))
