import math
import rclpy
from rclpy.node import Node
from nav_msgs.msg import Odometry
from std_msgs.msg import Float32, String
from geometry_msgs.msg import Twist


class AutonomyNode(Node):
    def __init__(self):
        super().__init__('autonomy_node')

        # Waypoints in (x, y, z) meters relative to map origin
        self.waypoints = [
            (2.0, 0.0, 0.5),
            (2.0, 2.0, 0.5),
            (0.0, 2.0, 0.5),
            (0.0, 0.0, 0.5),
        ]
        self.current_wp_idx = 0
        self.goal_tolerance = 0.25      # meters
        self.safety_distance = 1.5      # meters
        self.max_speed = 0.5            # m/s

        # State variables
        self.pos = None
        self.yaw = 0.0
        self.closest_obstacle = float('inf')
        self.last_state = ""

        # Subscribers
        self.odom_sub = self.create_subscription(
            Odometry, '/Odometry', self.odom_callback, 10
        )
        self.obs_sub = self.create_subscription(
            Float32, '/closest_obstacle_distance', self.obstacle_callback, 10
        )

        # Publishers
        self.cmd_pub = self.create_publisher(Twist, '/cmd_vel', 10)
        self.state_pub = self.create_publisher(String, '/autonomy/state', 10)

        # Control loop at 10 Hz
        self.timer = self.create_timer(0.1, self.control_loop)
        self.get_logger().info('Autonomy node started. Waiting for /Odometry...')

    def odom_callback(self, msg: Odometry):
        self.pos = msg.pose.pose.position
        q = msg.pose.pose.orientation
        siny_cosp = 2.0 * (q.w * q.z + q.x * q.y)
        cosy_cosp = 1.0 - 2.0 * (q.y * q.y + q.z * q.z)
        self.yaw = math.atan2(siny_cosp, cosy_cosp)

    def obstacle_callback(self, msg: Float32):
        self.closest_obstacle = msg.data

    def control_loop(self):
        cmd = Twist()
        state_msg = String()

        if self.pos is None:
            state_msg.data = 'WAITING_FOR_ODOMETRY'
            self.publish_state(state_msg)
            return

        # 1. Check safety threshold first
        if self.closest_obstacle < self.safety_distance:
            cmd.linear.x = 0.0
            cmd.linear.y = 0.25  # Sidestep left to clear obstacle
            cmd.linear.z = 0.0
            state_msg.data = f'AVOIDING (obstacle at {self.closest_obstacle:.2f} m)'
            self.cmd_pub.publish(cmd)
            self.publish_state(state_msg)
            return

        # 2. Check if all waypoints are complete
        if self.current_wp_idx >= len(self.waypoints):
            state_msg.data = 'MISSION_COMPLETE'
            self.cmd_pub.publish(cmd)  # Zero velocity hover
            self.publish_state(state_msg)
            return

        # 3. Navigate toward active waypoint
        tx, ty, tz = self.waypoints[self.current_wp_idx]
        dx = tx - self.pos.x
        dy = ty - self.pos.y
        dz = tz - self.pos.z
        dist_to_wp = math.sqrt(dx * dx + dy * dy + dz * dz)

        if dist_to_wp < self.goal_tolerance:
            self.get_logger().info(
                f'Reached waypoint {self.current_wp_idx + 1}: ({tx}, {ty}, {tz})'
            )
            self.current_wp_idx += 1
            state_msg.data = f'WAYPOINT_{self.current_wp_idx}_REACHED'
            self.cmd_pub.publish(cmd)
            self.publish_state(state_msg)
            return

        # Proportional velocity in world frame, rotated to drone body frame
        kp = 0.6
        vx_world = max(-self.max_speed, min(self.max_speed, kp * dx))
        vy_world = max(-self.max_speed, min(self.max_speed, kp * dy))

        cmd.linear.x = math.cos(self.yaw) * vx_world + math.sin(self.yaw) * vy_world
        cmd.linear.y = -math.sin(self.yaw) * vx_world + math.cos(self.yaw) * vy_world
        cmd.linear.z = max(-0.3, min(0.3, kp * dz))

        state_msg.data = (
            f'NAVIGATING_TO_WP_{self.current_wp_idx + 1} '
            f'(dist: {dist_to_wp:.2f} m, clear: {self.closest_obstacle:.2f} m)'
        )
        self.cmd_pub.publish(cmd)
        self.publish_state(state_msg)

    def publish_state(self, state_msg: String):
        if state_msg.data != self.last_state:
            self.get_logger().info(state_msg.data)
            self.last_state = state_msg.data
        self.state_pub.publish(state_msg)


def main(args=None):
    rclpy.init(args=args)
    node = AutonomyNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
