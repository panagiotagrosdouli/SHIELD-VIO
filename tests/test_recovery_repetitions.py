import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from scripts.summarize_recovery_repetitions import CASES, OPENVINS, sha, summarize


class RepetitionTests(unittest.TestCase):
    def fixture(self,root):
        source=root/'source'; source.mkdir()
        (source/'map.db').write_text('map'); (source/'world.sdf').write_text('world')
        for name in CASES:
            case=root/name; config=case/'openvins/config'; config.mkdir(parents=True)
            for f in ('fresh_estimator_config.yaml','estimator_config.yaml'):
                (config/f).write_text('same')
            records={
                'receipt.json':{'source_map_sha256':sha(source/'map.db'),'source_world_sha256':sha(source/'world.sdf'),
                    'scenario':'near','spawn_x_m':.65,'spawn_y_m':0.,'spawn_yaw_rad':0.,
                    'spawn_provided_to_estimator':False,'motion_authorized':False},
                'openvins/config/fresh_zupt_receipt.json':{'profile':'bootstrap_only','bootstrap_only':True,
                    'fresh_config_sha256':sha(config/'fresh_estimator_config.yaml'),'prior_config_sha256':sha(config/'estimator_config.yaml')},
                'epoch_processes.json':{'prior_pid':1,'fresh_pid':2,'prior_group_stopped':True,'motion_authorized':False},
                'motion_receipt.json':{'status':'completed','stop_ns':12},
                'moving_report.json':{'passed':True},
                'live_stop_report.json':{'confirmed':True,'stop_ns':12,'motion_authorized':False},
                'post_motion_replan_report.json':{'passed':True,'live_stop_confirmed':True,'motion_authorized':False},
            }
            for path,record in records.items(): (case/path).write_text(json.dumps(record))
            (case/'runner_exit.txt').write_text('0')
            (case/'openvins_revision.txt').write_text(OPENVINS)
        return source

    def test_all_three_required_and_missing_case_counted(self):
        with TemporaryDirectory() as d:
            root=Path(d); source=self.fixture(root)
            self.assertTrue(summarize(root,source)['passed'])
            (root/CASES[0]/'post_motion_replan_report.json').unlink()
            r=summarize(root,source)
            self.assertFalse(r['passed']); self.assertEqual(r['counts']['passed'],2)
            self.assertEqual(r['counts']['moving_passed'],3)

    def test_failed_moving_can_still_confirm_stop(self):
        with TemporaryDirectory() as d:
            root=Path(d); source=self.fixture(root); case=root/CASES[0]
            (case/'moving_report.json').write_text(json.dumps({'passed':False}))
            (case/'motion_receipt.json').write_text(json.dumps({'status':'interlock_stop','stop_ns':12}))
            (case/'runner_exit.txt').write_text('1')
            r=summarize(root,source)
            self.assertFalse(r['passed']); self.assertEqual(r['counts']['moving_passed'],2)
            self.assertEqual(r['counts']['live_stop_confirmed'],3)
            self.assertEqual(r['counts']['post_motion_replan_passed'],2)

    def test_config_tampering_rejected(self):
        with TemporaryDirectory() as d:
            root=Path(d); source=self.fixture(root)
            (root/CASES[1]/'openvins/config/fresh_estimator_config.yaml').write_text('changed')
            r=summarize(root,source)
            self.assertFalse(r['same_verified_configuration']); self.assertFalse(r['passed'])
