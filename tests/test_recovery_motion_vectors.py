import math
import unittest
from scripts.evaluate_recovery_motion_vectors import measure, rejection_diagnostic, vector
from test_moving_vio_handoff import pose


class MotionVectorTests(unittest.TestCase):
    def test_rotation_and_translation_invariance(self):
        v=vector((4.,7.,math.pi/2),(4.,8.,math.pi/2))
        self.assertAlmostEqual(v[0],1.)
        self.assertAlmostEqual(v[1],0.)

    def test_wrong_direction_not_hidden_by_equal_magnitude(self):
        truth=[pose(t,t) for t in (1,2)]
        vio=[pose(t,-t,'global') for t in (1,2)]
        stereo=[dict(pose(t,t,'odom'),child_frame_id='base_link') for t in (1,2)]
        result,_=measure(vio,stereo,truth,truth,10**9,2*10**9)
        self.assertEqual(result['command_vectors']['vio']['translation_m'],1.)
        self.assertEqual(result['command_vectors']['vio']['vector_error_m'],2.)
        self.assertEqual(result['command_vectors']['stereo']['vector_error_m'],0.)
        self.assertEqual(result['common_map_pairs'],2)

    def test_missing_and_invalid_associations_fail(self):
        truth=[pose(t,t) for t in (1,2)]
        vio=[pose(t,t,'global') for t in (1,2)]
        stereo=[dict(pose(t,t,'odom'),child_frame_id='base_link') for t in (1,2)]
        with self.assertRaises(ValueError):
            measure(vio,stereo,truth,truth,1,2*10**9)
        stereo[1]['frame_id']='global'
        with self.assertRaises(ValueError):
            measure(vio,stereo,truth,truth,10**9,2*10**9)

    def test_first_rejected_pair_attributes_map_jump(self):
        truth=[pose(t,t) for t in (1,2,3)]
        vio=[pose(t,t,'global') for t in (1,2,3)]
        stereo=[dict(pose(t,t,'odom'),child_frame_id='base_link') for t in (1,2,3)]
        maps=[pose(1,1),pose(2,2),pose(3,3.4)]
        motion={'anchor_ns':10**9,'map_from_vio':[0,0,0],
                'interlock':{'first_rejected_pair_ns':3*10**9,
                             'first_rejected_position_m':.4,'first_rejected_yaw_deg':0}}
        report=rejection_diagnostic(vio,stereo,maps,truth,motion)
        self.assertTrue(report['offline_residual_matches_live'])
        self.assertEqual(report['previous_map_ns'],2*10**9)
        self.assertAlmostEqual(report['relative_motion']['map']['vector_error_m'],.4)
        self.assertEqual(report['relative_motion']['vio']['vector_error_m'],0)
        motion['interlock']['first_rejected_position_m']=.3
        self.assertFalse(rejection_diagnostic(vio,stereo,maps,truth,motion)['offline_residual_matches_live'])

    def test_absent_rejected_pair_is_not_claimed(self):
        self.assertFalse(rejection_diagnostic([],[],[],[],{})['available'])
