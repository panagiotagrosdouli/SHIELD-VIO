import math
import unittest
from shield_vio.ros2.map_correction_shadow import CorrectionShadow,Observation
from scripts.replay_map_correction_shadow import replay
from test_moving_vio_handoff import fixture


def obs(i,dx=0.,map_shift=0.):
    return Observation((i+1)*10**9,(i*.08,0.,0.),(i*.08+dx,0.,0.),(1+i*.08+map_shift,2.,0.))


class CorrectionTests(unittest.TestCase):
    def test_consistent_candidate_does_not_authorize(self):
        c=CorrectionShadow()
        for i in range(4): r=c.step(obs(i))
        self.assertAlmostEqual(r['candidate'][0],1.); self.assertAlmostEqual(r['candidate'][1],2.); self.assertFalse(r['motion_authorized'])
    def test_map_jump_rejected(self):
        c=CorrectionShadow()
        for i in range(4): c.step(obs(i))
        r=c.step(obs(4,map_shift=.3)); self.assertIsNone(r['candidate']); self.assertEqual(r['reason'],'inconsistent global map corrections')
    def test_local_disagreement_rejected(self):
        c=CorrectionShadow(); c.step(obs(0)); r=c.step(obs(1,dx=.5)); self.assertIsNone(r['candidate']); self.assertEqual(r['reason'],'local VIO/stereo disagreement')
    def test_gap_and_invalid_rejected(self):
        c=CorrectionShadow(); c.step(obs(0)); self.assertIsNone(c.step(obs(5))['candidate']); self.assertIsNone(c.step(obs(6,dx=math.nan))['candidate'])
    def test_missing_stereo_is_explicit(self):
        f=fixture(); result,trace=replay(f[3],f[5],[],f[7]); self.assertEqual(trace,[]); self.assertFalse(result['motion_authorized']); self.assertIn('missing',result['reason'])


if __name__=='__main__': unittest.main()
