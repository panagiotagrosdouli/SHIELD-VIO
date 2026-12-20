"""Private Nav2 controller configuration for a non-actuating simulator probe."""
import argparse
from pathlib import Path
import yaml


def configure(template, output):
    params=yaml.safe_load(template.read_text())
    controller=params['controller_server']
    settings=controller['ros__parameters']
    settings.update(use_sim_time=True,odom_topic='/shield_probe/odom',enable_stamped_cmd_vel=False)
    settings['progress_checker']['movement_time_allowance']=30.
    settings['FollowPath'].update(vx_max=.15,vx_min=-.10,vy_max=0.,wz_max=.5,visualize=False)
    local=params['local_costmap']
    c=local['local_costmap']['ros__parameters']
    c.update(use_sim_time=True,global_frame='shield_probe_odom',robot_base_frame='shield_probe_base',
             robot_radius=.24,track_unknown_space=True,plugins=['static_layer','inflation_layer'])
    c.pop('footprint',None)
    c['static_layer']={'plugin':'nav2_costmap_2d::StaticLayer','map_topic':'/map','map_subscribe_transient_local':True}
    output.write_text(yaml.safe_dump({'controller_server':controller,'local_costmap':local},sort_keys=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--template',type=Path,required=True); p.add_argument('--output',type=Path,required=True)
    a=p.parse_args(); configure(a.template,a.output)
