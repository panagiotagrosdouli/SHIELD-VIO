#include <chrono>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "diagnostic_msgs/msg/diagnostic_array.hpp"
#include "diagnostic_msgs/msg/diagnostic_status.hpp"
#include "diagnostic_msgs/msg/key_value.hpp"
#include "rclcpp/rclcpp.hpp"
#include "rclcpp_lifecycle/lifecycle_node.hpp"
#include "shield_vio_interfaces/msg/estimator_health.hpp"

using namespace std::chrono_literals;

class HealthLivenessNode final : public rclcpp_lifecycle::LifecycleNode
{
public:
  explicit HealthLivenessNode(const rclcpp::NodeOptions & options)
  : rclcpp_lifecycle::LifecycleNode("shield_vio_health_monitor", options)
  {
    declare_parameter<double>("health_timeout_s", 0.25);
    declare_parameter<double>("error_timeout_s", 1.0);
    declare_parameter<std::string>("health_topic", "/shield_vio/estimator_health");
    declare_parameter<std::string>("diagnostics_topic", "/diagnostics");
  }

  CallbackReturn on_configure(const rclcpp_lifecycle::State &) override
  {
    health_timeout_s_ = get_parameter("health_timeout_s").as_double();
    error_timeout_s_ = get_parameter("error_timeout_s").as_double();
    if (health_timeout_s_ <= 0.0 || error_timeout_s_ <= health_timeout_s_) {
      RCLCPP_ERROR(get_logger(), "error_timeout_s must exceed positive health_timeout_s");
      return CallbackReturn::FAILURE;
    }
    diagnostics_pub_ = create_publisher<diagnostic_msgs::msg::DiagnosticArray>(
      get_parameter("diagnostics_topic").as_string(), rclcpp::QoS(10));
    health_sub_ = create_subscription<shield_vio_interfaces::msg::EstimatorHealth>(
      get_parameter("health_topic").as_string(), rclcpp::QoS(10),
      [this](shield_vio_interfaces::msg::EstimatorHealth::ConstSharedPtr msg) {
        last_health_ = std::move(msg);
        last_health_received_ = now();
      });
    return CallbackReturn::SUCCESS;
  }

  CallbackReturn on_activate(const rclcpp_lifecycle::State &) override
  {
    diagnostics_pub_->on_activate();
    timer_ = create_wall_timer(100ms, [this]() { publish_diagnostics(); });
    return CallbackReturn::SUCCESS;
  }

  CallbackReturn on_deactivate(const rclcpp_lifecycle::State &) override
  {
    timer_.reset();
    diagnostics_pub_->on_deactivate();
    return CallbackReturn::SUCCESS;
  }

  CallbackReturn on_cleanup(const rclcpp_lifecycle::State &) override
  {
    timer_.reset();
    health_sub_.reset();
    diagnostics_pub_.reset();
    last_health_.reset();
    return CallbackReturn::SUCCESS;
  }

private:
  void publish_diagnostics()
  {
    diagnostic_msgs::msg::DiagnosticArray array;
    array.header.stamp = now();
    diagnostic_msgs::msg::DiagnosticStatus status;
    status.name = "shield_vio/health_liveness";
    status.hardware_id = "estimator_health_topic";

    if (!last_health_) {
      status.level = diagnostic_msgs::msg::DiagnosticStatus::ERROR;
      status.message = "no estimator health sample received";
    } else {
      const double age = (now() - last_health_received_).seconds();
      status.level = age >= error_timeout_s_ ? diagnostic_msgs::msg::DiagnosticStatus::ERROR :
        age >= health_timeout_s_ ? diagnostic_msgs::msg::DiagnosticStatus::WARN :
        diagnostic_msgs::msg::DiagnosticStatus::OK;
      status.message = age >= error_timeout_s_ ? "estimator health stream stale: hard timeout" :
        age >= health_timeout_s_ ? "estimator health stream stale" :
        last_health_->status_message;
      status.values = {
        kv("age_s", std::to_string(age)),
        kv("initialized", last_health_->initialized ? "true" : "false"),
        kv("tracking_status", std::to_string(last_health_->tracking_status)),
        kv("covariance_min_eigenvalue", std::to_string(last_health_->covariance_min_eigenvalue)),
        kv("covariance_symmetry_error", std::to_string(last_health_->covariance_symmetry_error))};
    }
    array.status.push_back(std::move(status));
    diagnostics_pub_->publish(std::move(array));
  }

  static diagnostic_msgs::msg::KeyValue kv(const std::string & key, const std::string & value)
  {
    diagnostic_msgs::msg::KeyValue item;
    item.key = key;
    item.value = value;
    return item;
  }

  double health_timeout_s_{0.25};
  double error_timeout_s_{1.0};
  rclcpp::Time last_health_received_{0, 0, RCL_ROS_TIME};
  rclcpp_lifecycle::LifecyclePublisher<diagnostic_msgs::msg::DiagnosticArray>::SharedPtr diagnostics_pub_;
  rclcpp::Subscription<shield_vio_interfaces::msg::EstimatorHealth>::SharedPtr health_sub_;
  rclcpp::TimerBase::SharedPtr timer_;
  shield_vio_interfaces::msg::EstimatorHealth::ConstSharedPtr last_health_;
};

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::executors::SingleThreadedExecutor executor;
  auto node = std::make_shared<HealthLivenessNode>(rclcpp::NodeOptions());
  executor.add_node(node->get_node_base_interface());
  executor.spin();
  rclcpp::shutdown();
  return 0;
}
