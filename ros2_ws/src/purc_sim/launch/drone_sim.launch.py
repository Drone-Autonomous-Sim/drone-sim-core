"""Single-command ROS 2 Jazzy launcher for PURC Gazebo Harmonic drone simulation.

Launches:
  1. Gazebo Harmonic (GUI or headless server-only mode)
  2. ros_gz_bridge parameter_bridge mapped to canonical /purc/* topics
  3. Static TF2 sensor extrinsics (+ optional identity map -> odom when SLAM is off)
  4. Optional RViz2 with preconfigured purc_sim.rviz layout
  5. Optional Foxglove Bridge WebSocket server
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    AppendEnvironmentVariable,
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    OpaqueFunction,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _as_bool(value: str, arg_name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in ("true", "1", "yes", "on"):
        return True
    if normalized in ("false", "0", "no", "off"):
        return False
    raise ValueError(
        f"Invalid boolean for launch argument '{arg_name}': '{value}' (expected true/false)"
    )


def _prefix_frame(namespace: str, frame: str) -> str:
    ns = namespace.strip().strip("/")
    return f"{ns}/{frame}" if ns else frame


def _static_tf_node(
    name: str,
    parent: str,
    child: str,
    xyz=(0.0, 0.0, 0.0),
    quat_xyzw=(0.0, 0.0, 0.0, 1.0),
    use_sim_time: bool = True,
) -> Node:
    x, y, z = xyz
    qx, qy, qz, qw = quat_xyzw
    return Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name=name,
        output="screen",
        parameters=[{"use_sim_time": use_sim_time}],
        arguments=[
            "--x", str(x),
            "--y", str(y),
            "--z", str(z),
            "--qx", str(qx),
            "--qy", str(qy),
            "--qz", str(qz),
            "--qw", str(qw),
            "--frame-id", parent,
            "--child-frame-id", child,
        ],
    )


def _resolve_world_path(world_arg: str, pkg_share: str) -> str:
    if os.path.isabs(world_arg):
        candidate = world_arg
    else:
        candidate = os.path.join(pkg_share, "worlds", world_arg)
    if not os.path.isfile(candidate):
        raise FileNotFoundError(
            f"World SDF file not found: '{candidate}'. "
            f"Pass a filename inside purc_sim/worlds/ or an absolute path."
        )
    return candidate


def _launch_setup(context, *args, **kwargs):
    pkg_purc_sim = get_package_share_directory("purc_sim")
    pkg_ros_gz_sim = get_package_share_directory("ros_gz_sim")

    world_arg = LaunchConfiguration("world").perform(context)
    bridge_config = LaunchConfiguration("bridge_config").perform(context)
    rviz_config = LaunchConfiguration("rviz_config").perform(context)
    namespace = LaunchConfiguration("namespace").perform(context)

    headless = _as_bool(LaunchConfiguration("headless").perform(context), "headless")
    paused = _as_bool(LaunchConfiguration("paused").perform(context), "paused")
    rviz = _as_bool(LaunchConfiguration("rviz").perform(context), "rviz")
    foxglove = _as_bool(LaunchConfiguration("foxglove").perform(context), "foxglove")
    publish_static_map = _as_bool(
        LaunchConfiguration("publish_static_map").perform(context),
        "publish_static_map",
    )

    try:
        gz_verbosity = int(LaunchConfiguration("gz_verbosity").perform(context))
    except ValueError as exc:
        raise ValueError("Launch argument 'gz_verbosity' must be an integer (0-4)") from exc
    if not (0 <= gz_verbosity <= 4):
        raise ValueError(f"Launch argument 'gz_verbosity' must be in [0, 4], got {gz_verbosity}")

    try:
        foxglove_port = int(LaunchConfiguration("foxglove_port").perform(context))
    except ValueError as exc:
        raise ValueError("Launch argument 'foxglove_port' must be an integer (1-65535)") from exc
    if not (1 <= foxglove_port <= 65535):
        raise ValueError(
            f"Launch argument 'foxglove_port' must be in [1, 65535], got {foxglove_port}"
        )

    world_path = _resolve_world_path(world_arg, pkg_purc_sim)
    if not os.path.isfile(bridge_config):
        raise FileNotFoundError(f"ros_gz_bridge config file not found: '{bridge_config}'")

    # Build gz sim CLI flags cleanly
    gz_flags = []
    if not paused:
        gz_flags.append("-r")
    if headless:
        gz_flags.append("-s")
    gz_flags.extend([f"-v {gz_verbosity}", world_path])
    gz_args_str = " ".join(gz_flags)

    actions = [
        # Defense-in-depth alongside ament_environment_hooks (hooks/purc_sim.dsv.in)
        AppendEnvironmentVariable(
            name="GZ_SIM_RESOURCE_PATH",
            value=os.path.join(pkg_purc_sim, "models"),
        ),
        AppendEnvironmentVariable(
            name="GZ_SIM_RESOURCE_PATH",
            value=os.path.join(pkg_purc_sim, "worlds"),
        ),
        # 1. Gazebo Harmonic
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(
                os.path.join(pkg_ros_gz_sim, "launch", "gz_sim.launch.py")
            ),
            launch_arguments={
                "gz_args": gz_args_str,
                "on_exit_shutdown": "true",
            }.items(),
        ),
        # 2. ROS 2 <-> Gazebo bridge (canonical /purc/* contract)
        Node(
            package="ros_gz_bridge",
            executable="parameter_bridge",
            name="purc_ros_gz_bridge",
            output="screen",
            parameters=[
                {
                    "config_file": bridge_config,
                    "use_sim_time": True,
                }
            ],
        ),
    ]

    # 3. Static TF2 tree (conforms to docs/INTERFACES.md REP-105 & REP-103)
    odom_frame = _prefix_frame(namespace, "odom")
    base_frame = _prefix_frame(namespace, "base_link")
    fcu_imu_frame = _prefix_frame(namespace, "fcu_imu_link")
    lidar_frame = _prefix_frame(namespace, "lidar_link")
    camera_frame = _prefix_frame(namespace, "camera_link")
    camera_opt_frame = _prefix_frame(namespace, "camera_optical_frame")

    if publish_static_map:
        actions.append(
            _static_tf_node(
                name="static_tf_map_to_odom",
                parent="map",
                child=odom_frame,
                xyz=(0.0, 0.0, 0.0),
                quat_xyzw=(0.0, 0.0, 0.0, 1.0),
            )
        )

    actions.extend(
        [
            _static_tf_node(
                name="static_tf_base_to_fcu_imu",
                parent=base_frame,
                child=fcu_imu_frame,
                xyz=(0.0, 0.0, 0.0),
                quat_xyzw=(0.0, 0.0, 0.0, 1.0),
            ),
            _static_tf_node(
                name="static_tf_base_to_lidar",
                parent=base_frame,
                child=lidar_frame,
                xyz=(0.0, 0.0, 0.08),
                quat_xyzw=(0.0, 0.0, 0.0, 1.0),
            ),
            _static_tf_node(
                name="static_tf_base_to_camera",
                parent=base_frame,
                child=camera_frame,
                xyz=(0.12, 0.0, 0.02),
                quat_xyzw=(0.0, 0.0, 0.0, 1.0),
            ),
            # Exact FLU -> OpenCV optical frame rotation: RPY=(-pi/2, 0, -pi/2)
            _static_tf_node(
                name="static_tf_camera_to_optical",
                parent=camera_frame,
                child=camera_opt_frame,
                xyz=(0.0, 0.0, 0.0),
                quat_xyzw=(-0.5, 0.5, -0.5, 0.5),
            ),
        ]
    )

    # 4. Optional RViz2 (automatically suppressed when headless:=true)
    if rviz and not headless:
        rviz_args = ["-d", rviz_config] if os.path.isfile(rviz_config) else []
        actions.append(
            Node(
                package="rviz2",
                executable="rviz2",
                name="rviz2",
                output="screen",
                arguments=rviz_args,
                parameters=[{"use_sim_time": True}],
            )
        )

    # 5. Optional Foxglove Bridge WebSocket server
    if foxglove:
        actions.append(
            Node(
                package="foxglove_bridge",
                executable="foxglove_bridge",
                name="foxglove_bridge",
                output="screen",
                parameters=[
                    {
                        "port": foxglove_port,
                        "use_sim_time": True,
                    }
                ],
            )
        )

    return actions


def generate_launch_description() -> LaunchDescription:
    pkg_purc_sim = get_package_share_directory("purc_sim")

    return LaunchDescription(
        [
            DeclareLaunchArgument(
                "world",
                default_value="purc_drone_world.sdf",
                description="World SDF filename inside purc_sim/worlds/ or an absolute file path.",
            ),
            DeclareLaunchArgument(
                "bridge_config",
                default_value=os.path.join(pkg_purc_sim, "config", "ros_gz_bridge.yaml"),
                description="Path to ros_gz_bridge YAML configuration file.",
            ),
            DeclareLaunchArgument(
                "rviz_config",
                default_value=os.path.join(pkg_purc_sim, "rviz", "purc_sim.rviz"),
                description="Path to RViz2 configuration file.",
            ),
            DeclareLaunchArgument(
                "headless",
                default_value="false",
                description="Run Gazebo server-only (-s) and disable RViz2 for CI or SSH.",
            ),
            DeclareLaunchArgument(
                "paused",
                default_value="false",
                description="Start Gazebo paused (omits -r) when set to true.",
            ),
            DeclareLaunchArgument(
                "gz_verbosity",
                default_value="3",
                description="Gazebo console verbosity level (0-4).",
            ),
            DeclareLaunchArgument(
                "rviz",
                default_value="true",
                description="Launch RViz2 with purc_sim.rviz (ignored when headless:=true).",
            ),
            DeclareLaunchArgument(
                "foxglove",
                default_value="false",
                description="Launch foxglove_bridge WebSocket server for Foxglove/Lichtblick.",
            ),
            DeclareLaunchArgument(
                "foxglove_port",
                default_value="8765",
                description="TCP port for foxglove_bridge (default: 8765).",
            ),
            DeclareLaunchArgument(
                "publish_static_map",
                default_value="true",
                description="Publish identity map -> odom TF when SLAM is off. MUST be false when SLAM runs.",
            ),
            DeclareLaunchArgument(
                "namespace",
                default_value="",
                description="Optional multi-drone frame prefix (e.g., cf1). Empty for single-drone launches.",
            ),
            OpaqueFunction(function=_launch_setup),
        ]
    )
