import unittest

from shield_vio.ros2.stereo_consistency_shadow import StereoConsistencyShadow


class StereoShadowTests(unittest.TestCase):
    def feed(self,m,i,lost=False,inliers=30):
        t=i*50_000_000
        wall=i*.05
        m.vio_pose(t,(-.1*wall,0.,0.),wall)
        m.stereo_pose(t,(.1*wall,0.,0.),wall)
        return m.stereo_quality(t,lost,inliers,wall)

    def test_wrong_direction_with_shared_speed(self):
        m=StereoConsistencyShadow()
        for i in range(101):
            rows=self.feed(m,i)
        self.assertEqual([r['window_s'] for r in rows],[1,3,5])
        self.assertAlmostEqual(rows[0]['residual_m'],.2)
        self.assertAlmostEqual(rows[2]['residual_m'],1.)

    def test_waits_for_matching_quality_and_vio(self):
        m=StereoConsistencyShadow()
        self.assertFalse(m.stereo_pose(0,(0.,0.,0.),0.))
        self.assertFalse(m.stereo_quality(0,False,10,.01))
        self.assertEqual(m.counts['matched_pairs'],0)
        m.vio_pose(0,(0.,0.,0.),.02)
        self.assertEqual(m.counts['matched_pairs'],1)

    def test_loss_resets_history_and_requires_fresh_window(self):
        m=StereoConsistencyShadow()
        for i in range(21):
            self.feed(m,i)
        self.assertEqual(m.counts['window_1_supported'],1)
        self.assertFalse(self.feed(m,21,lost=True))
        self.assertFalse(m.history)
        for i in range(22,42):
            self.assertFalse(self.feed(m,i))
        self.assertEqual(m.counts['window_1_supported'],1)
        self.assertEqual(len(self.feed(m,42)),1)

    def test_stale_quality_and_support_gap_break_continuity(self):
        m=StereoConsistencyShadow()
        for i in range(21):
            self.feed(m,i)
        m.stereo_pose(1_050_000_000,(0.,0.,0.),1.05)
        m.vio_pose(2_000_000_000,(0.,0.,0.),2.)
        m.stereo_pose(2_000_000_000,(0.,0.,0.),2.)
        self.assertFalse(m.stereo_quality(2_000_000_000,False,20,2.))
        self.assertGreater(m.counts['continuity_breaks'],0)
        self.assertEqual(len(m.history),1)
        self.assertFalse(m.stereo_quality(1_050_000_000,False,20,2.01))
        self.assertEqual(m.counts['old_quality'],1)

    def test_zero_inliers_not_valid_measurement(self):
        m=StereoConsistencyShadow()
        self.assertFalse(self.feed(m,0,inliers=0))
        self.assertEqual(m.counts['matched_pairs'],0)
