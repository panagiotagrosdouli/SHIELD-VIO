import math
from types import SimpleNamespace
import unittest
from scripts.evaluate_moving_vio_handoff import evaluate_moving,gate,gate_with_diagnostics
from shield_vio.ros2.sim_handoff_motion import clear_front


def pose(t,x,frame='map'):
    return dict(timestamp_ns=round(t*1e9),x=x,y=0,z=0,qx=0,qy=0,qz=0,qw=1,frame_id=frame)


def fixture():
    start,end=10*10**9,15*10**9
    move=lambda t:.08*max(0,min(5,t-10))
    g=[dict(pose(1,0),node_id=1)]
    m=[pose(1,10)]
    e=[dict(timestamp_ns=2*10**9,ref_id=8,loop_closure_id=1)]
    maps=[pose(t,.65+move(t)) for t in range(2,18)]
    truth=[pose(t/10,10.65+move(t/10)) for t in range(10,180)]
    prior=[pose(t/10,2,'global') for t in range(10,40)]
    fresh=[pose(t/10,3+move(t/10),'global') for t in range(50,180)]
    r=gate(g,e,[x for x in maps if x['timestamp_ns']<start],prior,[x for x in fresh if x['timestamp_ns']<start])
    receipt=dict(status='completed',start_ns=start,stop_ns=end,anchor_ns=r['anchor_ns'],map_from_vio=r['map_from_vio'])
    commands=[dict(timestamp_ns=t*10**8,linear_x=.08,reason='bounded_motion') for t in range(100,150)]+[dict(timestamp_ns=end,linear_x=0,reason='completed')]
    return g,m,e,maps,prior,fresh,truth,receipt,commands


class MovingHandoff(unittest.TestCase):
    def test_motion_pass(self):
        r=evaluate_moving(*fixture()); self.assertTrue(r['passed'],r); self.assertAlmostEqual(r['truth_displacement_m'],.4)
    def test_no_motion_fails(self):
        f=fixture()
        for row in f[6]: row['x']=10.65
        self.assertFalse(evaluate_moving(*f)['passed'])
    def test_moving_drift_fails(self):
        f=fixture()
        for row in f[5]:
            if row['timestamp_ns']>=12e9: row['x']+=.5
        self.assertFalse(evaluate_moving(*f)['passed'])
    def test_forged_transform_fails(self):
        f=fixture(); f[7]['map_from_vio'][0]+=1
        self.assertFalse(evaluate_moving(*f)['passed'])
    def test_bad_command_evidence_fails(self):
        f=fixture(); f[8][0]['linear_x']=.5
        self.assertFalse(evaluate_moving(*f)['passed'])
    def test_unknown_loop_fails(self):
        f=fixture(); f[2][0]['loop_closure_id']=999
        self.assertIsNone(gate(f[0],f[2],f[3],f[4],f[5]))
    def test_gate_reports_exact_fixed_transform_rejection(self):
        f=fixture()
        for row in f[5]:
            if row['timestamp_ns']>=12e9: row['x']+=.5
        result,detail=gate_with_diagnostics(f[0],f[2],f[3],f[4],f[5])
        self.assertIsNone(result)
        self.assertEqual(detail['gate_reason'],'fixed-transform disagreement')
        self.assertEqual(detail['first_rejected_pair_ns'],12*10**9)
        self.assertAlmostEqual(detail['first_rejected_position_m'],.5)
    def test_gate_diagnostics_do_not_change_transform(self):
        f=fixture()
        result,detail=gate_with_diagnostics(f[0],f[2],f[3],f[4],f[5])
        self.assertEqual(result,gate(f[0],f[2],f[3],f[4],f[5]))
        self.assertEqual(detail['gate_reason'],'passed')
        self.assertEqual(result['map_from_vio'],f[7]['map_from_vio'])
        self.assertIsNone(gate_with_diagnostics(f[0],f[2],f[3],f[4],f[5][:1])[0])
    def test_lidar_interlock(self):
        scan=SimpleNamespace(ranges=[math.inf]*7,angle_min=-.6,angle_increment=.2,range_max=5.,range_min=.1)
        self.assertTrue(clear_front(scan)); scan.ranges[3]=.4; self.assertFalse(clear_front(scan)); scan.ranges[3]=math.nan; self.assertFalse(clear_front(scan))
    def test_abort_fails(self):
        f=fixture(); f[7]['status']='interlock_stop'; self.assertFalse(evaluate_moving(*f)['passed'])


if __name__=='__main__': unittest.main()
