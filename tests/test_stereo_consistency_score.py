import unittest
from scripts.evaluate_stereo_consistency import archived_windows, evaluate


def pose(t,x,frame='global'):
    return dict(timestamp_ns=round(t*1e9),x=x,y=0,z=0,qx=0,qy=0,qz=0,qw=1,
                frame_id=frame,child_frame_id='base_link')


class StereoScoreTests(unittest.TestCase):
    def trace(self):
        return dict(stamp_ns=2_000_000_000,anchor_ns=1_000_000_000,vio_stamp_ns=2_000_000_000,
                    vio_anchor_ns=1_000_000_000,window_s=1,stereo_dx_m=.1,stereo_dy_m=0.,
                    vio_dx_m=-.1,vio_dy_m=0.,residual_m=.2,arrival_wall_s=10.)

    def test_ground_truth_attribution_does_not_change_residual(self):
        result,records=evaluate([self.trace()],[pose(1,.1),pose(2,.2)],1_000_000_000,2_000_000_000)
        self.assertAlmostEqual(records[0]['vio_truth_error_m'],.2)
        self.assertAlmostEqual(records[0]['stereo_truth_error_m'],0.)
        self.assertEqual(result['windows']['1']['vio_larger_error_windows'],1)

    def test_forgery_and_missing_truth(self):
        trace=self.trace()
        result,records=evaluate([trace],[pose(1,.1)],1_000_000_000,2_000_000_000)
        self.assertEqual(result['missing_truth_windows'],1)
        self.assertFalse(records)
        trace['residual_m']=0.
        with self.assertRaises(ValueError):
            evaluate([trace],[pose(1,.1),pose(2,.2)],1_000_000_000,2_000_000_000)

    def test_exact_common_pairs_and_no_gap_bridging(self):
        times=[i*.05 for i in range(21)]
        vio=[pose(t,-.1*t) for t in times]
        stereo=[pose(t,.1*t,'odom') for t in times]
        self.assertEqual(len(archived_windows(vio,stereo,0,1_000_000_000)),1)
        stereo=[r for r in stereo if not 200_000_000<=r['timestamp_ns']<=700_000_000]
        self.assertFalse(archived_windows(vio,stereo,0,1_000_000_000))
