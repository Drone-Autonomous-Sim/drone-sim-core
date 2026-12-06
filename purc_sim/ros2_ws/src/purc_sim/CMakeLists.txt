cmake_minimum_required(VERSION 3.16)
project(purc_sim)

find_package(ament_cmake REQUIRED)

# Automatically register installed models/ and worlds/ on GZ_SIM_RESOURCE_PATH
# whenever the workspace setup.bash is sourced.
ament_environment_hooks("${CMAKE_CURRENT_SOURCE_DIR}/hooks/${PROJECT_NAME}.dsv.in")

install(
  DIRECTORY
    config
    launch
    models
    rviz
    worlds
  DESTINATION share/${PROJECT_NAME}
)

ament_package()
