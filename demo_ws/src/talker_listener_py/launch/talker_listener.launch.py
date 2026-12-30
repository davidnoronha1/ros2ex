from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        Node(package="talker_listener_py", executable="talker", output="screen"),
        Node(package="talker_listener_py", executable="listener", output="screen"),
    ])
