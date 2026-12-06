# PURC Drone Autonomy — System Interface Contract

**Status:** Frozen Baseline (v1.0)  
**Target Stack:** Ubuntu 24.04 | ROS 2 Jazzy | Gazebo Harmonic | Cyclone DDS (`rmw_cyclonedds_cpp`)  
**Supported Backends:**
1. **Phase 1A (Sim — Primary Sensor Testbed):** Gazebo Harmonic `purc_x3_sensor` (X3 airframe + 3D GPU LiDAR + RGB-D + IMU)
2. **Phase 1B (Sim & Indoor Hardware):** Crazyflie 2.1 (`ros_gz_crazyflie` / `Crazyswarm2` + Crazyradio 2.0)
3. **Phase 2 (Main Airframe):** Jetson Orin Nano + Livox Mid-360 + OAK-D Lite + Pixhawk 6X (PX4 over uXRCE-DDS)

---

## 1. Purpose & Change Control Policy

This document is the binding contract between **Simulation/Infrastructure**, **Perception**, **SLAM/Mapping**, **Controls/Planning**, and **Hardware** sub-teams.

* **Backend-Agnostic Architecture:** All autonomy nodes (Perception, SLAM, OctoMap, Planning, Controls) MUST subscribe to and publish exclusively on the canonical `/purc/*` ROS 2 interface defined below. Swapping between Gazebo X3, Crazyflie 2.1, and the physical Pixhawk/Jetson airframe MUST only swap the bottom-layer bridge or hardware driver adapter—never downstream autonomy code.
* **No Silent Drift:** Any change to a topic name, message type, frame ID, unit, or QoS profile requires a Pull Request editing this file first, with sign-off from at least one lead in each affected sub-team.
* **Single-Drone Default & Multi-Drone Namespacing:** Single-drone launches use no prefix (e.g., `/purc/odom`, `odom`, `base_link`). Multi-drone launches prepend `<ns>/` to both topics (`/<ns>/purc/...`) and non-global TF frames (`<ns>/odom`, `<ns>/base_link`, etc.) while sharing a single global `map` root.

---

## 2. Coordinate Frames & TF2 Tree (REP-103 / REP-105)

### 2.1 Authoritative Frame Conventions

Every ROS 2 topic and TF2 transform in the `/purc/*` namespace MUST follow **REP-103** and **REP-105**:

| Convention | Axes | Applies To |
| :--- | :--- | :--- |
| **World Frame (ENU)** | $+X$ East, $+Y$ North, $+Z$ Up | `map`, `[ns/]odom` |
| **Body Frame (FLU)** | $+X$ Forward, $+Y$ Left, $+Z$ Up | `[ns/]base_link`, `[ns/]fcu_imu_link`, `[ns/]lidar_link`, `[ns/]lidar_imu_link`, `[ns/]camera_link` |
| **Camera Optical Frame** | $+Z$ Forward (along optical axis), $+X$ Right, $+Y$ Down | `[ns/]camera_optical_frame` |

### 2.2 Canonical TF2 Hierarchy

```text
map                                      (Globally drift-free fixed frame; may jump on loop closure)
 └── [ns/]odom                           (Locally smooth, continuous fixed frame; drifts over time)
      └── [ns/]base_link                 (Rigid-body FLU datum: chassis top-plate / FCU mount center)
           ├── [ns/]base_link_frd        (Optional debug frame: +X fwd, +Y right, +Z down; static roll = pi)
           ├── [ns/]fcu_imu_link         (Pixhawk 6X / Crazyflie / Gazebo onboard IMU, FLU)
           ├── [ns/]lidar_link           (Livox Mid-360 / Gazebo gpu_lidar optical origin, FLU)
           │    └── [ns/]lidar_imu_link  (Phase 2: Mid-360 internal ICM-40609-D IMU; hardware-synced for LIO)
           ├── [ns/]multiranger_link     (Phase 1B optional: Crazyflie 2.1 Multi-ranger deck origin, FLU)
           └── [ns/]camera_link          (OAK-D Lite / Gazebo rgbd_camera mechanical mount, FLU)
                └── [ns/]camera_optical_frame  (RGB + aligned depth optical frame: +Z fwd, +X right, +Y down)
```

