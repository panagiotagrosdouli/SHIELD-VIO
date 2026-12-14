from shield_vio.ros2.interactive_policy import ManualFault


def test_manual_faults_bounded_in_source_time():
    f = ManualFault()
    assert f.active(0) == "none"
    assert f.request("camera_blackout", 10**9)
    assert f.active(10**9-1) == "none"
    assert f.active(10**9) == "camera_blackout"
    assert f.active(6*10**9) == "none"
    assert not f.request("unknown", 7*10**9)
    assert f.request("gyro_bias", 8*10**9)
    assert f.active(17*10**9) == "gyro_bias"
    assert f.request("none", 17*10**9)
    assert f.active(17*10**9) == "none"
