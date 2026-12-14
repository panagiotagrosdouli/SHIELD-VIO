from scripts.gate_gazebo_v3_clean import assess


def sample(rmse):
    timestamps = list(range(3_000_000_000, 17_000_000_001, 50_000_000))
    metrics = {"schema": "SHIELD_VIO_GAZEBO_OPENVINS_EVAL_V1",
               "training_authorized": False, "hardware": False,
               "ate_rmse_m": rmse, "coverage_s": 14., "evaluated_rows": len(timestamps)}
    return metrics, timestamps


def test_gate_accepts_good_clean_and_rejects_bad_clean():
    assert assess(*sample(.175))["passed"]
    assert not assess(*sample(.251))["passed"]


def test_gate_rejects_missing_pre_episode_support():
    metrics, t = sample(.1)
    t = [x for x in t if x >= 7_050_000_000]
    metrics["coverage_s"] = (t[-1]-t[0])*1e-9
    metrics["evaluated_rows"] = len(t)
    assert not assess(metrics, t)["checks"]["pre_fault_support"]
