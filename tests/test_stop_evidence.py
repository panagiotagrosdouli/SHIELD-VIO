import unittest
from shield_vio.ros2.stop_evidence import estimate_stop

STOP=10_000_000_000
END=STOP+2_000_000_000


def observations():
    return [{'timestamp_ns':t,'frame_id':'odom','child_frame_id':'base_link',
             'x':0.,'y':0.,'qx':0.,'qy':0.,'qz':0.,'qw':1.}
            for t in range(STOP,END+1,100_000_000)]


def commands():
    return [{'timestamp_ns':STOP,'linear_x':0,'reason':'completed'}]


class StopEvidenceTests(unittest.TestCase):
    def test_stationary_estimate(self):
        r=estimate_stop(observations(),commands(),STOP,END)
        self.assertTrue(r['confirmed']); self.assertFalse(r['motion_authorized'])
        self.assertFalse(r['truth_used'])

    def test_movement_and_return_fails(self):
        rows=observations(); rows[10]['x']=.1
        self.assertFalse(estimate_stop(rows,commands(),STOP,END)['confirmed'])

    def test_stale_duplicate_wrong_frame_and_nonzero_rejected(self):
        rows=observations()
        self.assertFalse(estimate_stop(rows[:-5],commands(),STOP,END)['confirmed'])
        rows[10]['timestamp_ns']=rows[9]['timestamp_ns']
        self.assertFalse(estimate_stop(rows,commands(),STOP,END)['confirmed'])
        rows=observations(); rows[10]['frame_id']='global'
        self.assertFalse(estimate_stop(rows,commands(),STOP,END)['confirmed'])
        cmd=commands()+[{'timestamp_ns':STOP+1,'linear_x':.08,'reason':'moving'}]
        self.assertFalse(estimate_stop(observations(),cmd,STOP,END)['confirmed'])

    def test_lack_of_stop_command_and_short_dwell_rejected(self):
        self.assertFalse(estimate_stop(observations(),[],STOP,END)['confirmed'])
        self.assertFalse(estimate_stop(observations(),commands(),STOP,END-1)['confirmed'])
