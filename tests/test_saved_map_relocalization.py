import unittest
from scripts.evaluate_saved_map_relocalization import evaluate


def pose(t,x,y=0.,frame="map"):
    return dict(timestamp_ns=t,x=x,y=y,z=0.,qx=0.,qy=0.,qz=0.,qw=1.,frame_id=frame)


class RelocalizationTest(unittest.TestCase):
    def fixtures(self):
        graph=[dict(pose(1_000_000_000,0),node_id=1)]
        mapping=[pose(1_000_000_000,10)]
        events=[dict(timestamp_ns=2_000_000_000,ref_id=8,loop_closure_id=1)]
        estimates=[pose(t*10**9,.65) for t in (2,3,4)]
        truth=[pose(t*10**9,10.65) for t in (1,2,3,4)]
        return graph,mapping,events,estimates,truth

    def test_exact_map_anchor(self):
        self.assertTrue(evaluate(*self.fixtures())["passed"])

    def test_no_loop_no_pass(self):
        g,m,e,p,t=self.fixtures()
        self.assertFalse(evaluate(g,m,[],p,t)["passed"])

    def test_wrong_place_and_wrong_frame(self):
        g,m,e,p,t=self.fixtures()
        self.assertFalse(evaluate(g,m,e,[pose(i*10**9,3) for i in (2,3,4)],t)["passed"])
        self.assertFalse(evaluate(g,m,e,[pose(i*10**9,.65,frame="odom") for i in (2,3,4)],t)["passed"])

    def test_duplicate_events_do_not_prove_pose_support(self):
        g,m,e,p,t=self.fixtures()
        self.assertFalse(evaluate(g,m,e*4,p[:1]*4,t)["passed"])

    def test_motion_disqualifies_stationary_trial(self):
        g,m,e,p,t=self.fixtures()
        t[-1]=pose(4*10**9,11.)
        self.assertFalse(evaluate(g,m,e,p,t)["passed"])

    def test_wrong_saved_node_and_missing_truth_fail(self):
        g,m,e,p,t=self.fixtures()
        e[0]["loop_closure_id"]=999
        self.assertFalse(evaluate(g,m,e,p,t)["passed"])
        self.assertFalse(evaluate(g,m,e,p,[])["passed"])
