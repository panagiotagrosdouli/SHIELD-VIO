cmake_minimum_required(VERSION 3.16)
project(shield_vio VERSION 0.2.0)
find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)

# Keep the existing research Python package and script modules as one source of truth.
ament_python_install_package(shield_vio)
ament_python_install_package(scripts)

set(ROS2_EXECUTABLES
  euroc_stereo_replay gazebo_stereo_bridge live_openvins_adapter
  mission_fault_relay mission_nav2 mission_panel mission_supervisor
  mission_truth mission_visualization slam_evidence
)
foreach(node IN LISTS ROS2_EXECUTABLES)
  install(PROGRAMS ros2_package/entrypoint.py
    DESTINATION lib/${PROJECT_NAME} RENAME ${node})
endforeach()
install(DIRECTORY ros2_package/launch/ DESTINATION share/${PROJECT_NAME}/launch)
install(FILES shield_vio/ros2/stereo_slam.launch.py shield_vio/ros2/live_openvins.launch.py
  DESTINATION share/${PROJECT_NAME}/launch)
install(FILES scripts/run_live_vio_mission.sh scripts/ros2_process_control.sh
  DESTINATION share/${PROJECT_NAME}/scripts)
install(DIRECTORY assets/simulation DESTINATION share/${PROJECT_NAME}/assets)
ament_package()
