import unittest
from scripts.evaluate_post_motion_replan import evaluate
from shield_vio.ros2.runtime_tf_planner_probe import post_motion_gate
from test_moving_vio_handoff import fixture, pose


class PostMotionReplan(unittest.TestCase):
    def test_gate_requires_completed_move_and_original_alignment(self):
        g,_,e,m,p,f,_,r,c=fixture()
        r['simulation_only']=True
        c.insert(0,{'timestamp_ns':'','linear_x':0,'reason':'waiting'})
        self.assertIsNotNone(post_motion_gate(r,c,g,e,m,p,f,17_100_000_000))
        r['status']='interlock_stop'
        self.assertIsNone(post_motion_gate(r,c,g,e,m,p,f,17_100_000_000))

    def test_offline_checks_stationary_after_stop(self):
        motion={'status':'completed','stop_ns':15_000_000_000,'map_from_vio':[0,0,0]}
        plans=[{'goal_id':str(i),'request_ns':16_000_000_000+i,'result_ns':17_000_000_000+i} for i in range(2)]
        planner={'passed':True,'after_motion':True,'truth_used':False,'motion_authorized':False,
                 'motion_stop_ns':motion['stop_ns'],'frozen_map_from_vio':[0,0,0],'plans':plans}
        truth=[pose(t/10,0) for t in range(150,172)]
        self.assertTrue(evaluate(motion,{'passed':True},planner,truth)['passed'])
        self.assertFalse(evaluate(motion,{'passed':False},planner,truth)['passed'])
        truth[10]['x']=.2
        self.assertFalse(evaluate(motion,{'passed':True},planner,truth)['passed'])


class PostMotionReportTests(unittest.TestCase):
    def test_denied_motion_retains_live_stop_without_planner_file(self):
        import json
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from scripts.evaluate_post_motion_replan import main
        with TemporaryDirectory() as d:
            root=Path(d)
            for name,data in {
                'motion_receipt.json':{'status':'interlock_stop','stop_ns':12},
                'moving_report.json':{'passed':False,'reason':'bounded simulator motion did not complete'},
                'live_stop_report.json':{'confirmed':True,'motion_authorized':False,'stop_ns':12},
            }.items():
                (root/name).write_text(json.dumps(data))
            with patch('sys.argv',['evaluate','--trial',d,'--require-live-stop']):
                with self.assertRaises(SystemExit) as exc: main()
            self.assertEqual(exc.exception.code,1)
            report=json.loads((root/'post_motion_replan_report.json').read_text())
            self.assertFalse(report['passed'])
            self.assertTrue(report['live_stop_confirmed'])
            self.assertEqual(report['motion_status'],'interlock_stop')
