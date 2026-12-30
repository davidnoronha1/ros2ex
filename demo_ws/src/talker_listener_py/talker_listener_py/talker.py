"""Publish a numbered greeting on /chatter twice a second."""

import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class Talker(Node):
    def __init__(self):
        super().__init__("talker")
        self.declare_parameter("greeting", "hello")
        self.declare_parameter("period", 0.5)
        self._pub = self.create_publisher(String, "chatter", 10)
        self._count = 0
        period = self.get_parameter("period").value
        self.create_timer(period, self._tick)

    def _tick(self):
        msg = String()
        greeting = self.get_parameter("greeting").value
        msg.data = f"{greeting} #{self._count}"
        self._pub.publish(msg)
        self.get_logger().info(f"publish: {msg.data}")
        self._count += 1


def main(args=None):
    rclpy.init(args=args)
    node = Talker()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
