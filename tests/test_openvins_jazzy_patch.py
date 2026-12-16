from scripts.patch_openvins_jazzy import expected


def test_header_only_migration():
    src = "#include <tf2_geometry_msgs/tf2_geometry_msgs.h>\n#include <tf/transform_broadcaster.h>\n"
    target = expected(src)
    assert "tf2_geometry_msgs/tf2_geometry_msgs.hpp" in target
    assert "tf/transform_broadcaster.h" in target
    assert expected(target) == target


def test_jazzy_image_transport_and_message_filters_headers():
    src = "#include <image_transport/image_transport.h>\n#include <message_filters/subscriber.h>\n"
    assert expected(src) == "#include <image_transport/image_transport.hpp>\n#include <message_filters/subscriber.hpp>\n"


def test_stationary_zupt_export_gate_preserves_upstream_initialization():
    from scripts.patch_openvins_jazzy import MANAGER, runtime_export

    original = "  bool initialized() { return is_initialized_vio && timelastupdate != -1; }"
    result = runtime_export(MANAGER, original)
    assert original in result
    assert "is_initialized_vio && (timelastupdate != -1 || did_zupt_update)" in result
    assert "has_corrected_state()" in result
