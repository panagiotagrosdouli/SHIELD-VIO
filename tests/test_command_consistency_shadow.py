import math
import unittest

from shield_vio.ros2.command_consistency_shadow import CommandConsistencyShadow, increment


class LiveCommandShadowTests(unittest.TestCase):
    def test_exact_arc(self):
        x,y,a=increment(1.,1.,math.pi/2)
        self.assertAlmostEqual(x,1.)
        self.assertAlmostEqual(y,1.)
        self.assertAlmostEqual(a,math.pi/2)

    def test_wrong_direction_observed_without_truth(self):
        monitor=CommandConsistencyShadow()
        for i in range(101):
            t=i*50_000_000
            wall=i*.05
            monitor.observe_command(t,.1,0.,wall)
            result=monitor.observe_odom(t,(-.1*wall,0.,0.),wall)
        self.assertEqual([x['window_s'] for x in result],[1,3,5])
        self.assertAlmostEqual(result[0]['residual_m'],.2)
        self.assertAlmostEqual(result[2]['residual_m'],1.)

    def test_missing_command_cannot_be_filled_from_future(self):
        m=CommandConsistencyShadow()
        for i in range(21):
            t=i*50_000_000
            result=m.observe_odom(t,(0.,0.,0.),i*.05)
        self.assertEqual(result,[])
        m.observe_command(1_000_000_000,.1,0.,1.01)
        self.assertEqual(m.observe_odom(1_050_000_000,(0.,0.,0.),1.05),[])

    def test_gap_and_stale_arrival_are_rejected(self):
        m=CommandConsistencyShadow()
        for i in range(21):
            t=i*50_000_000
            m.observe_command(t,.1,0.,i*.05)
            result=m.observe_odom(t,(0.,0.,0.),i*.05)
        self.assertEqual(len(result),1)
        self.assertEqual(m.observe_odom(1_050_000_000,(0.,0.,0.),2.),[])
        m.observe_command(1_300_000_000,.1,0.,2.01)
        self.assertEqual(m.observe_odom(1_300_000_000,(0.,0.,0.),2.01),[])

    def test_duplicate_odom_and_clock_reset(self):
        m=CommandConsistencyShadow()
        m.observe_command(50,0.,0.,1.)
        m.observe_odom(50,(0.,0.,0.),1.)
        self.assertEqual(m.observe_odom(50,(0.,0.,0.),1.01),[])
        self.assertEqual(m.observe_odom(49,(0.,0.,0.),1.02),[])
        m.observe_command(0,0.,0.,1.03)
        self.assertEqual(m.counts['epoch_resets'],1)
        self.assertFalse(m.odom)
        self.assertEqual(m.observe_odom(0,(0.,0.,0.),1.04),[])
        m.observe_command(1,float('nan'),0.,1.05)
        self.assertEqual(m.counts['invalid_commands'],1)
