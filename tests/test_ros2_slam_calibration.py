import numpy as np
import pytest
import yaml

from shield_vio.ros2.euroc_stereo_replay import calibration, quaternion


@pytest.mark.parametrize("distortion_model", ["radial-tangential", "radtan"])
def test_rectified_baseline_from_metric_extrinsics(tmp_path, distortion_model):
    for camera, baseline in (("cam0", 0.0), ("cam1", 0.11)):
        folder = tmp_path / "mav0" / camera
        folder.mkdir(parents=True)
        transform = np.eye(4)
        transform[0, 3] = baseline
        sensor = {
            "camera_model": "pinhole", "distortion_model": distortion_model,
            "resolution": [64, 48], "intrinsics": [50., 50., 32., 24.],
            "distortion_coefficients": [0., 0., 0., 0.],
            "T_BS": {"data": transform.ravel().tolist()},
        }
        (folder / "sensor.yaml").write_text(yaml.safe_dump(sensor))
    size, maps, projections, transforms = calibration(tmp_path)
    assert size == (64, 48)
    assert maps[0][0].shape == (48, 64)
    p = projections[1]
    assert np.isclose(-p[0, 3] / p[0, 0], 0.11)
    assert np.isclose(transforms[1][0, 3], 0.11)
    assert np.allclose(quaternion(np.eye(3)), [0., 0., 0., 1.])
