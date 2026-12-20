import unittest
from scripts.diagnose_moving_recovery import diagnostics
from test_moving_vio_handoff import fixture


class MovingDiagnostics(unittest.TestCase):
    def test_completed_motion(self):
        g,m,e,maps,prior,fresh,truth,receipt,cmd=fixture()
        result,series=diagnostics(receipt,fresh,maps,truth,cmd,'[ZUPT]: accepted')
        self.assertAlmostEqual(result['vio_translation_ratio'],1.); self.assertAlmostEqual(result['truth_displacement_m'],.4); self.assertEqual(result['zupt_accepted_log_count'],1); self.assertGreater(len(series),3)
    def test_frozen_vio_detected_without_claiming_recovery(self):
        g,m,e,maps,prior,fresh,truth,receipt,cmd=fixture()
        for r in fresh: r['x']=3
        receipt['status']='interlock_stop'; result,series=diagnostics(receipt,fresh,maps,truth,cmd,'')
        self.assertEqual(result['motion_status'],'interlock_stop'); self.assertEqual(result['vio_translation_ratio'],0.); self.assertGreater(result['max_map_vio_residual_m'],.15); self.assertNotIn('passed',result)
    def test_independent_map_truth_and_stereo(self):
        g,m,e,maps,prior,fresh,truth,receipt,cmd=fixture()
        for r in maps:
            if r['timestamp_ns']>=11e9: r['x']+=.2
        result,series=diagnostics(receipt,fresh,maps,truth,cmd,'',(10.,0.,0.),fresh)
        self.assertAlmostEqual(result['max_map_truth_error_m'],.2); self.assertAlmostEqual(result['max_vio_truth_error_m'],0.); self.assertAlmostEqual(result['stereo_odom_displacement_m'],.4)
    def test_no_motion(self):
        result,series=diagnostics({'status':'no_authorization'},[],[],[],[],''); self.assertEqual(series,[]); self.assertEqual(result['samples'],0)


if __name__=='__main__': unittest.main()
