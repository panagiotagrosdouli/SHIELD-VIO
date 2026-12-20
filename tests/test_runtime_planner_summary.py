import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.summarize_runtime_planner_probes import score_case


class PlannerSummaryTests(unittest.TestCase):
    def test_missing_and_failed_runs_do_not_pass(self):
        with TemporaryDirectory() as d:
            case = Path(d)
            self.assertFalse(score_case(case, 'near', 'map', 'world')['passed'])
            (case / 'runner_exit.txt').write_text('1')
            self.assertFalse(score_case(case, 'near', 'map', 'world')['passed'])

    def test_both_distinct_plans_and_provenance_required(self):
        with TemporaryDirectory() as d:
            case = Path(d)
            (case / 'runner_exit.txt').write_text('0')
            receipt = {'scenario': 'near', 'spawn_x_m': .65, 'spawn_y_m': 0., 'spawn_yaw_rad': 0.,
                       'source_map_sha256': 'map', 'source_world_sha256': 'world',
                       'spawn_provided_to_estimator': False, 'motion_authorized': False}
            (case / 'receipt.json').write_text(json.dumps(receipt))
            handoff = {'passed': True, 'motion_authorized': False, 'alignment_uses_truth': False,
                       'max_truth_position_error_m': .2, 'max_truth_yaw_error_deg': 1.}
            (case / 'handoff_report.json').write_text(json.dumps(handoff))
            plan = {'poses': 2, 'start_error_m': .02, 'endpoint_error_m': 0., 'path_length_m': .5}
            planner = {'passed': True, 'motion_authorized': False, 'truth_used': False,
                       'live_tf_samples': 30, 'plans': [plan | {'goal_id': 'a'}, plan | {'goal_id': 'b'}]}
            path = case / 'tf_planner_report.json'
            path.write_text(json.dumps(planner))
            for i in (1, 2):
                (case / f'nav2_path_{i}.csv').write_text('x_m,y_m\n0,0\n.5,0\n')
            self.assertTrue(score_case(case, 'near', 'map', 'world')['passed'])
            self.assertFalse(score_case(case, 'far', 'map', 'world')['passed'])
            planner['plans'][1]['goal_id'] = 'a'
            path.write_text(json.dumps(planner))
            self.assertFalse(score_case(case, 'near', 'map', 'world')['passed'])
