import unittest
from dataclasses import replace
import numpy as np
from shadow_preview import Observation
from response_forecast import adapt, identify, forecast, queued_targets, history_at
from paired_replay import ROOT, fit_reference
from closed_replay import GRID, simulate, pending, road_change


class Check(unittest.TestCase):
    def setUp(self):
        t = np.arange(500)*.1
        self.x = np.column_stack((t,t*0+28,.1*np.sin(t),.2*np.sin(t-.6),
                                  .007*np.sin(t-.83),0*t))
        self.ref = identify(self.x[:150],'calibration')
        self.cam = Observation(40.,(0.,1.,3.),(0.,.001,.001),.95)

    def test_future_independence(self):
        def run(x):
            m = adapt(x,40.,self.ref)
            self.assertIn('trailing',m.source)
            return forecast(x,40.,m,self.cam)['path']
        a = run(self.x)
        self.x[401:,1:] = np.nan
        np.testing.assert_array_equal(a,run(self.x))

    def test_missing(self):
        for stamp in (40.01,39.79):
            cam = replace(self.cam,stamp=stamp)
            with self.assertRaises(ValueError):
                forecast(self.x,40.,self.ref,cam)
            self.assertEqual(road_change(cam,40.,28.),0)
        for bad in (self.x[:397],np.delete(self.x,398,axis=0),self.x[:4]):
            with self.assertRaises(ValueError):
                forecast(bad,40.,self.ref)

    def test_sign(self):
        self.x[:,2:] = 0
        self.assertLess(forecast(self.x,40.,self.ref,self.cam)['path'][-1,0],0)
        self.x[399:401,2] = .2
        a = forecast(self.x,40.,replace(self.ref,delay=5))
        self.assertFalse(a['lane_relative'])
        self.assertGreater(a['path'][-1,0],0)
        self.assertEqual(a['path'][0,0],0)

    def test_vectorized_queue(self):
        h = history_at(self.x,40.)
        for lag in range(4):
            model = replace(self.ref,yaw_lag=lag)
            z = forecast(h,40.,model,steps=10)
            dy,dx = pending(h[:,2][None],model,28.,h[:,3])
            self.assertAlmostEqual(dy[0],28*(z['path'][-1,2]-h[-1,4]))
            self.assertAlmostEqual(dx[0],forecast(h,40.,model,steps=10)['path'][-1,0]-
                                   forecast(h,40.,replace(model,coupling=0),steps=10)['path'][-1,0],places=4)
            np.testing.assert_array_equal(z['queued'][:5],queued_targets(h,model,5))

    def test_closed_prefix_and_fallback(self):
        a = np.load(ROOT/'controller/outputs.npz')['bend'][:120].copy()
        ref = fit_reference(np.load(ROOT/'controller/traces.npz'))
        b = simulate(a,ref,GRID[:2])
        np.testing.assert_array_equal(b[0][:,4],b[0][:,5])
        c = simulate(a,ref,GRID[:2],lambda t,v:replace(self.cam,stamp=t))
        self.assertGreater(np.max(abs(b[0][:,5]-c[0][:,5])),.01)
        a[90:,1:] *= .9
        for x,y in zip(b[:3],simulate(a,ref,GRID[:2])[:3]):
            np.testing.assert_array_equal(x[...,:90],y[...,:90])

if __name__=='__main__':
    unittest.main()
