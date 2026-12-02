cmake_minimum_required(VERSION 3.8)
project(shield_vio_interfaces)
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)
find_package(action_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/EstimatorHealth.msg"
  "msg/FeatureVector.msg"
  "msg/FailureRisk.msg"
  "msg/SupervisorState.msg"
  "srv/ResetEstimator.srv"
  "srv/RequestRelocalization.srv"
  "action/Recovery.action"
  DEPENDENCIES std_msgs action_msgs
)
ament_export_dependencies(rosidl_default_runtime)
ament_package()
