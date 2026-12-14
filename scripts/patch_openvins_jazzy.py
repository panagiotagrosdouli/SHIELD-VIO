"""Apply a small, auditable ROS 2 Jazzy include migration to the pinned checkout."""
import argparse
import subprocess
from pathlib import Path

REVISION = "69488123ed9362dd44b6f28e7f4680abbff1442b"
# Apply only ROS2-only includes or the ROS2 branch of the shared helper.
REPLACEMENTS = {
    "tf2_geometry_msgs/tf2_geometry_msgs.h": "tf2_geometry_msgs/tf2_geometry_msgs.hpp",
    "tf2/transform_datatypes.h": "tf2/transform_datatypes.hpp",
    "tf2_ros/transform_broadcaster.h": "tf2_ros/transform_broadcaster.hpp",
    "cv_bridge/cv_bridge.h": "cv_bridge/cv_bridge.hpp",
}
FILES = ("ov_msckf/src/ros/ROS2Visualizer.h", "ov_msckf/src/ros/ROSVisualizerHelper.h")


def expected(original):
    for old, new in REPLACEMENTS.items():
        original = original.replace(f"#include <{old}>", f"#include <{new}>")
    return original


def patch(repo):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args], text=True)
    if git("rev-parse", "HEAD").strip() != REVISION:
        raise ValueError("unexpected upstream revision")
    changed = set(git("diff", "--name-only", "HEAD").splitlines())
    if changed - set(FILES):
        raise ValueError("unexpected upstream modifications")
    for filename in FILES:
        path = repo / filename
        source = git("show", f"HEAD:{filename}")
        target = expected(source)
        if path.read_text() not in (source, target):
            raise ValueError("unexpected edits: " + filename)
        path.write_text(target)
    print(git("diff", "HEAD", "--", *FILES))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path)
    patch(p.parse_args().repo)
