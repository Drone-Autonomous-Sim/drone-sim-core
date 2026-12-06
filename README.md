# PURC Drone Simulation

Welcome to the PURC Drone Simulation guide! Use this repository and walkthrough to set up the team's simulation environment, open the 3D simulator (**Gazebo Harmonic**), and fly your first virtual drones—including both our **Crazyflie 2.1** ROS 2 testbed and the **X3 / X4** multicopter worlds.

## Table of Contents
- [How Our Setup Works](#how-our-setup-works)
- [Before You Start: Know Which Terminal to Use](#before-you-start-know-which-terminal-to-use)
- [Step 1: One-Time Computer Setup](#step-1-one-time-computer-setup)
- [Step 2: Download the Project & Build the Tools](#step-2-download-the-project--build-the-tools)
- [Step 3: Enter the Docker Workspace](#step-3-enter-the-docker-workspace)
- [Step 4: Open a Second Terminal for Flight Controls](#step-4-open-a-second-terminal-for-flight-controls)
- [Step 5A: Fly the Crazyflie 2.1 (ROS 2 + Gazebo)](#step-5a-fly-the-crazyflie-21-ros-2--gazebo)
- [Step 5B: Fly the X3 / X4 Multicopters (Gazebo Velocity Control)](#step-5b-fly-the-x3--x4-multicopters-gazebo-velocity-control)
- [Step 6: Save Your Custom World](#step-6-save-your-custom-world)
- [Step 7: Shut Down & Come Back Later](#step-7-shut-down--come-back-later)
- [First-Flight Checklist](#first-flight-checklist)
- [Troubleshooting](#troubleshooting)
- [Optional: Sensor Lab & Visualization Tools](#optional-sensor-lab--visualization-tools)
- [Project Reference & Team Workflow](#project-reference--team-workflow)

---

## How Our Setup Works

Instead of making everyone manually install dozens of robotics libraries, our team packages everything—**Ubuntu 24.04, ROS 2 Jazzy, Gazebo Harmonic, Crazyflie 2.1 tools, SLAM/3D mapping packages, OpenCV, and PyTorch (CUDA)**—inside **Docker**. Think of Docker as a self-contained virtual workspace that runs identically on everyone's computer.

* **Building** the Docker image installs all tools once.
* **Running** the Docker container puts you *inside* that workspace, where your project folder appears as `/workspace`.
* **Auto-sourcing:** ROS 2 Jazzy, Cyclone DDS (`rmw_cyclonedds_cpp`), the Crazyflie ROS 2 workspace (`/opt/cf_ws`), and Gazebo resource paths are automatically loaded in every container terminal—you no longer need to manually run `source /opt/ros/jazzy/setup.bash` every time.
* All `gz` (Gazebo) and `ros2` commands **only work inside Docker**, not in your regular computer terminal.

---

## Before You Start: Know Which Terminal to Use

You will keep **two terminal windows** open side-by-side:

| Terminal | Purpose | Status |
| :--- | :--- | :--- |
| **Terminal A** | Starts the Docker workspace and launches the 3D Gazebo simulator. | **Leave running** the whole time. |
| **Terminal B** | Connects to that *same* Docker workspace so you can type flight commands and inspect ROS 2 topics. | Used to control and monitor the drone. |

> **Windows Users:** Whenever this guide says "Linux terminal," open **Ubuntu via WSL**. Do not run `./run_docker.sh` in PowerShell.

---

## Step 1: One-Time Computer Setup

Follow the instructions for your operating system:

### Windows
1. Install **WSL2 with Ubuntu** and **Docker Desktop**.
2. Open **Docker Desktop**, go to **Settings**, and turn on:
   * The **WSL2 backend**
   * **WSL integration** for Ubuntu
3. Open **PowerShell** and enter Ubuntu:
   ```powershell
   wsl.exe -d Ubuntu --cd ~
   ```
   *(If Ubuntu doesn't open, check its exact installed name with `wsl.exe -l -v` and replace `Ubuntu` above.)*
4. Inside Ubuntu, install Git and the display utility needed to show the simulator window:
   ```bash
   sudo apt-get update
   sudo apt-get install -y git x11-xserver-utils
   ```

### Linux
1. Install **Docker Engine** and **Git**.
2. Open a terminal on your desktop. If you are on Ubuntu, install the same packages shown above:
   ```bash
   sudo apt-get update
   sudo apt-get install -y git x11-xserver-utils
   ```
3. *(Optional — Physical Crazyflie 2.1 hardware)* If you will connect a **Crazyradio 2.0** USB dongle on Linux, install the Bitcraze udev rules on your host machine so Docker can access the radio cleanly.

### macOS
* `run_docker.sh` includes software-OpenGL XQuartz forwarding, or you can use a Linux virtual machine (VM) running a graphical **Ubuntu 24.04** desktop and follow the **Linux** steps above.
* **Check with a team lead first:** NVIDIA CUDA GPU passthrough (`GPU=1`) is not supported on macOS Docker Desktop. Mac users should build the lightweight `--target sim` image in Step 2.

### Verify Docker is Ready
**Where:** Regular Linux/WSL terminal

Run:
```bash
docker version
```
You should see version details listed under both **Client** and **Server**. If **Server** is missing or shows an error, open Docker Desktop (or start the Docker service) and try again.

---

## Step 2: Download the Project & Build the Tools

**Where:** Terminal A (Regular Linux/WSL terminal)

1. Download the project code and enter the folder *(skip `git clone` if you already have the folder)*:
   ```bash
   git clone https://github.com/Drone-Autonomous-Sim/drone-sim-core.git
   cd drone-sim-core
   ```
   *(Windows tip: Cloning inside your native WSL filesystem such as `~/drone-sim-core` is significantly faster for `colcon build` and Gazebo than `/mnt/c/...`.)*

2. Make the launcher script executable and build the Docker environment:
   * **Full Image (Default — includes PyTorch CUDA for ML/perception, ~18 GB on disk):**
     ```bash
     chmod +x run_docker.sh
     docker build -t purc-drone-sim ./docker
     ```
   * **Lightweight Sim-Only Image (No PyTorch/CUDA — ideal for non-NVIDIA laptops or tight disk space, ~6 GB on disk):**
     ```bash
     chmod +x run_docker.sh
     docker build --target sim -t purc-drone-sim ./docker
     ```

> **Note:** The first build downloads several gigabytes of robotics tools and will take a while. Let it finish completely before moving on. You do **not** need to rebuild when editing simulation worlds or ROS 2 code inside `/workspace`.

---

## Step 3: Enter the Docker Workspace

**Where:** Terminal A (Regular Linux/WSL terminal, inside `drone-sim-core`)

Start the workspace using **one** of these commands:
* **Standard (Most computers):**
  ```bash
  IMAGE=purc-drone-sim ./run_docker.sh
  ```
* **NVIDIA GPU (If NVIDIA drivers + Docker GPU support are configured on your PC):**
  ```bash
  IMAGE=purc-drone-sim GPU=1 ./run_docker.sh
  ```
* **Shared Lab Wi-Fi (Recommended when multiple teammates are running ROS 2 on the same network):**
  Pick a unique number between `1` and `101` so your ROS 2 topics don't collide with a teammate's:
  ```bash
  IMAGE=purc-drone-sim GPU=1 ROS_DOMAIN_ID=42 ./run_docker.sh
  ```

Your terminal prompt will change, meaning you are now **inside Docker**. Confirm everything is working:
```bash
pwd
command -v gz
printenv RMW_IMPLEMENTATION
```
* `pwd` should output `/workspace`.
* `command -v gz` should output `/opt/ros/jazzy/opt/gz_tools_vendor/bin/gz`.
* `printenv RMW_IMPLEMENTATION` should output `rmw_cyclonedds_cpp`.

*(Optional — verify Python, OpenCV, `cv_bridge`, `cflib`, and CUDA on the full GPU image):*
```bash
python3 -c "import numpy, cv2, cv_bridge, torch, cflib.crtp; cflib.crtp.init_drivers(); print('NumPy:', numpy.__version__, '| CUDA:', torch.cuda.is_available(), '| OK')"
```

*(If you get an error here, stop and check [Troubleshooting](#troubleshooting) before continuing.)*

---

## Step 4: Open a Second Terminal for Flight Controls

Whenever Gazebo is running in **Terminal A**, you will send flight commands and inspect ROS 2 topics from **Terminal B**.

**Where:** Terminal B (Start in a new regular Linux/WSL terminal)

1. *(Windows only)* Open a second PowerShell window and enter Ubuntu:
   ```powershell
   wsl.exe -d Ubuntu --cd ~
   ```
2. Find the ID of your currently running Docker workspace:
   ```bash
   docker ps --filter ancestor=purc-drone-sim
   ```
3. Copy the **CONTAINER ID** printed in the first column, replace `CONTAINER_ID` in the command below, and run it:
   ```bash
   docker exec -it CONTAINER_ID bash
   ```

Terminal B is now connected to the **exact same Docker container** as Terminal A, with ROS 2 and Gazebo paths automatically sourced.  
*(Warning: Do **not** run `./run_docker.sh` again in Terminal B—that creates a separate, disconnected container.)*

---

## Step 5A: Fly the Crazyflie 2.1 (ROS 2 + Gazebo)

This workflow runs our simulated **Crazyflie 2.1** bridged into ROS 2 (`ros_gz_crazyflie`), which is our primary testbed before flying physical Crazyflies.

### 1. Launch the Crazyflie Simulation
**Where:** Terminal A (Inside Docker)

```bash
ros2 launch ros_gz_crazyflie_bringup crazyflie_simulation.launch.py
```
A Gazebo window opens with the Crazyflie 2.1 nano-quadcopter spawned and bridged to ROS 2.

### 2. Inspect Live ROS 2 Topics & Fly via Keyboard
**Where:** Terminal B (Inside Docker)

1. Verify the bridged ROS 2 topics are active:
   ```bash
   ros2 topic list
   ```
   You should see `/cmd_vel`, `/odom`, and sensor topics (such as `/scan`) listed.
2. Launch keyboard teleop to fly the Crazyflie:
   ```bash
   ros2 run teleop_twist_keyboard teleop_twist_keyboard
   ```
   Follow the on-screen keybindings in Terminal B (`t` / `b` for up/down, `i`/`j`/`k`/`l` for movement, `k` to stop/hover).

---

## Step 5B: Fly the X3 / X4 Multicopters (Gazebo Velocity Control)

Use this workflow to test larger quadcopter/hexacopter worlds using Gazebo's built-in velocity controller.

### 1. Open the Drone World
**Where:** Terminal A (Inside Docker)

If you already have `/workspace/drone_world.sdf` or `/workspace/sim/worlds/multicopter_velocity_control.sdf`, launch it directly. Otherwise, download the baseline world once:
```bash
mkdir -p /workspace/sim/worlds

curl -fL --retry 3 --connect-timeout 20 \
  https://raw.githubusercontent.com/gazebosim/gz-sim/568410a5e7a085a9bd67c9a0c142a78864323926/examples/worlds/multicopter_velocity_control.sdf \
  -o /workspace/sim/worlds/multicopter_velocity_control.sdf
```

Launch Gazebo:
```bash
gz sim -r -v 4 /workspace/sim/worlds/multicopter_velocity_control.sdf
```

* **What you should see:** A floor and two drones: **X3** (4 rotors) and **X4** (6 rotors). Keep your internet connected on the first launch so Gazebo can download the 3D models.
* **Camera & Playback tips:** Make sure simulation time is ticking in the bottom-right corner (click **Play** if paused). To center your view on a drone, click its name in the right-hand **Entity Tree** and select **Move to** or **Follow**.

### 2. Send Flight Commands to X3
**Where:** Terminal B (Inside Docker)

* **Speed, not coordinates:** Values are in meters per second (e.g., `0.3` = 0.3 m/s).
* **Commands persist:** The drone keeps moving until you send a stop (`0`) command.

1. **Arm the drone:**
   ```bash
   gz topic -t /X3/enable -m gz.msgs.Boolean -p 'data: true'
   ```
2. **Take off and hover:**
   ```bash
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: 0.3}, angular: {z: 0}'
   sleep 5
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: 0}, angular: {z: 0}'
   ```
3. **Move forward and hover:**
   ```bash
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0.3, y: 0, z: 0}, angular: {z: 0}'
   sleep 3
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: 0}, angular: {z: 0}'
   ```
4. **Turn left and hover:**
   ```bash
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: 0}, angular: {z: 0.3}'
   sleep 3
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: 0}, angular: {z: 0}'
   ```
5. **Emergency Stop / Hover Anytime:**
   ```bash
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: 0}, angular: {z: 0}'
   ```
   > **Important:** Pressing `Ctrl+C` in Terminal B does **not** stop the drone—always send the zero-velocity command above (or click Pause in Gazebo).
6. **Land and shut off motors:**
   ```bash
   gz topic -t /X3/gazebo/command/twist -m gz.msgs.Twist \
     -p 'linear: {x: 0, y: 0, z: -0.2}, angular: {z: 0}'
   ```
   Wait until X3 touches down on the floor, then disable motors:
   ```bash
   gz topic -t /X3/enable -m gz.msgs.Boolean -p 'data: false'
   ```

| Parameter | Positive Value (`+`) | Negative Value (`-`) | Units |
| :--- | :--- | :--- | :--- |
| `linear.x` | Forward | Backward | meters/sec |
| `linear.y` | Left | Right | meters/sec |
| `linear.z` | Up | Down | meters/sec |
| `angular.z` | Turn Left (CCW) | Turn Right (CW) | radians/sec |

*(Want to fly the larger X4 drone instead? Replace `/X3/` with `/X4/` in every command.)*

---

## Step 6: Save Your Custom World

If you add obstacles or rearrange objects in Gazebo:

1. Land the drone and click **Pause** in Gazebo.
2. Open the **top-left menu** in Gazebo and click **Save World** (or **Save World As**). *(Do not choose "Save Window Layout".)*
3. Save it to `/workspace/sim/worlds/my_world.sdf`.
4. Confirm in **Terminal B**:
   ```bash
   ls -lh /workspace/sim/worlds/my_world.sdf
   ```

Reopen it later in Terminal A with:
```bash
gz sim -r -v 4 /workspace/sim/worlds/my_world.sdf
```

---

## Step 7: Shut Down & Come Back Later

### Close Everything Cleanly
1. Land the drone.
2. In **Terminal A**, press `Ctrl+C` to close Gazebo.
3. In **Terminal B**, type `exit`.
4. In **Terminal A**, type `exit`.

> **Where your files live:** Anything saved inside `/workspace` is stored directly in your `drone-sim-core` folder on your computer and is safe. Files saved anywhere else inside Docker are deleted when Terminal A closes (because `run_docker.sh` uses `--rm`).

### Restart Next Time
1. Open a Linux/WSL terminal inside `drone-sim-core` and launch Docker:
   ```bash
   IMAGE=purc-drone-sim GPU=1 ./run_docker.sh
   ```
   *(Omit `GPU=1` if you are not using NVIDIA GPU passthrough.)*
2. Launch either the Crazyflie simulation ([Step 5A](#step-5a-fly-the-crazyflie-21-ros-2--gazebo)) or the X3/X4 world ([Step 5B](#step-5b-fly-the-x3--x4-multicopters-gazebo-velocity-control)).
3. Follow [Step 4](#step-4-open-a-second-terminal-for-flight-controls) to attach Terminal B.

---

## First-Flight Checklist

Complete these milestones to verify your setup works:

- [ ] Docker builds (`purc-drone-sim`) and starts without errors
- [ ] `printenv RMW_IMPLEMENTATION` outputs `rmw_cyclonedds_cpp`
- [ ] Crazyflie 2.1 launches in Gazebo (`ros_gz_crazyflie_bringup`) and publishes ROS 2 topics
- [ ] X3 & X4 world opens in Gazebo and X3 takes off, moves forward, turns, and lands safely
- [ ] A saved world file (`my_world.sdf`) reopens properly

**Need help?** Message a team lead with the **step number** that failed and copy-paste the exact terminal error.

---

## Troubleshooting

<details>
<summary><strong>“nvidia-container-cli: ldcache error: process /sbin/ldconfig terminated with signal 9” (Windows/WSL2)</strong></summary>

This is a transient WSL2/Docker Desktop GPU runtime issue that can happen right after a heavy `docker build`.

1. Quit **Docker Desktop** from the Windows system tray.
2. Open **PowerShell** and run:
   ```powershell
   wsl --shutdown
   ```
3. Reopen **Docker Desktop**, wait until `Engine running` appears in the bottom-left, and re-run with `GPU=1`.
4. If it still persists, update Docker Desktop to the latest version or run without `GPU=1` temporarily.
</details>

<details>
<summary><strong>“/usr/bin/env: 'bash\r': No such file or directory”</strong></summary>

A shell script or `Dockerfile` was saved with Windows **CRLF** line endings instead of Unix **LF** line endings.
* In VS Code, click **`CRLF`** in the bottom-right status bar on `run_docker.sh` or `docker/Dockerfile` and switch it to **`LF`**, then save.
* In WSL, you can also fix `run_docker.sh` directly with:
  ```bash
  sed -i 's/\r$//' run_docker.sh
  ```
</details>

<details>
<summary><strong>“gz” or “ros2”: command not found</strong></summary>

You are likely running the command in your regular computer terminal instead of inside Docker. Enter Docker using [Step 3](#step-3-enter-the-docker-workspace) (Terminal A) or [Step 4](#step-4-open-a-second-terminal-for-flight-controls) (Terminal B), then run:
```bash
command -v gz
command -v ros2
```
</details>

<details>
<summary><strong>“Failed to authorize local X11 access” or “cannot open display”</strong></summary>

Docker cannot connect to your screen to open the Gazebo window. In your **regular Ubuntu/WSL terminal (outside Docker)**, check:
```bash
echo "$DISPLAY"
xhost
```
* If `xhost` is missing, install `x11-xserver-utils` (see [Step 1](#step-1-one-time-computer-setup)).
* On Windows (WSLg), `DISPLAY` should read `:0`. If `/mnt/wslg/.X11-unix/` is missing `X0`, save your work, open **PowerShell**, and run `wsl.exe --shutdown` to restart WSL.
</details>

<details>
<summary><strong>Docker says the image is missing, or reports a GPU error</strong></summary>

* Verify [Step 2](#step-2-download-the-project--build-the-tools) finished without errors and that you used the exact name `purc-drone-sim` in both `docker build` and `run_docker.sh`.
* If `GPU=1` fails, run `IMAGE=purc-drone-sim ./run_docker.sh` without `GPU=1`.
</details>

<details>
<summary><strong>The drone appears in Gazebo, but ignores flight commands</strong></summary>

Make sure:
1. Gazebo is **playing** (not paused).
2. Terminal B is attached to the **same container** as Terminal A ([Step 4](#step-4-open-a-second-terminal-for-flight-controls)).
3. For X3/X4, you sent `/X3/enable` (`data: true`) first.

Check subscribers in **Terminal B**:
```bash
gz topic -l
gz topic -i -t /X3/gazebo/command/twist
```
</details>

---

## Optional: Sensor Lab & Visualization Tools

### Stationary Sensor Lab (`PURC_Gazebo_Starter`)
To test the stationary camera, LiDAR, and IMU world, stop any running Gazebo session (`Ctrl+C` in Terminal A) and run inside **Terminal A (Docker)**:
```bash
source /workspace/PURC_Gazebo_Starter/purc_gazebo_starter/scripts/env.sh
gz sim -r -v 4 "$PURC_LAB_ROOT/worlds/purc_lab.sdf"
```

### Foxglove Studio & PlotJuggler
Our Docker image includes `ros-jazzy-foxglove-bridge` and `ros-jazzy-plotjuggler-ros` for live 3D point-cloud, camera, TF, and telemetry visualization:
* **Foxglove Bridge:** Run `ros2 launch foxglove_bridge foxglove_bridge_launch.xml` inside Docker, then connect Foxglove Studio on your host browser/app to `ws://localhost:8765`.
* **PlotJuggler:** Run `ros2 run plotjuggler plotjuggler` inside Docker to graph live ROS 2 topics or inspect `rosbag2` recordings.

---

## Project Reference & Team Workflow

* **Software inside `purc-drone-sim`:**
  * **Base & ML:** Ubuntu 24.04 (`nvidia/cuda:12.8.2-base-ubuntu24.04`), PyTorch + TorchVision (`cu128`), OpenCV, NumPy 1.26.4 (`cv_bridge`-compatible).
  * **ROS 2 & Simulation:** ROS 2 Jazzy Desktop, Gazebo Harmonic (`ros_gz`), Cyclone DDS (`rmw_cyclonedds_cpp`), `colcon`, `rosdep`, Mesa OpenGL.
  * **Crazyflie 2.1 Stack:** `ros-jazzy-crazyflie` (`Crazyswarm2`), official `cflib`, `bitcraze/crazyflie-simulation`, and `ros_gz_crazyflie`.
  * **Autonomy & Diagnostics:** PCL (`pcl_ros`), `cv_bridge`, `vision_msgs`, `slam_toolbox`, `octomap_server`, `robot_localization`, Eigen3, Ceres, `xacro`, `teleop_twist_keyboard`, `foxglove_bridge`, `plotjuggler`.
* **Target Physical Hardware:**
  * **Phase 1 (Indoor Autonomy Testbed):** Crazyflie 2.1 + Crazyradio 2.0 (Flow deck v2 / Multi-ranger / Lighthouse).
  * **Phase 2 (Main Airframe):** Jetson Orin Nano, Livox Mid-360 LiDAR, OAK-D Lite camera, and Pixhawk 6X flight controller (PX4 autopilot + 3D SLAM).
* **Contributing Code:**
  * Always create a **feature branch**, test your changes, and open a **Pull Request (PR)** for review—never push directly to `main`.
  * Do not commit large downloaded 3D meshes or screen recordings to Git.
  * Automated CI checks verify that the Docker image builds, so a team member must still run the [First-Flight Checklist](#first-flight-checklist) manually to confirm graphics and flight behavior work properly.