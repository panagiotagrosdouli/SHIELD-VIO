import unittest
from scripts.patch_openvins_bootstrap_zupt import COND,transform
from scripts.bootstrap_zupt_evidence import cutoff_from_log,ready
from scripts.evaluate_moving_vio_handoff import evaluate_moving
from test_moving_vio_handoff import fixture


class BootstrapTests(unittest.TestCase):
    def test_patch_exact_camera_anchor(self):
        cpp='#include "VioManager.h"\n'+COND+'\n'+COND+'\n'+COND+'\n    // If the same state time, use the previous timestep decision\n    if (state->_timestamp != message.timestamp) {'
        new,h=transform(cpp,'  bool has_moved_since_zupt = false;')
        self.assertEqual(new.count('updaterZUPT != nullptr && !shield_zupt_bootstrap_closed'),3)
        self.assertIn('std::getenv("SHIELD_ZUPT_BOOTSTRAP_ONLY")',new); self.assertIn('message.timestamp - startup_time >= 1.0',new); self.assertIn('did_zupt_update = false;',new); self.assertIn('bool shield_zupt_bootstrap_closed = false;',h)
        with self.assertRaises(ValueError): transform(new,h)
    def test_marker_unique(self):
        log='[node] [SHIELD-ZUPT] bootstrap closed at 6.000000000\n'; self.assertEqual(cutoff_from_log(log),6*10**9); self.assertIsNone(cutoff_from_log(log+log)); self.assertIsNone(cutoff_from_log(''))
    def test_post_cutoff_support(self):
        f=fixture(); now=10*10**9; maps=[r for r in f[3] if r['timestamp_ns']<now]; fresh=[r for r in f[5] if r['timestamp_ns']<now]
        self.assertTrue(ready(6*10**9,maps,fresh,now)); self.assertFalse(ready(8*10**9,maps,fresh,now)); self.assertFalse(ready(None,maps,fresh,now)); self.assertFalse(ready(6*10**9,maps[:2],fresh,now))
    def test_motion_rejects_missing_cutoff(self):
        f=fixture(); f[7]['bootstrap_required']=True; self.assertFalse(evaluate_moving(*f)['passed']); f[7]['bootstrap_cutoff_ns']=6*10**9; self.assertTrue(evaluate_moving(*f)['passed'])


if __name__=='__main__': unittest.main()
