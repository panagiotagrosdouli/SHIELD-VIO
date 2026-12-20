import unittest
from scripts.evaluate_stationary_map_reacquisition import gate


def pose(t,x=0.):
    return dict(timestamp_ns=round(t*1e9),x=x,y=0.,qx=0.,qy=0.,qz=0.,qw=1.,frame_id='map')


def fixture():
    graph=[dict(pose(1),node_id=1)]
    mapping=[pose(1)]
    events=[dict(timestamp_ns=4_000_000_000,loop_closure_id=1,ref_id=2)]
    poses=[pose(t,.3) for t in (4,5,6)]
    truth=[pose(i/20,.3) for i in range(30,121)]
    motion={'status':'interlock_stop','stop_ns':1_500_000_000}
    stop={'confirmed':True,'truth_used':False,'motion_authorized':False,
          'stop_ns':motion['stop_ns'],'window_end_ns':3_500_000_000}
    process={'prior_group_stopped':True,'fresh_source_copy':True,'motion_authorized':False,
             'prior_pid':123,'fresh_pid':124}
    return graph,mapping,events,poses,truth,motion,stop,process


class StationaryReacquisitionTests(unittest.TestCase):
    def test_new_loop_and_stationarity(self):
        result=gate(*fixture())
        self.assertTrue(result['passed'],result)
        self.assertFalse(result['motion_authorized'])
        self.assertEqual(result['original_motion_status'],'interlock_stop')

    def test_repeated_pose_without_new_loop_rejected(self):
        f=fixture()
        f[2][0]['loop_closure_id']=0
        self.assertFalse(gate(*f)['passed'])

    def test_pre_stop_and_missing_process_receipt_rejected(self):
        f=fixture()
        f[3][0]['timestamp_ns']=3_000_000_000
        self.assertFalse(gate(*f)['passed'])
        f=fixture()
        f[7]['prior_group_stopped']=False
        self.assertFalse(gate(*f)['passed'])

    def test_motion_after_stop_and_missing_truth_rejected(self):
        f=fixture()
        f[4][-1]['x']=.5
        self.assertFalse(gate(*f)['passed'])
        f=fixture()
        del f[4][20:50]
        self.assertFalse(gate(*f)['passed'])
