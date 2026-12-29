import json

from scripts.prepare_gazebo_openvins_replay import configure


def test_gazebo_openvins_config_uses_simulator_imu_noise(tmp_path):
    template = tmp_path / "template"
    output = tmp_path / "output"
    template.mkdir()
    (template / "estimator_config.yaml").write_text("\n".join([
        "calib_cam_extrinsics: true", "calib_cam_intrinsics: true",
        "calib_cam_timeoffset: true", "try_zupt: false",
        "zupt_only_at_beginning: false", "init_imu_thresh: 1.5",
        "num_opencv_threads: 6", ""]))
    (template / "kalibr_imu_chain.yaml").write_text("\n".join([
        "accelerometer_noise_density: 2.0e-3",
        "accelerometer_random_walk: 3.0e-3",
        "gyroscope_noise_density: 1.6968e-4",
        "gyroscope_random_walk: 1.9393e-5", ""]))
    (template / "kalibr_imu_chain.yaml").write_text("imu template\n")
    matrix = [[1., 0., 0., 0.], [0., 1., 0., 0.],
              [0., 0., 1., 0.], [0., 0., 0., 1.]]
    (output / "replay_input.json").parent.mkdir()
    (output / "replay_input.json").write_text(json.dumps({
        "nominal_rig": {
            "left": {"T_imu_cam": matrix, "intrinsics": [1., 1., 0., 0.]},
            "right": {"T_imu_cam": matrix, "intrinsics": [1., 1., 0., 0.]},
        }
    }))

    configure(template, output)
    config = (output / "config/estimator_config.yaml").read_text()
    imu = (output / "config/kalibr_imu_chain.yaml").read_text()
    assert "accelerometer_noise_density: 1.0e-5" in imu
    assert "accelerometer_random_walk: 1.0e-6" in imu
    assert "gyroscope_noise_density: 1.0e-6" in imu
    assert "gyroscope_random_walk: 1.0e-7" in imu
    assert "calib_cam_extrinsics: false" in config
