import pytest

from scripts.patch_openvins_jazzy import CORE, expected, runtime_export


def test_header_only_migration():
    src = "#include <tf2_geometry_msgs/tf2_geometry_msgs.h>\n#include <tf/transform_broadcaster.h>\n"
    target = expected(src)
    assert "tf2_geometry_msgs/tf2_geometry_msgs.hpp" in target
    assert "tf/transform_broadcaster.h" in target
    assert expected(target) == target


def test_jazzy_image_transport_and_message_filters_headers():
    src = "#include <image_transport/image_transport.h>\n#include <message_filters/subscriber.h>\n"
    assert expected(src) == "#include <image_transport/image_transport.hpp>\n#include <message_filters/subscriber.hpp>\n"


def test_first_accepted_live_camera_zupt_unblocks_initialized_state():
    src = """    if (did_zupt_update) {
      assert(state->_timestamp == message.timestamp);
      propagator->clean_old_imu_measurements(message.timestamp + state->_calib_dt_CAMtoIMU->value()(0) - 0.10);
      updaterZUPT->clean_old_imu_measurements(message.timestamp + state->_calib_dt_CAMtoIMU->value()(0) - 0.10);
      propagator->invalidate_cache();
      return;
    }"""
    target = runtime_export(CORE, src)
    assert target.count("timelastupdate = message.timestamp;") == 1
    assert target.index("if (did_zupt_update)") < target.index("if (timelastupdate == -1)")
    assert target.index("propagator->invalidate_cache()") < target.index("timelastupdate = message.timestamp;")
    assert target.index("timelastupdate = message.timestamp;") < target.index("return;")
    assert target.replace("      if (timelastupdate == -1) {\n        timelastupdate = message.timestamp;\n      }\n", "") == src
    with pytest.raises(ValueError, match="pinned upstream patch anchor changed"):
        runtime_export(CORE, "unexpected upstream code")
    with pytest.raises(ValueError, match="pinned upstream patch anchor changed"):
        runtime_export(CORE, src + "\n" + src)
