import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.configure_moving_zupt import configure
from scripts.evaluate_moving_vio_handoff import evaluate_moving
from test_moving_vio_handoff import fixture


class ZuptProfile(unittest.TestCase):
    def test_strict_changes_only_fresh_disparity(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'estimator_config.yaml'; original='try_zupt: true\nzupt_chi2_multipler: 0 # only disparity\nzupt_max_disparity: 0.5 # threshold\nzupt_only_at_beginning: true\n'; p.write_text(original)
            r=configure(p,'strict_disparity'); self.assertEqual(p.read_text(),original); self.assertEqual(p.with_name('fresh_estimator_config.yaml').read_text(),original.replace('0.5','0.02')); self.assertNotEqual(r['fresh_config_sha256'],r['prior_config_sha256']); self.assertEqual(json.loads(p.with_name('fresh_zupt_receipt.json').read_text()),r)
    def test_original_is_identical(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'estimator_config.yaml'; p.write_text('try_zupt: true\nzupt_chi2_multipler: 0\nzupt_max_disparity: 0.5\n'); r=configure(p,'original'); self.assertEqual(r['prior_config_sha256'],r['fresh_config_sha256'])
    def test_unexpected_settings_rejected(self):
        with TemporaryDirectory() as d:
            p=Path(d)/'estimator_config.yaml'; p.write_text('try_zupt: false\nzupt_max_disparity: 0.5\n'); self.assertRaises(ValueError,configure,p,'strict_disparity')
    def test_aborted_trial_retains_diagnostic_and_fails(self):
        f=fixture(); f[7]['status']='interlock_stop'; f[7]['interlock']={'gate_passed':False}; r=evaluate_moving(*f); self.assertFalse(r['passed']); self.assertAlmostEqual(r['aborted_truth_displacement_m'],.4); self.assertFalse(r['interlock']['gate_passed'])


if __name__=='__main__': unittest.main()