### 2.3 Critical REP-105 Rules (`map` vs. `odom`)

Do not confuse the roles of `map` and `odom`:

| Frame | Short-Term Smoothness | Long-Term Drift | Single Transform Publisher | Primary Consumer |
| :--- | :--- | :--- | :--- | :--- |
| **`[ns/]odom`** | **Continuous** (no discrete jumps) | **Drifts without bound** | Gazebo `OdometryPublisher` / EKF (`robot_localization`) / PX4 bridge (`odom -> base_link`) | Local flight controller & velocity/trajectory tracking |
| **`map`** | **Discontinuous** (jumps during loop closure / relocalization) | **Drift-free** globally | SLAM / localization (`map -> odom`) | Global path planner, 2D/3D occupancy maps, mission waypoints |

* **Tree Integrity Rule:** TF2 requires every frame to have **at most one parent** and **exactly one publisher** per edge. SLAM MUST publish `map -> [ns/]odom` (computing the drift correction), NEVER `map -> [ns/]base_link`.
* **Controller Stability Rule:** Local velocity and position controllers MUST track state in `[ns/]odom`, never directly in `map`, so SLAM loop closures cannot inject instantaneous step errors into motor commands.
* **Single-Authority Switch for `map -> [ns/]odom`:**
  * **SLAM OFF (sim bringup / basic flight testing):** Launch `purc_sim` with `publish_static_map:=true` (publishes an identity static transform `map -> [ns/]odom`) OR set RViz2 Fixed Frame to `odom`.
  * **SLAM ON (`slam_toolbox`, LIO, or localization running):** `publish_static_map` MUST be `false` so SLAM is the sole publisher of `map -> [ns/]odom`.

### 2.4 Rigid-Body Datum & Ban on Static `base_footprint`

* **`base_link` Physical Datum:** Anchor `[ns/]base_link` to a fixed geometric feature on the airframe (center of the main chassis top plate / Pixhawk mounting center), NOT the center of mass (which shifts with battery swaps and payloads). Mechanical CAD exports all sensor extrinsics relative to this datum.
* **No Rover-Style Static `base_footprint`:** Do NOT insert a static `odom -> base_footprint -> base_link` chain. Unlike ground rovers, a quadcopter rolls, pitches, and changes altitude continuously; `odom -> base_link` MUST remain a full 6-DoF transform. Only add a dynamically projected child frame if a specific ground-clearance tool explicitly requires one.

### 2.5 Exact Static Frame Rotations & Sensor-Specific Contracts

#### Camera Optical Transform (`camera_link -> camera_optical_frame`)
* **Euler (extrinsic XYZ / URDF `rpy`):** `roll = -pi/2`, `pitch = 0`, `yaw = -pi/2` (`-1.5707963 0.0 -1.5707963` rad)
* **Unit Quaternion `(x, y, z, w)`:** `(-0.5, 0.5, -0.5, 0.5)`
* **Rotation Matrix ($R_{\text{cam} \leftarrow \text{opt}}$):**
  $$R_{\text{cam} \leftarrow \text{opt}} = \begin{bmatrix} 0 & 0 & 1 \\ -1 & 0 & 0 \\ 0 & -1 & 0 \end{bmatrix}$$
* **Non-Deprecated ROS 2 Jazzy CLI Example:**
  ```bash
  ros2 run tf2_ros static_transform_publisher \
    --x 0 --y 0 --z 0 \
    --qx -0.5 --qy 0.5 --qz -0.5 --qw 0.5 \
    --frame-id camera_link --child-frame-id camera_optical_frame
  ```
