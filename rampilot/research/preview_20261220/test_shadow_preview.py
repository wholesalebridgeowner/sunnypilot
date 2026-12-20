import unittest
from dataclasses import replace
import numpy as np
from shadow_preview import Observation, RouteMatch, compare_preview, pending_motion

class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.cam=Observation(0,(0,1,10),(.002,)*3,.99)
        self.match=RouteMatch(0,40,1,2,True,False)
        self.s=np.arange(0,501,10)
    def run_case(self,m,cam=None,t=0):
        return compare_preview(t,30,cam or self.cam,(m,self.s,self.s*.002))
    def test_constant(self):
        for p in self.run_case(self.match):
            self.assertAlmostEqual(p['disagreement_mps2'],0)
    def test_reject_wrong_route(self):
        for kwargs in [dict(same_carriageway=False),dict(ambiguous=True),dict(cross_track_m=19),
                       dict(heading_error_deg=170),dict(stamp=1),dict(stamp=-2),dict(along_m=np.nan)]:
            for p in self.run_case(replace(self.match,**kwargs)):
                self.assertIsNone(p['prior_curvature'])
                self.assertIsNotNone(p['camera_curvature'])
    def test_missing_camera(self):
        for p in self.run_case(self.match,t=.3):
            self.assertIsNone(p['camera_curvature'])
            self.assertIsNone(p['disagreement_mps2'])
    def test_no_extrapolation(self):
        self.assertIsNone(self.run_case(self.match,t=.1)[-1]['camera_curvature'])
        self.s=self.s[:20]
        self.assertIsNone(self.run_case(self.match)[-1]['prior_curvature'])
    def test_gap(self):
        self.s=np.r_[self.s[:6],self.s[13:]]
        self.assertIsNone(self.run_case(self.match)[-1]['prior_curvature'])
    def test_yaw_and_symmetry(self):
        def sim(sign):
            return pending_motion(30,0,0,sign*.06,[sign*.06]*10,[0]*10,.1,.25)
        self.assertGreater(sim(1)[-1,0],0)
        np.testing.assert_allclose(sim(-1),-sim(1))
        self.assertAlmostEqual(pending_motion(30,0,0,.06,[.06]*10,[.002]*10,.1,.25)[-1,0],0)
    def test_invalid(self):
        with self.assertRaises(ValueError):
            pending_motion(30,0,0,0,[np.nan],[0],.1,.25)
if __name__=='__main__':unittest.main()
