"""Record actual RTAB-Map outputs; never generate SHIELD risk or command velocity."""
from __future__ import annotations

import argparse
import csv
import json
import math
import signal
import time
from pathlib import Path


def summarize(refs, loops, graph_ids, cloud_points, min_nodes=10, grid_cells=0):
    return {
        "graph_nodes": len(graph_ids),
        "processed_nodes": len(refs),
        "reported_unique_loop_pairs": len(loops),
        "max_cloud_points": cloud_points,
        "max_observed_grid_cells": grid_cells,
        "mapping_observed": len(graph_ids) >= min_nodes and (cloud_points > 0 or grid_cells > 0),
        "loop_closure_reported": bool(loops),
        "confirmatory": False,
        "accuracy_validated": False,
        "physical_safety_validated": False,
    }


def main():
    import rclpy
    from geometry_msgs.msg import PoseWithCovarianceStamped
    from nav_msgs.msg import Odometry, OccupancyGrid
    from rclpy.executors import ExternalShutdownException
    from rclpy.signals import SignalHandlerOptions
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from rtabmap_msgs.msg import Info, MapGraph
    from sensor_msgs.msg import PointCloud2

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--duration", type=float, default=300.)
    parser.add_argument("--odom-topic", default="/shield_slam/odom")
    parser.add_argument("--min-nodes", type=int, default=10)
    parser.add_argument("--require-loop", action="store_true")
    parser.add_argument("--grid-topic", default="")
    args = parser.parse_args()
    if not math.isfinite(args.duration) or args.duration <= 0 or args.min_nodes < 2:
        parser.error("positive duration and min-nodes >=2 required")
    args.output.mkdir(parents=True, exist_ok=False)
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    stopping = False

    def stop_signal(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop_signal)
    signal.signal(signal.SIGINT, stop_signal)
    node = rclpy.create_node("shield_slam_evidence")
    qos = QoSProfile(depth=100, reliability=ReliabilityPolicy.BEST_EFFORT)
    refs, loops, graph_ids = set(), set(), set()
    cloud_points = 0
    grid_cells = 0
    stamps = {}
    last_graph = {}
    rows = []
    streams = {}
    last_stamp = {}

    def ns(msg):
        return msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec

    def pose_values(p):
        return [p.position.x, p.position.y, p.position.z,
                p.orientation.x, p.orientation.y, p.orientation.z, p.orientation.w]

    def info(msg):
        if msg.ref_id > 0:
            refs.add(msg.ref_id)
            stamps[msg.ref_id] = ns(msg)
            if msg.loop_closure_id > 0 and msg.loop_closure_id != msg.ref_id:
                loops.add(tuple(sorted((msg.ref_id, msg.loop_closure_id))))
        rows.append((ns(msg), msg.ref_id, msg.loop_closure_id, msg.proximity_detection_id))

    def graph(msg):
        nonlocal graph_ids, last_graph
        if len(msg.poses_id) != len(msg.poses):
            return
        candidate = {i: pose_values(p) for i, p in zip(msg.poses_id, msg.poses) if i > 0}
        if candidate and all(all(math.isfinite(x) for x in p) for p in candidate.values()):
            last_graph = candidate
            graph_ids = set(candidate)

    def cloud(msg):
        nonlocal cloud_points
        if msg.data:
            cloud_points = max(cloud_points, msg.width * msg.height)

    def grid(msg):
        nonlocal grid_cells
        grid_cells = max(grid_cells, sum(0 <= x <= 100 for x in msg.data))

    def trajectory(msg, key):
        p = pose_values(msg.pose.pose)
        t = ns(msg)
        if t > last_stamp.get(key, 0) and all(math.isfinite(x) for x in p):
            streams[key].writerow([t, *p, msg.header.frame_id])
            last_stamp[key] = t

    node.create_subscription(Info, "/shield_slam/info", info, qos)
    node.create_subscription(MapGraph, "/shield_slam/mapGraph", graph, qos)
    node.create_subscription(PointCloud2, "/shield_slam/cloud_map", cloud, qos)
    node.create_subscription(Odometry, args.odom_topic, lambda m: trajectory(m, "odom"), qos)
    node.create_subscription(PoseWithCovarianceStamped, "/shield_slam/localization_pose",
                             lambda m: trajectory(m, "online_map_pose"), qos)
    if args.grid_topic:
        node.create_subscription(OccupancyGrid, args.grid_topic, grid,
                                 QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
    handles = []
    columns = ["timestamp_ns", "x", "y", "z", "qx", "qy", "qz", "qw", "frame_id"]
    def checkpoint():
        with (args.output / "loop_events.tmp").open("w", newline="") as h:
            writer = csv.writer(h)
            writer.writerow(["timestamp_ns", "ref_id", "loop_closure_id", "proximity_id"])
            writer.writerows(rows)
        with (args.output / "optimized_graph.tmp").open("w", newline="") as h:
            writer = csv.writer(h)
            writer.writerow(["node_id", *columns[:-1]])
            for i, p in sorted(last_graph.items()):
                writer.writerow([i, stamps.get(i, ""), *p])
        (args.output / "loop_events.tmp").replace(args.output / "loop_events.csv")
        (args.output / "optimized_graph.tmp").replace(args.output / "optimized_graph.csv")
        report = summarize(refs, loops, graph_ids, cloud_points, args.min_nodes, grid_cells)
        report["graph_nodes_with_source_stamp"] = len(graph_ids.intersection(stamps))
        report["passed"] = report["mapping_observed"] and (
            not args.require_loop or report["loop_closure_reported"])
        (args.output / "summary.tmp").write_text(json.dumps(report, indent=2) + "\n")
        (args.output / "summary.tmp").replace(args.output / "summary.json")
        return report

    try:
        for key in ("odom", "online_map_pose"):
            h = (args.output / f"{key}.csv").open("w", newline="")
            handles.append(h)
            streams[key] = csv.writer(h)
            streams[key].writerow(columns)
        until = time.monotonic() + args.duration
        next_checkpoint = 0.
        while rclpy.ok() and not stopping and time.monotonic() < until:
            rclpy.spin_once(node, timeout_sec=0.2)
            if time.monotonic() >= next_checkpoint:
                for h in handles:
                    h.flush()
                checkpoint()
                next_checkpoint = time.monotonic() + 2.
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        for h in handles:
            h.close()
        report = checkpoint()
        node.destroy_node()
        rclpy.try_shutdown()
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
