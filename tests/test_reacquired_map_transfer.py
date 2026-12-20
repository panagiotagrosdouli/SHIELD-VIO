import unittest
from scripts.evaluate_moving_vio_handoff import gate
from scripts.evaluate_reacquired_map_transfer import candidate
from shield_vio.ros2.recovery_contract import compose


def pose(t,x,frame='map'):
    return dict(timestamp_ns=round(t*1e9),x=x,y=0.,qx=0.,qy=0.,qz=0.,qw=1.,frame_id=frame)


def fixture():
    graph=[dict(pose(1,0.),node_id=1)]
    old_events=[dict(timestamp_ns=2_000_000_000,loop_closure_id=1,ref_id=2)]
    old_maps=[pose(t,.5) for t in (2.8,3,4,5,6,7,8,9)]
    prior=[pose(i/20,0.,'global') for i in range(20,59)]
    fresh=[pose(i/20,.4*max(0,min(1,(i/20-10)/5)),'global') for i in range(60,461)]
    original=gate(graph,old_events,old_maps,prior,[r for r in fresh if r['timestamp_ns']<10**10])
    motion=dict(start_ns=10**10,stop_ns=15*10**9,anchor_ns=original['anchor_ns'],
                map_from_vio=original['map_from_vio'])
    stop=dict(confirmed=True,truth_used=False,motion_authorized=False,
              stop_ns=15*10**9,window_end_ns=17*10**9)
    process=dict(prior_pid=1,fresh_pid=2,prior_group_stopped=True,fresh_source_copy=True,motion_authorized=False)
    new_events=[dict(timestamp_ns=18*10**9,loop_closure_id=1,ref_id=4)]
    new_maps=[pose(t,1.1) for t in (18,19,20,21,22)]
    return graph,old_events,old_maps,prior,fresh,new_events,new_maps,motion,stop,process


class MapTransferTests(unittest.TestCase):
    def test_map_transform_changed_without_odom_jump(self):
        r=candidate(*fixture())
        self.assertTrue(r['passed'],r)
        self.assertFalse(r['motion_authorized'])
        self.assertFalse(r['odom_transform_changed'])
        self.assertAlmostEqual(r['map_transform_change_m'],.2)
        self.assertAlmostEqual(compose(r['candidate_map_from_odom'],compose(r['odom_from_fresh'],(.4,0.,0.)))[0],1.1)

    def test_no_new_loop_or_old_evidence(self):
        f=fixture()
        f[5][0]['loop_closure_id']=0
        self.assertFalse(candidate(*f)['passed'])
        f=fixture()
        f[6][0]['timestamp_ns']=17*10**9
        self.assertFalse(candidate(*f)['passed'])

    def test_later_map_jump_and_vio_gap_fail(self):
        f=fixture()
        f[6][-1]['x']=1.5
        self.assertFalse(candidate(*f)['passed'])
        f=fixture()
        f[4][:]=[r for r in f[4] if not 16*10**9<=r['timestamp_ns']<=17*10**9]
        self.assertFalse(candidate(*f)['passed'])

    def test_original_anchor_must_be_reproduced(self):
        f=fixture()
        f[7]['map_from_vio']=[1.,0.,0.]
        self.assertFalse(candidate(*f)['passed'])
