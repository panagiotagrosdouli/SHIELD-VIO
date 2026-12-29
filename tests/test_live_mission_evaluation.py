from scripts.evaluate_live_mission import compare


def test_incomplete_arm_cannot_claim_matched_protection():
    a={"mission_complete":True,"observability":"observed","supported_seconds":95,
       "mission_sim_seconds":100,"observed_unsafe_motion_seconds":5}
    b=dict(a,mission_complete=False,observed_unsafe_motion_seconds=0)
    result=compare({"clean_baseline":a,"clean_shield":b})
    assert result["paired_comparison"]["clean"]["unsafe_motion_difference_shield_minus_baseline_s"] is None


def test_fault_baseline_degradation_is_diagnostic_when_shield_recovers():
    common={"appearance_seed":7,"observability":"observed","supported_seconds":95,
            "mission_sim_seconds":100,"faulted_camera_messages":2,
            "faulted_imu_messages":2,
            "fault_evidence":{"delivery_verified":True}}
    baseline=dict(common,mission_complete=False,completed_goals=1,
                  observed_unsafe_motion_seconds=0)
    shield=dict(common,mission_complete=True,completed_goals=8,
                observed_unsafe_motion_seconds=0,
                fault_evidence={"delivery_verified":True,
                                "camera_hold_and_resume_verified":True})
    result=compare({"fault_baseline":baseline,"fault_shield":shield})
    pair=result["paired_comparison"]["fault"]
    assert not pair["matched_completion_and_observability"]
    assert pair["fault_evidence_and_recovery_verified"]
    assert pair["baseline_fault_completion_is_diagnostic"]
    assert pair["baseline_degradation_observed"]
