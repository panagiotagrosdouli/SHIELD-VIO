"""Auditable ROS 2 Jazzy migration and corrected-state export on the pinned checkout."""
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
    "image_transport/image_transport.h": "image_transport/image_transport.hpp",
    "message_filters/subscriber.h": "message_filters/subscriber.hpp",
    "message_filters/sync_policies/approximate_time.h": "message_filters/sync_policies/approximate_time.hpp",
    "message_filters/time_synchronizer.h": "message_filters/time_synchronizer.hpp",
}
HEADER = "ov_msckf/src/ros/ROS2Visualizer.h"
CPP = "ov_msckf/src/ros/ROS2Visualizer.cpp"
MAIN = "ov_msckf/src/run_subscribe_msckf.cpp"
MANAGER = "ov_msckf/src/core/VioManager.h"
FILES = (HEADER, "ov_msckf/src/ros/ROSVisualizerHelper.h", CPP, MAIN, MANAGER)


def expected(original):
    for old, new in REPLACEMENTS.items():
        original = original.replace(f"#include <{old}>", f"#include <{new}>")
    return original


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("pinned upstream patch anchor changed: " + old)
    return text.replace(old, new)


def runtime_export(filename, source):
    """Export the corrected filter state, including genuine stationary ZUPT updates."""
    if filename == MANAGER:
        # The upstream initialized() predicate also requires a completed normal
        # camera update. Stationary ZUPT returns before setting timelastupdate,
        # so a robot waiting for navigation readiness can otherwise deadlock.
        # Keep the original predicate for other upstream consumers. Only allow
        # visualization/export after a successful ZUPT or a normal update.
        old = "  bool initialized() { return is_initialized_vio && timelastupdate != -1; }"
        return replace_once(
            source, old, old + "\n  bool has_corrected_state() { return is_initialized_vio && "
            "(timelastupdate != -1 || did_zupt_update); }"
        )
    if filename == HEADER:
        old = "  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr pub_odomimu;"
        return replace_once(source, old, old + "\n  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr pub_shield_fused_odom;")
    if filename == CPP:
        # Scope the relaxed publication gate to visualize(), leaving propagated
        # odometry and the estimator's own initialization semantics untouched.
        start = source.index("void ROS2Visualizer::visualize() {")
        end = source.index("void ROS2Visualizer::visualize_odometry(", start)
        visualize = source[start:end]
        visualize = replace_once(
            visualize,
            "last_visualization_timestamp == _app->get_state()->_timestamp && _app->initialized()",
            "last_visualization_timestamp == _app->get_state()->_timestamp && _app->has_corrected_state()",
        )
        visualize = replace_once(
            visualize, "if (!_app->initialized())", "if (!_app->has_corrected_state())"
        )
        source = source[:start] + visualize + source[end:]
        old = '  pub_odomimu = node->create_publisher<nav_msgs::msg::Odometry>("odomimu", 2);'
        source = replace_once(source, old, old + '\n  pub_shield_fused_odom = node->create_publisher<nav_msgs::msg::Odometry>("shield_fused_odom", 20);')
        # publish_state() exports the corrected pose and covariance, including ZUPT.
        # Export the actual filter velocity in the body frame as well. Angular
        # velocity is not a filter state; mark it unknown, not zero uncertainty.
        old = "  pub_poseimu->publish(poseIinM);"
        new = old + """
  nav_msgs::msg::Odometry fused;
  fused.header = poseIinM.header;
  fused.child_frame_id = "imu";
  fused.pose = poseIinM.pose;
  const Eigen::Vector3d body_v = state->_imu->Rot() * state->_imu->vel();
  fused.twist.twist.linear.x = body_v(0);
  fused.twist.twist.linear.y = body_v(1);
  fused.twist.twist.linear.z = body_v(2);
  std::vector<std::shared_ptr<Type>> velocity_vars{state->_imu->v()};
  const Eigen::Matrix3d velocity_cov = state->_imu->Rot() *
      StateHelper::get_marginal_covariance(state, velocity_vars) * state->_imu->Rot().transpose();
  for (int r = 0; r < 3; ++r) {
    for (int c = 0; c < 3; ++c) {
      fused.twist.covariance[6*r+c] = velocity_cov(r,c);
    }
    fused.twist.covariance[6*(r+3)+(r+3)] = 1e6;
  }
  pub_shield_fused_odom->publish(fused);
"""
        return replace_once(source, old, new)
    if filename == MAIN:
        # The ROS2 IMU callback and detached camera update otherwise share
        # mutable filter state; use the existing joined-thread execution path.
        old = "  params.use_multi_threading_subs = true;"
        return replace_once(source, old, """#if ROS_AVAILABLE == 2
  params.use_multi_threading_subs = false;
  params.use_multi_threading_pubs = false;
#else
  params.use_multi_threading_subs = true;
#endif""")
    return source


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
        migrated = expected(source)
        target = runtime_export(filename, migrated)
        # Permit a pristine checkout, the previous header migration, or this exact patch.
        if expected(path.read_text()) not in (migrated, target):
            raise ValueError("unexpected edits: " + filename)
        path.write_text(target)
    print(git("diff", "HEAD", "--", *FILES))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path)
    patch(p.parse_args().repo)
