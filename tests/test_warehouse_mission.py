import numpy as np

from shield_vio.simulation.warehouse_mission import DT, clearance, simulate


def test_matched_deterministic_replay():
    a = simulate("visual_dropout", 7, True)
    b = simulate("visual_dropout", 7, True)
    assert a == b
    assert a["intervention_s"] > 0
    baseline = simulate("visual_dropout", 7, False)
    assert baseline["intervention_s"] == 0
    assert a["rows"][0]["quality"] == baseline["rows"][0]["quality"]
    assert a["rows"][0]["risk_proxy"] == baseline["rows"][0]["risk_proxy"]


def test_terminal_time_and_metrics_are_consistent():
    for protected in (False, True):
        for scenario in ("clean", "visual_dropout", "biased_visual"):
            run = simulate(scenario, 11, protected)
            rows = run["rows"]
            assert not (run["completed"] and run["collision_bound"])
            assert rows[-1]["t"] == run["duration_s"]
            np.testing.assert_allclose(np.diff([r["t"] for r in rows]), DT)
            assert run["min_clearance_bound_m"] <= min(r["clearance"] for r in rows) + 1e-10
            assert np.isfinite(run["localization_rmse_m"])
            assert rows[-1]["risk_proxy"] is None


def test_geometry_and_clean_mission():
    assert clearance([0, 0]) > 0
    assert clearance([8, 0.8]) < 0
    assert clearance([13, -0.8]) < 0
    for protected in (False, True):
        clean = simulate("clean", 7, protected)
        assert clean["completed"]
        assert not clean["collision_bound"]
