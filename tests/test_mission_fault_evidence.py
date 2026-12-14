from scripts.mission_fault_evidence import fault_evidence, obstacle_evidence


def test_observed_fault_delivery_and_recovery():
    faults=[{"stamp_ns":25*10**9,"stream":s,"applied_fault":"camera_blackout",
             "source_value":"100","published_value":"0"} for s in ("left","right")]
    faults.append({"stamp_ns":55*10**9,"stream":"imu","applied_fault":"gyro_bias",
                   "source_value":".03","published_value":".15"})
    cmd=[{"sim_ns":27*10**9,"state":"HOLD_RELOCALIZE","applied_v":"0","applied_w":"0",
          "sensor_ok":"0","map_ok":"0"},
         {"sim_ns":33*10**9,"state":"RUN","applied_v":".1","applied_w":"0",
          "sensor_ok":"1","map_ok":"1"}]
    result=fault_evidence(faults,cmd,0,70*10**9)
    assert result["delivery_verified"]
    assert result["camera_hold_and_resume_verified"]
    assert result["camera_recovery_latency_sim_s"]==3
    assert not fault_evidence(faults,cmd[:1],0,70*10**9)["camera_hold_and_resume_verified"]
    assert not fault_evidence(faults[:-1],cmd,0,70*10**9)["delivery_verified"]


def test_obstacle_needs_measured_displacement():
    rows=[{"timestamp_ns":i,"child":"crossing_obstacle::block","x":0,"y":i,"z":0}
          for i in (0,1)]
    assert obstacle_evidence(rows,0,1)["motion_observed"]
    assert not obstacle_evidence(rows[:1],0,1)["motion_observed"]