* **OAK-D Lite Alignment Rule:** The OAK-D Lite does **not** have an onboard IMU. On physical hardware (`depthai_ros_driver_v3`), stereo depth MUST be hardware-aligned to the RGB camera (`CAM_A`) so both `/purc/camera/image_raw` and `/purc/camera/depth/image_raw` share `[ns/]camera_optical_frame` and `/purc/camera/camera_info`.

#### Livox Mid-360 Internal IMU (`lidar_link -> lidar_imu_link`)
* Per the Livox Mid-360 User Manual, the optical center sits $47.0\text{ mm}$ above the housing base plate, and the internal ICM-40609-D IMU chip is located at fixed translation $(x, y, z) = (0.0110,\ 0.02329,\ -0.04412)\text{ m}$ with identity orientation relative to the point-cloud frame (`lidar_link`).
* Publish this static transform whenever hardware or LIO simulation uses `/purc/lidar/imu`.

#### PX4 (`NED` / `FRD`) to ROS 2 (`ENU` / `FLU`) Boundary
PX4 uORB topics over uXRCE-DDS use **NED** (world) and **FRD** (body). All conversions MUST happen strictly inside the Phase 2 PX4 bridge/adapter node before publishing onto `/purc/*` or `/tf`:

* **Body (`FLU <-> FRD`, self-inverse):** Rotate $\pi\text{ rad}$ about $X$: `rpy = (pi, 0, 0)`, quaternion `(x, y, z, w) = (1, 0, 0, 0)`:
  $$R_{\text{FLU} \leftarrow \text{FRD}} = \begin{bmatrix} 1 & 0 & 0 \\ 0 & -1 & 0 \\ 0 & 0 & -1 \end{bmatrix}$$
* **World (`ENU <-> NED`, self-inverse):** Rotate $\pi\text{ rad}$ about $X$ followed by $\pi/2\text{ rad}$ about $Z$: `rpy = (pi, 0, pi/2)`, quaternion `(x, y, z, w) = (0.7071068, 0.7071068, 0, 0)`:
  $$R_{\text{ENU} \leftarrow \text{NED}} = \begin{bmatrix} 0 & 1 & 0 \\ 1 & 0 & 0 \\ 0 & 0 & -1 \end{bmatrix}$$

#### Gazebo Harmonic `<gz_frame_id>` & URDF Migration Rule
* **Gazebo Harmonic SDF Tag:** Gazebo Harmonic defaults sensor headers to nested scoped paths (e.g., `purc_x3/lidar_link/gpu_lidar`) that break RViz2 and TF2 lookups. Every `<sensor>` block in SDF MUST explicitly set `<gz_frame_id>` to its canonical ROS frame (`fcu_imu_link`, `lidar_link`, `camera_optical_frame`).
* **URDF/Xacro Threshold:** In `purc_sim` Phase 1, static transforms may be launched via `tf2_ros static_transform_publisher`. Once the vehicle has finalized mechanical CAD extrinsics (or more than 4 static child links), consolidate all static sensor transforms into a single URDF/Xacro served by `robot_state_publisher` so Gazebo, RViz2, and hardware share one geometric source of truth.

---

## 3. Units, Encodings & Mathematical Conventions

1. **Strict SI Units (REP-103):**
   * Distance: meters ($\text{m}$), Linear velocity: $\text{m/s}$, Linear acceleration: $\text{m/s}^2$.
   * Angles: radians ($\text{rad}$), Angular velocity: $\text{rad/s}$ (yaw positive counter-clockwise looking down from $+Z$).
   * **Livox Mid-360 IMU Unit Guard:** `livox_ros_driver2` outputs raw linear acceleration on `/livox/imu` in units of **$g$** rather than $\text{m/s}^2$. The Phase 2 Livox adapter MUST scale acceleration by $9.80665\text{ m/s}^2$ before republishing to `/purc/lidar/imu`.
2. **Quaternion Ordering Trap:**
   * All ROS 2 messages (`geometry_msgs/msg/Quaternion`) and `tf2` store quaternions as `(x, y, z, w)`.
   * Eigen (`Eigen::Quaterniond(w, x, y, z)` constructor) and PX4 (`float32[4] q`) use `(w, x, y, z)`. Always use explicit named fields or `tf2_geometry_msgs` conversions—never raw array copies.
