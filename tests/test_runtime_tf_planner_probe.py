import math
from types import SimpleNamespace as NS
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import yaml
from shield_vio.ros2.runtime_tf_planner_probe import select_goal, path_metrics
from scripts.configure_probe_planner import configure


def grid(value=0,yaw=0):
    p=NS(x=-2.,y=-2.); q=NS(w=math.cos(yaw/2),x=0.,y=0.,z=math.sin(yaw/2))
    return NS(info=NS(width=40,height=40,resolution=.1,origin=NS(position=p,orientation=q)),data=[value]*1600)


class ProbeTests(unittest.TestCase):
    def test_free_goal(self):
        x,y,a=select_goal(grid(),(0,0,0)); self.assertAlmostEqual(x,.55); self.assertAlmostEqual(y,0)
    def test_unknown_and_occupied_rejected(self):
        self.assertIsNone(select_goal(grid(-1),(0,0,0))); self.assertIsNone(select_goal(grid(100),(0,0,0)))
    def test_bad_grid_and_edge(self):
        g=grid(); g.info.resolution=0; self.assertIsNone(select_goal(g,(0,0,0)))
        self.assertIsNone(select_goal(grid(),(10,10,0)))
    def test_rotated_grid(self):
        g=grid(yaw=math.pi/2); g.info.origin.position.x=2
        self.assertIsNotNone(select_goal(g,(0,0,0)))
    def test_actual_path_metrics(self):
        path=NS(header=NS(frame_id='map'),poses=[NS(header=NS(frame_id='map'),pose=NS(position=NS(x=x,y=0,z=0))) for x in (0,.25,.5)])
        r,points=path_metrics(path,(0,0,0),(.5,0,0)); self.assertAlmostEqual(r['path_length_m'],.5); self.assertEqual(len(points),3)
        with self.assertRaises(ValueError): path_metrics(path,(1,0,0),(.5,0,0))
        with self.assertRaises(ValueError): path_metrics(path,(0,0,0),(1,0,0))
        path.poses[1].pose.position.x=math.nan
        with self.assertRaises(ValueError): path_metrics(path,(0,0,0),(.5,0,0))
    def test_planner_only(self):
        with TemporaryDirectory() as d:
            src=Path(d)/'src.yml'; dst=Path(d)/'dst.yml'
            src.write_text(yaml.safe_dump({'planner_server':{'ros__parameters':{}},'global_costmap':{'global_costmap':{'ros__parameters':{'plugins':['obstacle_layer'],'footprint':'old'}}},'controller_server':{'ros__parameters':{}}}))
            configure(src,dst); p=yaml.safe_load(dst.read_text()); c=p['global_costmap']['global_costmap']['ros__parameters']
            self.assertNotIn('controller_server',p); self.assertEqual(c['robot_base_frame'],'shield_probe_base'); self.assertEqual(c['plugins'],['static_layer','inflation_layer']); self.assertNotIn('footprint',c)


if __name__=='__main__': unittest.main()
