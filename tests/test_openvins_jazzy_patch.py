from scripts.patch_openvins_jazzy import expected


def test_header_only_migration():
    src = "#include <tf2_geometry_msgs/tf2_geometry_msgs.h>\n#include <tf/transform_broadcaster.h>\n"
    target = expected(src)
    assert "tf2_geometry_msgs/tf2_geometry_msgs.hpp" in target
    assert "tf/transform_broadcaster.h" in target
    assert expected(target) == target
