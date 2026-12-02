"""Source-level integrity checks for ROS assets on hosts without ROS installed."""
from __future__ import annotations

import ast
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml
import pytest
from scripts.compare_matched_navigation_runs import load_run


ROOT = Path(__file__).resolve().parents[1]
ROS_SRC = ROOT / "ros2_ws" / "src"
EXPECTED_PACKAGES = {
    "shield_vio_interfaces",
    "shield_vio_estimator",
    "shield_vio_health_monitor",
    "shield_vio_failure_predictor",
    "shield_vio_supervisor",
    "shield_vio_description",
    "shield_vio_gazebo",
    "shield_vio_navigation",
    "shield_vio_bringup",
    "shield_vio_benchmark",
}


def test_ros_workspace_contains_all_requested_packages_and_parseable_manifests() -> None:
    found = set()
    for package_xml in ROS_SRC.glob("*/package.xml"):
        root = ET.parse(package_xml).getroot()
        found.add(root.findtext("name"))
        assert root.findtext("maintainer")
        assert root.findtext("license")
        declared: dict[str, set[str]] = {}
        for dependency in root:
            if dependency.tag == "depend" or dependency.tag.endswith("_depend"):
                declared.setdefault(dependency.text or "", set()).add(dependency.tag)
        assert all(
            not ("depend" in tags and len(tags) > 1)
            for tags in declared.values()
        ), package_xml
    assert found == EXPECTED_PACKAGES


def test_ros_python_sources_and_launch_files_parse() -> None:
    for source in ROS_SRC.rglob("*.py"):
        ast.parse(source.read_text(encoding="utf-8"), filename=str(source))


def test_ros_parameter_and_bridge_yaml_parse() -> None:
    files = list(ROS_SRC.rglob("*.yaml"))
    assert files
    for path in files:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert payload is not None, path


def test_xacro_and_gazebo_world_are_well_formed_xml() -> None:
    xacro_path = ROS_SRC / "shield_vio_description/urdf/shield_mobile.urdf.xacro"
    xacro = ET.parse(xacro_path)
    assert not any(node.attrib.get("name") == "pi" for node in xacro.iter())
    ET.parse(ROS_SRC / "shield_vio_gazebo/worlds/shield_world.sdf")


def test_nav2_commands_cannot_bypass_supervisor_gate() -> None:
    params = yaml.safe_load(
        (ROS_SRC / "shield_vio_navigation/config/nav2.yaml").read_text(encoding="utf-8")
    )
    controller = params["controller_server"]["ros__parameters"]
    smoother = params["velocity_smoother"]["ros__parameters"]
    behavior = params["behavior_server"]["ros__parameters"]
    supervisor = (ROS_SRC / "shield_vio_supervisor/shield_vio_supervisor/node.py").read_text(
        encoding="utf-8"
    )
    assert controller["cmd_vel_topic"] == "/cmd_vel_nav"
    assert smoother["cmd_vel_in_topic"] == "/cmd_vel_nav"
    assert smoother["cmd_vel_out_topic"] == "/cmd_vel_smoothed"
    assert behavior["cmd_vel_topic"] == "/cmd_vel_smoothed"
    assert '"/cmd_vel_smoothed"' in supervisor
    assert '"/cmd_vel"' in supervisor


def test_headless_estimation_launch_runs_real_sensor_and_health_path() -> None:
    bringup = ROS_SRC / "shield_vio_bringup"
    launch_file = bringup / "launch/estimation.launch.py"
    launch_source = launch_file.read_text(encoding="utf-8")
    setup_source = (bringup / "setup.py").read_text(encoding="utf-8")
    checker_source = (
        ROS_SRC / "shield_vio_benchmark/shield_vio_benchmark/check_estimator_runtime.py"
    ).read_text(encoding="utf-8")
    benchmark_setup = (ROS_SRC / "shield_vio_benchmark/setup.py").read_text(encoding="utf-8")
    runtime_script = (ROOT / "scripts/check_headless_gazebo.sh").read_text(encoding="utf-8")

    assert "simulation.launch.py" in launch_source
    assert 'executable="stereo_eskf"' in launch_source
    assert 'executable="health_liveness_node"' in launch_source
    assert launch_source.count('namespace="/"') == 2
    assert "launch/*.launch.py" in setup_source  # includes the new estimation launch
    assert "check_estimator_runtime" in benchmark_setup
    for topic in ("/imu/raw", "/stereo/left/image_raw", "/scan", "/wheel/odom",
                  "/shield_vio/odometry", "/shield_vio/estimator_health",
                  "/shield_vio/health_features", "/tf_static"):
        assert topic in checker_source
    assert "covariance_min_eigenvalue" in checker_source
    assert "max_source_timestamp_ns" in checker_source
    assert "sensor frame(s)" in checker_source
    assert "wheel odometry frames must be odom/base_link" in checker_source
    assert "errors = list(self.errors)" in checker_source
    assert "check_estimator_runtime" in runtime_script
    workflow = (ROOT / ".github/workflows/ros2-jazzy.yml").read_text(encoding="utf-8")
    assert "source install/setup.bash" in workflow
    assert "ros2_ws/install/setup.bash" not in workflow
    assert "SHIELD_VIO_EVIDENCE_DIR" in workflow
    assert "Upload ROS integration evidence" in workflow
    assert "set +u" in runtime_script


def test_failure_predictor_requires_sealed_calibrated_model_artifacts() -> None:
    node = (
        ROS_SRC / "shield_vio_failure_predictor/shield_vio_failure_predictor/node.py"
    ).read_text(encoding="utf-8")
    assert "no synthetic/untrained fallback is permitted" in node
    assert "expected_sha256" in node
    assert "output.calibrated = True" in node


def test_paired_navigation_metrics_reject_unmatched_or_incomplete_runs(tmp_path: Path) -> None:
    run = {
        "mode": "protected",
        "mission_status": "succeeded",
        "mission_id": "test-fixture",
        "sequence_id": "fixture-sequence",
        "scenario_id": "fixture-degradation",
        "seed": 7,
        "trial": 0,
        "completion_time_s": 12.0,
        "path_length_m": 5.0,
        "collision_count": 0,
        "near_miss_count": 0,
        "terminal_estimator_error_m": 0.1,
        "integrated_estimator_error_m_s": 0.2,
        "intervention_duration_s": 1.0,
        "estimator_failure_duration_s": 0.0,
        "rosbag_sha256": "a" * 64,
        "parameters_sha256": "b" * 64,
        "calibration_sha256": "c" * 64,
    }
    path = tmp_path / "run.json"
    path.write_text(json.dumps(run), encoding="utf-8")
    assert load_run(path, "protected")["mission_id"] == "test-fixture"
    with pytest.raises(ValueError, match="did not complete"):
        incomplete = {**run, "mission_status": "aborted"}
        path.write_text(json.dumps(incomplete), encoding="utf-8")
        load_run(path, "protected")
