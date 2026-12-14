"""Adapt installed Jazzy Nav2 defaults to live RTAB-Map grid and lidar."""
import argparse
from pathlib import Path
import yaml


def build(template, output):
    params = yaml.safe_load(template.read_text())
    for name in ("global_costmap", "local_costmap"):
        p = params[name][name]["ros__parameters"]
        p.update({"robot_base_frame": "base_link", "robot_radius": .24,
                  "track_unknown_space": name == "global_costmap"})
        p.pop("footprint", None)
        p["plugins"] = (["static_layer", "obstacle_layer", "inflation_layer"]
                        if name == "global_costmap" else ["obstacle_layer", "inflation_layer"])
        p["obstacle_layer"] = {"plugin": "nav2_costmap_2d::ObstacleLayer", "enabled": True,
                               "observation_sources": "scan", "scan": {
                                   "topic": "/mission/scan", "data_type": "LaserScan",
                                   "clearing": True, "marking": True,
                                   "obstacle_max_range": 6., "raytrace_max_range": 8.}}
        p["static_layer"] = {"plugin": "nav2_costmap_2d::StaticLayer",
                             "map_topic": "/map", "map_subscribe_transient_local": True}
    for name in ("bt_navigator", "velocity_smoother", "controller_server"):
        p = params[name]["ros__parameters"]
        p["odom_topic"] = "/mission/odom"
    for name in ("controller_server", "behavior_server", "velocity_smoother", "collision_monitor"):
        params[name]["ros__parameters"]["enable_stamped_cmd_vel"] = False
    controller = params["controller_server"]["ros__parameters"]
    controller["progress_checker"]["movement_time_allowance"] = 20.
    controller["FollowPath"].update({"vx_max": .15, "vx_min": -.10, "vy_max": 0.,
                                      "wz_max": .5, "batch_size": 500, "visualize": False})
    controller["progress_checker"]["required_movement_radius"] = .15
    collision = params["collision_monitor"]["ros__parameters"]
    collision["base_frame_id"] = "base_link"
    collision["scan"]["topic"] = "/mission/scan"
    smoother = params["velocity_smoother"]["ros__parameters"]
    smoother["max_velocity"], smoother["min_velocity"] = [.15, 0., .5], [-.15, 0., -.5]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(yaml.safe_dump(params, sort_keys=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--template", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    build(a.template, a.output)
