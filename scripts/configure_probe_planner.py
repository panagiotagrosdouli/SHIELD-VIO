"""Configure only the real Nav2 planner/global costmap for private probe frames."""
import argparse
from pathlib import Path
import yaml


def configure(template,output):
    p=yaml.safe_load(template.read_text()); planner=p['planner_server']; costmap=p['global_costmap']
    planner['ros__parameters']['use_sim_time']=True
    c=costmap['global_costmap']['ros__parameters']; c.update(use_sim_time=True,global_frame='map',robot_base_frame='shield_probe_base',robot_radius=.24,track_unknown_space=True,plugins=['static_layer','inflation_layer'])
    c.pop('footprint',None); c['static_layer']={'plugin':'nav2_costmap_2d::StaticLayer','map_topic':'/map','map_subscribe_transient_local':True}
    output.write_text(yaml.safe_dump({'planner_server':planner,'global_costmap':costmap},sort_keys=False))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--template',type=Path,required=True); p.add_argument('--output',type=Path,required=True); a=p.parse_args(); configure(a.template,a.output)
