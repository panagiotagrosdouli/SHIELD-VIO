import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import yaml
from scripts.configure_probe_controller import configure
from shield_vio.ros2.controller_probe import valid_command


class ControllerProbeTests(unittest.TestCase):
    def test_command_limit(self):
        self.assertTrue(valid_command([.15,0,0,0,0,.5]))
        self.assertFalse(valid_command([.4,0,0,0,0,0]))
        self.assertFalse(valid_command([0,0,0,0,0,math.nan]))
        self.assertFalse(valid_command([0,.1,0,0,0,0]))

    def test_private_configuration(self):
        with TemporaryDirectory() as d:
            src=Path(d)/'src.yml'; dst=Path(d)/'dst.yml'
            src.write_text(yaml.safe_dump({'controller_server':{'ros__parameters':{'progress_checker':{},'FollowPath':{}}},
                'local_costmap':{'local_costmap':{'ros__parameters':{'footprint':'old'}}},'behavior_server':{}}))
            configure(src,dst); result=yaml.safe_load(dst.read_text())
            self.assertEqual(set(result),{'controller_server','local_costmap'})
            self.assertEqual(result['controller_server']['ros__parameters']['odom_topic'],'/shield_probe/odom')
            c=result['local_costmap']['local_costmap']['ros__parameters']
            self.assertEqual(c['robot_base_frame'],'shield_probe_base')
            self.assertEqual(c['global_frame'],'shield_probe_odom')
            self.assertEqual(c['plugins'],['static_layer','inflation_layer'])
