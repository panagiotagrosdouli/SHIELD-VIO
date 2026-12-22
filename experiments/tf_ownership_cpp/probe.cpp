#include <rclcpp/rclcpp.hpp>
#include <tf2_msgs/msg/tf_message.hpp>
#include <chrono>
#include <set>
#include <array>
#include <algorithm>
#include <iostream>

int main(int argc, char **argv) {
  rclcpp::init(argc, argv);
  auto node = rclcpp::Node::make_shared("shield_native_tf_probe");
  using Gid = std::array<uint8_t, RMW_GID_STORAGE_SIZE>;
  std::set<std::pair<std::string, Gid>> seen;
  size_t samples = 0, missing = 0;
  auto subscribe = [&](const std::string &topic, rclcpp::QoS qos) {
    return node->create_subscription<tf2_msgs::msg::TFMessage>(
      topic, qos, [&, topic](tf2_msgs::msg::TFMessage::ConstSharedPtr msg,
                             const rclcpp::MessageInfo &info) {
        for (const auto &t : msg->transforms) {
          if (t.header.frame_id != "map" || t.child_frame_id != "odom") continue;
          ++samples;
          Gid gid{};
          const auto &raw = info.get_rmw_message_info().publisher_gid;
          std::copy_n(raw.data, gid.size(), gid.begin());
          if (std::all_of(gid.begin(), gid.end(), [](auto x){return x == 0;})) {
            ++missing;
          } else {
            seen.emplace(topic, gid);
          }
        }
      });
  };
  auto dynamic = subscribe("/tf", rclcpp::QoS(100).best_effort());
  auto fixed = subscribe("/tf_static", rclcpp::QoS(100).reliable().transient_local());
  rclcpp::executors::SingleThreadedExecutor executor;
  executor.add_node(node);
  auto end = std::chrono::steady_clock::now() + std::chrono::seconds(5);
  while (rclcpp::ok() && std::chrono::steady_clock::now() < end) {
    executor.spin_once(std::chrono::milliseconds(100));
  }
  bool single = samples > 0 && missing == 0 && seen.size() == 1 &&
    seen.begin()->first == "/tf";
  std::cout << "{\"samples\":" << samples << ",\"missing_gid_samples\":" << missing
            << ",\"observed_gid_count\":" << seen.size()
            << ",\"single_observed_dynamic_gid\":" << (single ? "true" : "false")
            << ",\"diagnostic_only\":true,\"motion_authorized\":false}" << std::endl;
  rclcpp::shutdown();
  return 0;
}
