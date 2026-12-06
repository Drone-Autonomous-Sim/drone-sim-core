import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import PointCloud2
from sensor_msgs_py import point_cloud2
from std_msgs.msg import Float32


class LidarSkeletonNode(Node):
    def __init__(self):
        super().__init__('lidar_skeleton_node')

        self.subscription = self.create_subscription(
            PointCloud2,
            '/points',
            self.lidar_callback,
            qos_profile_sensor_data,
        )

        self.closest_pub = self.create_publisher(Float32, '/closest_obstacle_distance', 10)

        self.min_range = 0.35  # Ignore points closer than 35 cm (drone frame/propellers)
        self.max_range = 15.0  # Ignore points farther than 15 m

        self.get_logger().info('LiDAR skeleton node started. Waiting for PointCloud2 on /points...')

    def lidar_callback(self, msg: PointCloud2):
        xyz = point_cloud2.read_points_numpy(
            msg,
            field_names=('x', 'y', 'z'),
            skip_nans=True,
        )

        if xyz.shape[0] == 0:
            return

        x, y, z = xyz[:, 0], xyz[:, 1], xyz[:, 2]
        distances = np.sqrt(x**2 + y**2 + z**2)

        # Keep points outside the drone frame, within max range, at drone height, and in front (+X)
        valid_mask = (
            (distances > self.min_range)
            & (distances < self.max_range)
            & (z > -0.3)
            & (z < 0.5)
            & (x > 0.0)
        )

        forward_distances = distances[valid_mask]

        out_msg = Float32()
        if forward_distances.shape[0] > 0:
            out_msg.data = float(np.min(forward_distances))
        else:
            out_msg.data = float('inf')

        self.closest_pub.publish(out_msg)


def main(args=None):
    rclpy.init(args=args)
    node = LidarSkeletonNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
