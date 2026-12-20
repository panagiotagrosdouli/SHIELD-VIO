import math
import unittest
from scripts.evaluate_saved_map_vio_handoff import alignment,apply,evaluate_handoff,error


def pose(t,x,y=0.,yaw=0.,frame="map"):
    return dict(timestamp_ns=t,x=x,y=y,z=0.,qx=0.,qy=0.,
                qz=math.sin(yaw/2),qw=math.cos(yaw/2),frame_id=frame)


def fixture():
    g=[dict(pose(10**9,0),node_id=1)]
    m=[pose(10**9,10)]
    events=[dict(timestamp_ns=2*10**9,ref_id=8,loop_closure_id=1)]
    maps=[pose(t*10**9,.65) for t in range(2,15)]
    truth=[pose(t*10**9,10.65) for t in range(1,15)]
    prior=[pose(t*10**8,2.,frame="global") for t in range(10,40)]
    fresh=[pose(t*10**8,3.,frame="global") for t in range(50,150)]
    return g,m,events,maps,prior,fresh,truth


class TestHandoff(unittest.TestCase):
    def test_alignment_rotation_and_translation(self):
        src=(2.,3.,math.pi/2)
        dst=(5.,6.,0.)
        tf=alignment(src,dst)
        self.assertAlmostEqual(error(apply(tf,src),dst)[0],0.)
        self.assertAlmostEqual(error(apply(tf,src),dst)[1],0.)
        self.assertAlmostEqual(apply(tf,(2.,4.,math.pi/2))[0],6.)

    def test_fresh_epoch_static_handoff(self):
        result=evaluate_handoff(*fixture())
        self.assertTrue(result["passed"])
        self.assertFalse(result["motion_authorized"])
        self.assertFalse(result["alignment_uses_truth"])

    def test_overlapping_epoch_fails(self):
        g,m,e,p,old,new,t=fixture()
        self.assertFalse(evaluate_handoff(g,m,e,p,old,old,t)["passed"])

    def test_drift_after_anchor_fails(self):
        g,m,e,p,old,new,t=fixture()
        for row in new:
            if row["timestamp_ns"]>=7*10**9: row["x"]+=2
        self.assertFalse(evaluate_handoff(g,m,e,p,old,new,t)["passed"])

    def test_missing_localization_or_fresh_vio_fails(self):
        g,m,e,p,old,new,t=fixture()
        self.assertFalse(evaluate_handoff(g,m,[],p,old,new,t)["passed"])
        self.assertFalse(evaluate_handoff(g,m,e,p,old,[],t)["passed"])

    def test_truth_not_used_for_alignment(self):
        g,m,e,p,old,new,t=fixture()
        reference=evaluate_handoff(g,m,e,p,old,new,t)
        # Later trial truth disagrees, but early saved-map gate still passes.
        for r in t:
            if r["timestamp_ns"]>=8*10**9: r["x"]+=.09
        changed=evaluate_handoff(g,m,e,p,old,new,t)
        self.assertEqual(changed["map_from_fresh_vio"],reference["map_from_fresh_vio"])
