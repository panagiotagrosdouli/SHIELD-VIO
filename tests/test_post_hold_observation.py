import unittest

from scripts.evaluate_post_hold_observation import evaluate
from shield_vio.ros2.post_hold_observer import SECOND, HoldObserver, blackout_cancel


class PostHoldTest(unittest.TestCase):
    def test_tracker(self):
        tracker=HoldObserver()
        for i in range(25):
            t=30*SECOND+i*100_000_000
            wall=i/10
            tracker.echo((0.,)*6,wall)
            tracker.health(dict(stamp_ns=t,applied_v=0.,applied_w=0.,
                                sensor_ok=True,map_ok=True,scan_ok=True,heuristic_score=.3),wall)
        self.assertTrue(tracker.ready(t,wall,30*SECOND))
        self.assertFalse(tracker.ready(t,wall+1,30*SECOND))
        tracker.echo((0.,0.,.01),wall)
        self.assertFalse(tracker.ready(t,wall,30*SECOND))

    def test_offline_gate(self):
        mission=dict(start_ns=SECOND,end_ns=26*SECOND+100_000_000,
                     recovery_supervisor_state='HOLD_RELOCALIZE',recovery_cancel_confirmed=True,
                     mission_complete=False)
        self.assertTrue(blackout_cancel(mission))
        observation=dict(passed=True,motion_authorized=False,truth_used=False,observation_end_ns=34*SECOND)
        faults=[]
        for side in ('left','right'):
            for t in (26*SECOND,26*SECOND+50_000_000):
                faults.append(dict(stream=side,stamp_ns=t,applied_fault='camera_blackout',
                                   source_value=230400,published_value=0))
            for t in (31*SECOND,31*SECOND+50_000_000):
                faults.append(dict(stream=side,stamp_ns=t,applied_fault='none',source_value='',published_value=''))
        stamps=list(range(26*SECOND,34*SECOND+1,50_000_000))
        commands=[dict(sim_ns=t,state='HOLD_RELOCALIZE',applied_v=0.,applied_w=0.) for t in stamps]
        truth=[dict(timestamp_ns=t,x=0.,y=0.) for t in stamps]
        self.assertTrue(evaluate(mission,observation,faults,commands,truth)['passed'])
        commands[-1]['applied_v']=.01
        self.assertFalse(evaluate(mission,observation,faults,commands,truth)['passed'])
        commands[-1]['applied_v']=0.
        truth[-1]['x']=.11
        self.assertFalse(evaluate(mission,observation,faults,commands,truth)['passed'])
        truth[-1]['x']=0.
        self.assertFalse(evaluate(mission,observation,faults,commands,truth[::4])['passed'])
        self.assertFalse(evaluate(mission,observation,faults[:4],commands,truth)['passed'])


if __name__=='__main__':
    unittest.main()
