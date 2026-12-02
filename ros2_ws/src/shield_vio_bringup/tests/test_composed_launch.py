from pathlib import Path


def test_estimation_launch_includes_simulator_estimator_and_health_lifecycle() -> None:
    launch = Path(__file__).parents[1] / "launch" / "estimation.launch.py"
    source = launch.read_text(encoding="utf-8")
    assert "simulation.launch.py" in source
    assert 'executable="stereo_eskf"' in source
    assert 'executable="health_liveness_node"' in source
    assert '"health_liveness_node"' in source
