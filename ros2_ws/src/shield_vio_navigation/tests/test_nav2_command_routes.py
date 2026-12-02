from pathlib import Path

import yaml


def test_navigation_velocity_output_is_routed_through_supervisor_input() -> None:
    config = Path(__file__).parents[1] / "config" / "nav2.yaml"
    params = yaml.safe_load(config.read_text(encoding="utf-8"))
    controller = params["controller_server"]["ros__parameters"]
    smoother = params["velocity_smoother"]["ros__parameters"]
    behavior = params["behavior_server"]["ros__parameters"]
    assert controller["cmd_vel_topic"] == "/cmd_vel_nav"
    assert smoother["cmd_vel_in_topic"] == "/cmd_vel_nav"
    assert smoother["cmd_vel_out_topic"] == "/cmd_vel_smoothed"
    assert behavior["cmd_vel_topic"] == "/cmd_vel_smoothed"
