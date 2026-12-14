from scripts.evaluate_live_mission import compare


def test_incomplete_arm_cannot_claim_matched_protection():
    a={"mission_complete":True,"observability":"observed","supported_seconds":95,
       "mission_sim_seconds":100,"observed_unsafe_motion_seconds":5}
    b=dict(a,mission_complete=False,observed_unsafe_motion_seconds=0)
    result=compare({"clean_baseline":a,"clean_shield":b})
    assert result["paired_comparison"]["clean"]["unsafe_motion_difference_shield_minus_baseline_s"] is None
