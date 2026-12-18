"""Pure-Python integration contracts for the opt-in Gazebo indoor scene."""

import csv
import hashlib
import json
import math
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from scripts.build_gazebo_indoor_world import build
from scripts.build_gazebo_mission_world import build as build_lab
from scripts.evaluate_indoor_mission import compare_pair, verify_faults
from scripts.indoor_run_manifest import manifest
from scripts.run_indoor_matrix import plan
from shield_vio.ros2.gazebo_stereo_bridge import rig_from_world
from shield_vio.ros2.mission_policy import fault_at, obstacle_target
from shield_vio.ros2.simulation_profiles import (
    goal_route, obstacle_position_target, scheduled_fault, validate_options,
)

BASE = Path(__file__).resolve().parents[1] / "assets/simulation/shield_lab_robot.sdf"


class IndoorTests(unittest.TestCase):
    def test_seed_determinism_and_sensor_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b, c, lab = (Path(tmp) / x for x in ("a.sdf", "b.sdf", "c.sdf", "lab.sdf"))
            build(BASE, a, 1729)
            build(BASE, b, 1729)
            build(BASE, c, 1730)
            build_lab(BASE, lab)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertNotEqual(a.read_bytes(), c.read_bytes())
            roots = [ET.parse(p).getroot().find("world") for p in (a, c, lab)]
            robots = [w.find("model[@name='shield_lab_robot']") for w in roots]
            self.assertEqual(ET.tostring(robots[0]), ET.tostring(robots[2]))
            self.assertEqual(ET.tostring(robots[0]), ET.tostring(robots[1]))
            _, baseline = rig_from_world(a)
            self.assertAlmostEqual(baseline, 0.12)
            self.assertEqual(roots[0].get("name"), "shield_lab")
            self.assertEqual(len([m for m in roots[0].findall("model")
                                  if m.get("name", "").startswith("indoor_partition_")]), 3)
            # Seed changes appearances, not collision geometry or robot trajectory.
            def collisions(world):
                return [(m.get("name"), m.findtext("pose"), ET.tostring(collision))
                        for m in world.findall("model") for collision in m.findall("link/collision")]
            self.assertEqual(collisions(roots[0]), collisions(roots[1]))

    def test_route_clearance_and_obstacle_joint_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.sdf"
            build(BASE, path)
            world = ET.parse(path).getroot().find("world")
            obstacles = []
            for model in world.findall("model"):
                if not (model.findtext("static") == "true" and model.findtext("pose")):
                    continue
                dims = model.findtext("link/collision/geometry/box/size")
                if not dims:
                    continue
                x, y, _, _, _, yaw = map(float, model.findtext("pose").split())
                w, h, _ = map(float, dims.split())
                if abs(yaw) > 1:
                    w, h = h, w
                obstacles.append((model.get("name"), x, y, w, h))
            route = [(0.0, 0.0, 0.0), *goal_route("indoor")]
            self.assertEqual(route[-1][:2], (0.0, 0.0))
            for start, end in zip(route, route[1:]):
                for k in range(101):
                    x = start[0] + (end[0] - start[0]) * k / 100
                    y = start[1] + (end[1] - start[1]) * k / 100
                    for name, ox, oy, width, height in obstacles:
                        dist = math.hypot(max(abs(x - ox) - width / 2, 0),
                                          max(abs(y - oy) - height / 2, 0))
                        self.assertGreater(dist, 0.30, name)
            limit = world.find("model[@name='crossing_obstacle']/joint[@name='slide']/axis/limit")
            for t in (0, 12, 24, 36):
                target = obstacle_position_target(t, "moving", "indoor")
                self.assertLessEqual(float(limit.findtext("lower")), target)
                self.assertGreaterEqual(float(limit.findtext("upper")), target)

    def test_fault_profiles_preserve_legacy(self):
        for t in (-1, 0, 24.9, 25, 29.99, 30, 55, 64.99, 65):
            self.assertEqual(scheduled_fault(t, "combined"), fault_at(t))
            self.assertEqual(obstacle_position_target(t, "moving"), obstacle_target(t))
        self.assertEqual(scheduled_fault(26, "camera"), "camera_blackout")
        self.assertEqual(scheduled_fault(56, "camera"), "none")
        self.assertEqual(scheduled_fault(26, "imu"), "none")
        self.assertEqual(scheduled_fault(56, "imu"), "gyro_bias")
        self.assertEqual(obstacle_position_target(72, "parked", "indoor"), 0.0)
        self.assertEqual(len(goal_route("lab")), 8)
        self.assertEqual(len(goal_route("indoor", smoke=True)), 1)
        with self.assertRaises(ValueError):
            validate_options("lab", "fault", "imu", "moving")
        with self.assertRaises(ValueError):
            validate_options("indoor", "fault", "combined", "moving", smoke=True)

    def test_matrix_no_fake_imu_claim_and_complete_pairs(self):
        with self.assertRaises(ValueError):
            plan("stereo", ["inertial"], [1729])
        arms = plan("openvins", ["normal", "visual", "inertial"], [1729, 1730])
        self.assertEqual(len(arms), 12)
        for a, b in zip(arms[::2], arms[1::2]):
            self.assertEqual(a["mode"], "baseline")
            self.assertEqual(b["mode"], "shield")
            self.assertEqual({k: v for k, v in a.items() if k not in ("mode", "arm")},
                             {k: v for k, v in b.items() if k not in ("mode", "arm")})

    def test_verified_fault_delivery_requires_observed_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = []
            for side in ("left", "right"):
                for sec in (25, 26, 27, 28, 29):
                    data.append([sec * 10**9, side, "camera_blackout", 100, 0])
            data.append([0, "imu", "none", 0, 0])
            config = {"condition": "fault", "fault_profile": "camera"}
            mission = {"start_ns": 0, "end_ns": 70 * 10**9}
            report = {"fault_evidence": {"camera_blackout_verified": True}}
            def write(rows):
                with (root / "faults.csv").open("w") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(["stamp_ns", "stream", "applied_fault",
                                     "source_value", "published_value"])
                    writer.writerows(rows)
            write(data)
            self.assertTrue(verify_faults(root, config, mission, report)["verified"])
            write([data[0], data[5], data[-1]])
            self.assertFalse(verify_faults(root, config, mission, report)["verified"])

    def test_manifest_and_comparison_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "world.sdf").write_text("<sdf/>")
            a = manifest(root, "clean", "baseline", "stereo", "combined", "parked",
                         1729, False, False)
            self.assertEqual(a["world_sha256"], hashlib.sha256(b"<sdf/>").hexdigest())
            self.assertEqual(len(json.loads((root / "run_manifest.json").read_text())
                                 ["estimated_start_relative_goals"]), 6)
        b = dict(a, mode="shield")
        baseline = {"manifest": a, "engineering_pass": True,
                    "metrics": {"completed_goals": 6, "observed_unsafe_motion_seconds": 5.0}}
        shield = {"manifest": b, "engineering_pass": True,
                  "metrics": {"completed_goals": 6, "observed_unsafe_motion_seconds": 2.0}}
        self.assertEqual(compare_pair(baseline, shield)["unsafe_command_exposure_difference_s"], -3.0)
        self.assertIsNone(compare_pair(baseline, dict(shield, engineering_pass=False))
                          ["unsafe_command_exposure_difference_s"])
        self.assertIsNone(compare_pair(baseline, dict(shield, manifest=dict(b, appearance_seed=1730)))
                          ["unsafe_command_exposure_difference_s"])


if __name__ == "__main__":
    unittest.main()