3. **`nav_msgs/msg/Odometry` Dual-Frame Semantics:**
   * `pose.pose` (and `pose.covariance`) is expressed in `header.frame_id` (`[ns/]odom`).
   * `twist.twist` (and `twist.covariance`) is expressed in `child_frame_id` (`[ns/]base_link`, i.e., body FLU frame).
4. **Image & Depth Encodings (REP-118):**
   * **RGB (`/purc/camera/image_raw`):** `rgb8` preferred (note: OpenCV uses `bgr8`; convert via `cv_bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")`).
   * **Depth (`/purc/camera/depth/image_raw`):**
     * Gazebo Harmonic `rgbd_camera` publishes **`32FC1`** in **meters** (`NaN` = invalid/missing, $+\infty$ = beyond max range, $-\infty$ = closer than min range).
     * Physical OAK-D Lite (`depthai_ros_driver_v3`) typically publishes **`16UC1`** in **millimeters** (`0` = invalid/missing).
     * Perception nodes MUST inspect `msg.encoding` and support both REP-118 formats (`32FC1` meters and `16UC1` millimeters $\times 10^{-3}$).

---

## 4. Canonical ROS 2 Topic, Message & Bridge Contract

### 4.1 Core Simulation & Flight Control Topics

| ROS 2 Topic | ROS 2 Message Type | Gazebo Type (`ros_gz_bridge`) | Bridge Direction | Target Rate | QoS Profile | Frame ID |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/clock` | `rosgraph_msgs/msg/Clock` | `gz.msgs.Clock` | `GZ_TO_ROS` (`[`) | Sim step ($\ge 100\text{ Hz}$) | `CLOCK` (`BEST_EFFORT`, depth 1) | — |
| `/purc/cmd_vel` | `geometry_msgs/msg/Twist` | `gz.msgs.Twist` | `ROS_TO_GZ` (`]`) | $20$–$50\text{ Hz}$ | `COMMAND` (`RELIABLE`, `VOLATILE`, depth 10) | `[ns/]base_link` |
| `/purc/arm` | `std_msgs/msg/Bool` | `gz.msgs.Boolean` | `ROS_TO_GZ` (`]`) | Event-driven | `COMMAND` (`RELIABLE`, `VOLATILE`, depth 1) | — |

### 4.2 State Estimation, TF & Sensor Topics

| ROS 2 Topic | ROS 2 Message Type | Gazebo Type (`ros_gz_bridge`) | Bridge Direction | Target Rate | QoS Profile | Frame ID |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `/purc/odom` | `nav_msgs/msg/Odometry` | `gz.msgs.Odometry` | `GZ_TO_ROS` (`[`) | $50\text{ Hz}$ | `SENSOR_DATA` (`BEST_EFFORT`, depth 10) | `header`: `[ns/]odom`, `child`: `[ns/]base_link` |
| `/purc/imu` | `sensor_msgs/msg/Imu` | `gz.msgs.IMU` | `GZ_TO_ROS` (`[`) | $200\text{ Hz}$ | `SENSOR_DATA` (`BEST_EFFORT`, depth 10) | `[ns/]fcu_imu_link` |
| `/purc/lidar/points` | `sensor_msgs/msg/PointCloud2` | `gz.msgs.PointCloudPacked` | `GZ_TO_ROS` (`[`) | $10\text{ Hz}$ | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]lidar_link` |
| `/purc/lidar/imu` *(Phase 2)* | `sensor_msgs/msg/Imu` | — *(hardware / LIO sim)* | — | $200\text{ Hz}$ | `SENSOR_DATA` (`BEST_EFFORT`, depth 10) | `[ns/]lidar_imu_link` |
| `/purc/scan` *(Phase 1B / 2D)* | `sensor_msgs/msg/LaserScan` | `gz.msgs.LaserScan` | `GZ_TO_ROS` (`[`) | $10$–$20\text{ Hz}$ | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]multiranger_link` or `[ns/]lidar_link` |
| `/purc/camera/image_raw` | `sensor_msgs/msg/Image` | `gz.msgs.Image` | `GZ_TO_ROS` (`[`) | $15\text{ Hz}$ (sim) / $30\text{ Hz}$ (HW) | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]camera_optical_frame` |
| `/purc/camera/depth/image_raw` | `sensor_msgs/msg/Image` | `gz.msgs.Image` | `GZ_TO_ROS` (`[`) | $15\text{ Hz}$ (sim) / $30\text{ Hz}$ (HW) | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]camera_optical_frame` |
| `/purc/camera/camera_info` | `sensor_msgs/msg/CameraInfo` | `gz.msgs.CameraInfo` | `GZ_TO_ROS` (`[`) | Matched to RGB | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]camera_optical_frame` |
| `/tf` | `tf2_msgs/msg/TFMessage` | `gz.msgs.Pose_V` | `GZ_TO_ROS` (`[`) | $50\text{ Hz}$ | `TF` (`RELIABLE`, `VOLATILE`, depth 100) | `[ns/]odom` $\rightarrow$ `[ns/]base_link` |
| `/tf_static` | `tf2_msgs/msg/TFMessage` | — *(ROS `tf2_ros`)* | Internal | Latched once | `TF_STATIC` (`RELIABLE`, `TRANSIENT_LOCAL`, depth 100) | `[ns/]base_link` $\rightarrow$ sensors |

### 4.3 Downstream Autonomy Topics (Mapping, Perception & Planning)

| ROS 2 Topic | ROS 2 Message Type | Publisher | Primary Consumers | QoS Profile | Frame ID |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `/purc/map` | `nav_msgs/msg/OccupancyGrid` | `slam_toolbox` / 2D mapper | Planner, RViz2 | `LATCHED_MAP` (`RELIABLE`, `TRANSIENT_LOCAL`, depth 1) | `map` |
| `/purc/octomap_binary` | `octomap_msgs/msg/Octomap` | `octomap_server` | 3D Planner, RViz2 | `LATCHED_MAP` (`RELIABLE`, `TRANSIENT_LOCAL`, depth 1) | `map` |
| `/purc/perception/detections_2d` | `vision_msgs/msg/Detection2DArray` | Perception (PyTorch/YOLO) | Tracker, Foxglove | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]camera_optical_frame` |
| `/purc/perception/detections_3d` | `vision_msgs/msg/Detection3DArray` | Perception (RGB-D / LiDAR fusion) | Planner, Mission Manager | `SENSOR_DATA` (`BEST_EFFORT`, depth 5) | `[ns/]base_link` or `map` |
| `/purc/path` | `nav_msgs/msg/Path` | Global Planner | Trajectory Controller, RViz2 | `LATCHED_MAP` (`RELIABLE`, `TRANSIENT_LOCAL`, depth 1) | `map` |

### 4.4 Backend Adapter Mapping Matrix

| Canonical `/purc/*` Topic | Phase 1A: Gazebo `purc_x3_sensor` (`ros_gz_bridge`) | Phase 1B: Crazyflie 2.1 (`ros_gz_crazyflie` / `Crazyswarm2`) | Phase 2: Main Airframe (Pixhawk 6X + Livox + OAK-D Lite) |
| :--- | :--- | :--- | :--- |
| `/purc/cmd_vel` | `/X3/gazebo/command/twist` (`gz.msgs.Twist`) | Remap `/cmd_vel` (or Crazyswarm2 `cmd_velocity_world` adapter) | PX4 adapter $\rightarrow$ `/fmu/in/trajectory_setpoint` (FLU/ENU $\rightarrow$ NED) |
| `/purc/arm` | `/X3/enable` (`gz.msgs.Boolean`) | Adapter $\rightarrow$ `takeoff` / `land` service or takeoff gate | PX4 adapter $\rightarrow$ `/fmu/in/vehicle_command` (`ARM`/`DISARM`) |
| `/purc/odom` | `/model/purc_x3/odometry` (`gz.msgs.Odometry`) | Remap `/odom` | PX4 adapter $\leftarrow$ `/fmu/out/vehicle_odometry` (NED/FRD $\rightarrow$ ENU/FLU) |
| `/purc/imu` | `/model/purc_x3/imu` (`gz.msgs.IMU`) | Crazyswarm2 IMU log block (optional) | PX4 adapter $\leftarrow$ `/fmu/out/sensor_combined` (FRD $\rightarrow$ FLU) |
| `/purc/lidar/points` | `/model/purc_x3/lidar/points` (`gz.msgs.PointCloudPacked`) | N/A | `livox_ros_driver2` `/livox/lidar` (`PointCloud2` mode) |
| `/purc/lidar/imu` | N/A (Phase 1A) | N/A | `livox_ros_driver2` `/livox/imu` $\times 9.80665\text{ m/s}^2$ adapter |
| `/purc/scan` | Optional 2D slice (`pointcloud_to_laserscan`) | Remap `/scan` (Multi-ranger) | Optional 2D slice of `/purc/lidar/points` |
| `/purc/camera/*` | `/model/purc_x3/camera/{image,depth_image,camera_info}` | N/A | `depthai_ros_driver_v3` RGB + RGB-aligned depth + `camera_info` |

---

## 5. QoS Profiles & Cyclone DDS Networking Policy

### 5.1 Canonical QoS Profiles

| Profile Name | Reliability | Durability | History / Depth | Usage |
| :--- | :--- | :--- | :--- | :--- |
| **`SENSOR_DATA`** | `BEST_EFFORT` | `VOLATILE` | `KEEP_LAST(5–10)` | High-rate sensors (`/purc/imu`, `/purc/lidar/*`, `/purc/camera/*`, `/purc/odom`, `/purc/scan`, detections) |
| **`COMMAND`** | `RELIABLE` | `VOLATILE` | `KEEP_LAST(1–10)` | Flight control (`/purc/cmd_vel`, `/purc/arm`) |
| **`CLOCK`** | `BEST_EFFORT` | `VOLATILE` | `KEEP_LAST(1)` | `/clock` |
| **`TF`** | `RELIABLE` | `VOLATILE` | `KEEP_LAST(100)` | `/tf` |
| **`TF_STATIC`** | `RELIABLE` | `TRANSIENT_LOCAL` | `KEEP_LAST(100)` | `/tf_static` |
| **`LATCHED_MAP`** | `RELIABLE` | `TRANSIENT_LOCAL` | `KEEP_LAST(1)` | Low-rate latched state (`/purc/map`, `/purc/octomap_binary`, `/purc/path`) |

> **Safety Rule — Never Latch `/purc/arm`:** `/purc/arm` MUST remain `VOLATILE`, never `TRANSIENT_LOCAL`. If arming were latched, restarting a bridge or flight controller node could immediately receive a stale `true` and spin up rotors unexpectedly.

### 5.2 DDS QoS Compatibility Rules (Prevent Silent Message Drops)

In ROS 2 DDS, mismatched QoS causes **silent zero-message failures** without crashing the node:

| Publisher QoS | Subscriber QoS | Result |
| :--- | :--- | :--- |
| `RELIABLE` | `RELIABLE` | Compatible (`RELIABLE`) |
| `RELIABLE` | `BEST_EFFORT` | Compatible (`BEST_EFFORT`) |
| `BEST_EFFORT` | `BEST_EFFORT` | Compatible (`BEST_EFFORT`) |
| **`BEST_EFFORT`** | **`RELIABLE`** | **INCOMPATIBLE — 0 messages delivered** |
| `TRANSIENT_LOCAL` | `VOLATILE` | Compatible (misses historical messages) |
| **`VOLATILE`** | **`TRANSIENT_LOCAL`** | **INCOMPATIBLE — 0 messages delivered** |

**Mandatory Subscriber Code Pattern:**
* **Python (`rclpy`):**
  ```python
  from rclpy.qos import qos_profile_sensor_data
  self.create_subscription(PointCloud2, "/purc/lidar/points", self.cb, qos_profile_sensor_data)
  ```
* **C++ (`rclcpp`):**
  ```cpp
  sub_ = this->create_subscription<sensor_msgs::msg::PointCloud2>(
      "/purc/lidar/points", rclcpp::SensorDataQoS(), callback);
  ```
* **`ros_gz_bridge` YAML (ROS 2 Jazzy):** Explicitly set `qos_profile: SENSOR_DATA` on high-rate sensor bridges (`imu`, `lidar`, `camera`, `odom`, `scan`) so Gazebo bridge QoS matches physical hardware drivers.

### 5.3 Cyclone DDS & `ROS_DOMAIN_ID` Allocation

* **Middleware:** `RMW_IMPLEMENTATION=rmw_cyclonedds_cpp` is baked into `purc-drone-sim` and required across all containers and onboard computers.
* **Domain Isolation on Shared Lab Wi-Fi:** Always pass `ROS_DOMAIN_ID` (`0`–`101`) when launching `run_docker.sh` in shared spaces so teammates' simulators and physical drones never cross-talk:

| `ROS_DOMAIN_ID` Range | Assigned Purpose |
| :--- | :--- |
| `0` | Default solo local simulation |
| `1`–`9` | Reserved for physical flight testbeds (Crazyflie arena & main airframe) |
| `10`–`99` | Individual developer workstations on shared lab Wi-Fi (`ROS_DOMAIN_ID=<id> ./run_docker.sh`) |
| `100`–`101` | Automated CI / hardware-in-the-loop test runners |

---

## 6. Time Synchronization Contract

* **Simulation (`use_sim_time:=true`):**
  * `/clock` MUST be bridged unidirectionally (`GZ_TO_ROS`) by `purc_sim`.
  * Every ROS 2 node in the repository MUST declare/accept the `use_sim_time` parameter and launch with `use_sim_time:=true` in Gazebo and `use_sim_time:=false` on hardware.
  * Never stamp ROS messages with Python `time.time()` or `std::chrono::system_clock::now()`; always use `node.get_clock().now().to_msg()`.
* **Physical Hardware (`use_sim_time:=false`):**
  * The Jetson Orin Nano is the time master on the airframe.
  * Synchronize the Livox Mid-360 via IEEE 1588 PTP (`ptp4l` / `phc2sys` over Ethernet) so `/purc/lidar/points` and `/purc/lidar/imu` timestamps align with `/tf` without extrapolation errors.
  * Enable PX4 uXRCE-DDS built-in timesync between Pixhawk 6X and Jetson.

---

## 7. Control & Safety Contract

1. **Velocity Command Semantics (`/purc/cmd_vel`):**
   * `linear.x` (+ forward / - backward), `linear.y` (+ left / - right), `linear.z` (+ up / - down) in **body FLU (`[ns/]base_link`)**, units $\text{m/s}$.
   * `angular.z` (+ CCW / - CW yaw rate) in $\text{rad/s}$. `angular.x` and `angular.y` MUST be `0.0` (ignored by velocity controllers).
2. **Default Kinematic Clamps (Enforced by Controller / Safety Filter):**

   | Parameter | Phase 1A (`purc_x3_sensor`) | Phase 1B (Crazyflie 2.1 Indoor) |
   | :--- | :--- | :--- |
   | Max Horizontal Speed ($\|v_{xy}\|$) | $2.0\text{ m/s}$ | $0.5\text{ m/s}$ |
   | Max Vertical Speed ($\|v_z\|$) | $1.0\text{ m/s}$ | $0.4\text{ m/s}$ |
   | Max Yaw Rate ($\|\omega_z\|$) | $1.0\text{ rad/s}$ | $1.0\text{ rad/s}$ |

3. **Command Watchdog Timeout ($0.5\text{ s}$):**
   * Any autonomy/teleop safety node or hardware bridge MUST monitor `/purc/cmd_vel` freshness. If no valid message arrives for $0.5\text{ s}$ while armed and airborne, the controller MUST automatically command hover (`linear = (0, 0, 0), angular.z = 0`).
4. **Arming, Disarming & Graceful Shutdown:**
   * Nodes publishing `/purc/cmd_vel` MUST publish a final zero-twist command in their shutdown handler (`try/finally` or ROS 2 `on_shutdown`).
   * **Hard Ban on Mid-Air Disarm:** Never publish `/purc/arm = false` while altitude $z > 0.15\text{ m}$ above ground unless an emergency kill switch is explicitly triggered on physical hardware.

---

## 8. Standard Rosbag (MCAP) Recording & Replay Schema

All recorded flight datasets MUST use **MCAP** storage (`-s mcap`, default in ROS 2 Jazzy) so Perception and SLAM sub-teams can develop and benchmark offline without launching Gazebo.

### Standard Recording Command
```bash
ros2 bag record -s mcap --use-sim-time \
  -o /workspace/bags/purc_flight_$(date +%Y%m%d_%H%M%S) \
  /clock \
  /tf /tf_static \
  /purc/odom \
  /purc/imu \
  /purc/lidar/points \
  /purc/camera/image_raw \
  /purc/camera/depth/image_raw \
  /purc/camera/camera_info \
  /purc/cmd_vel \
  /purc/arm
```
*(Add `/purc/lidar/imu` on Phase 2 hardware or `/purc/scan` on Crazyflie 2.1. Do NOT commit `.mcap` files to Git—store them in shared team cloud storage and keep `/workspace/bags/` in `.gitignore`.)*

### Deterministic Offline Replay Command
```bash
ros2 bag play /workspace/bags/<bag_folder> --clock --read-ahead-queue-size 1000
```
*(Launch downstream SLAM/Perception nodes with `use_sim_time:=true` when replaying.)*

---

## 9. Interface Compliance & PR Verification Checklist

Every PR modifying `purc_sim`, sensor models, bridge configs, or hardware adapters MUST pass these five checks inside `purc-drone-sim`:

1. **Canonical Topic Inventory:**
   ```bash
   ros2 topic list | grep -E "^(/clock|/tf|/tf_static|/purc/)"
   ```
   Verify all active phase topics appear under `/purc/*` with zero leaked raw Gazebo paths (e.g., no `/model/...` or `/world/...` topics exposed to autonomy nodes).
2. **QoS Audit:**
   ```bash
   ros2 topic info -v /purc/lidar/points /purc/imu /purc/camera/image_raw /purc/arm
   ```
   Verify sensor topics advertise `BEST_EFFORT` + `VOLATILE` and `/purc/arm` advertises `RELIABLE` + `VOLATILE` (never `TRANSIENT_LOCAL`).
3. **Live Stream Rates:**
   ```bash
   ros2 topic hz /purc/odom /purc/imu /purc/lidar/points /purc/camera/image_raw /purc/camera/depth/image_raw
   ```
   Verify steady publication rates matching Section 4 without stalled streams.
4. **TF2 Tree Integrity & Non-Scoped Frame IDs:**
   ```bash
   ros2 run tf2_tools view_frames
   ros2 run tf2_ros tf2_echo base_link camera_optical_frame
   ```
   Confirm one single connected tree (`[map ->] odom -> base_link -> {fcu_imu_link, lidar_link, camera_link -> camera_optical_frame}`), zero orphan frames, zero Gazebo scoped frame IDs, and `base_link -> camera_optical_frame` quaternion matches `(-0.5, 0.5, -0.5, 0.5)` relative to `camera_link`.
5. **Sim-Time Stamping Check:**
   ```bash
   ros2 topic echo --once --field header /purc/lidar/points
   ```
   Verify `header.stamp` tracks Gazebo `/clock` (not Unix wall time $\approx 1.7\times 10^9\text{ s}$) and `header.frame_id` equals `lidar_link`.