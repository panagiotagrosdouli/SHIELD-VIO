import json
from pathlib import Path
import tempfile
import unittest

from scripts.compare_moving_profiles import CONTEXT_KEYS, sha, verify_context, verify_profile


class ProfileComparisonTests(unittest.TestCase):
    def test_context_must_match(self):
        receipt = dict.fromkeys(CONTEXT_KEYS, 'same')
        self.assertEqual(verify_context([receipt, receipt.copy()], 'same'), receipt)
        with self.assertRaisesRegex(ValueError, 'source map'):
            verify_context([receipt], 'different')
        with self.assertRaisesRegex(ValueError, 'trial context'):
            verify_context([receipt, dict(receipt, spawn_x_m=1)], 'same')

    def test_config_receipt_checks_actual_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / 'openvins/config'
            config.mkdir(parents=True)
            prior = config / 'estimator_config.yaml'
            fresh = config / 'fresh_estimator_config.yaml'
            prior.write_text('zupt_max_disparity: 0.5\n')
            fresh.write_text('zupt_max_disparity: 0.02\n')
            self.assertEqual(verify_profile(root, 'original', .5), sha(prior))
            (config / 'fresh_zupt_receipt.json').write_text(json.dumps({
                'profile': 'strict_disparity', 'fresh_disparity_px': .02,
                'prior_config_sha256': sha(prior), 'fresh_config_sha256': sha(fresh),
            }))
            self.assertEqual(verify_profile(root, 'strict_disparity', .02), sha(fresh))
            fresh.write_text('zupt_max_disparity: 0.8\n')
            with self.assertRaisesRegex(ValueError, 'receipt mismatch'):
                verify_profile(root, 'strict_disparity', .02)
