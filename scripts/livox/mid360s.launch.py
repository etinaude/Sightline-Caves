"""Livox Mid-360S: livox_ros_driver2 + RViz, with the IPs as launch arguments.

    ros2 launch scripts/livox/mid360s.launch.py lidar_ip:=192.168.1.1XX

scripts/livox/run.sh finds the lidar and calls this. The driver reads its IPs from a JSON file,
so this writes one from the driver's MID360s_config.json with the IPs filled in.

Topics: /livox/lidar (PointCloud2, or livox_ros_driver2/CustomMsg with xfer_format:=1) and
/livox/imu (the built-in IMU, 200 Hz), both in frame livox_frame.
"""

import json
import os
import tempfile
import time

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

SHARE = get_package_share_directory('livox_ros_driver2')


def _driver(context):
    def arg(name):
        return LaunchConfiguration(name).perform(context)

    with open(os.path.join(SHARE, 'config', 'MID360s_config.json')) as f:
        cfg = json.load(f)
    for host in cfg['Mid360s']['host_net_info']:
        host['host_ip'] = arg('host_ip')
    cfg['lidar_configs'][0]['ip'] = arg('lidar_ip')
    config_path = os.path.join(tempfile.gettempdir(), f"livox_mid360s_{arg('lidar_ip')}.json")
    with open(config_path, 'w') as f:
        json.dump(cfg, f, indent=2)

    return [Node(
        package='livox_ros_driver2',
        executable='livox_ros_driver2_node',
        name='livox_lidar_publisher',
        output='screen',
        parameters=[{
            'xfer_format': int(arg('xfer_format')),
            'multi_topic': 0,
            'data_src': 0,
            'publish_freq': float(arg('publish_freq')),
            'output_data_type': 0,
            'frame_id': 'livox_frame',
            'user_config_path': config_path,
        }],
        # The driver ignores SIGINT/SIGTERM, so don't make Ctrl-C wait 15 s before SIGKILL.
        sigterm_timeout='1',
        sigkill_timeout='1',
    )]


def generate_launch_description():
    bag_dir = os.path.expanduser(time.strftime('~/cave_maps/livox_%Y%m%d_%H%M%S'))
    return LaunchDescription([
        DeclareLaunchArgument(
            'lidar_ip', description='192.168.1.1XX, XX = last two digits of the serial number'),
        DeclareLaunchArgument('host_ip', default_value='192.168.1.50'),
        DeclareLaunchArgument(
            'xfer_format', default_value='0',
            description='0 = PointCloud2 (RViz/Foxglove), 1 = Livox CustomMsg (FAST-LIO)'),
        DeclareLaunchArgument('publish_freq', default_value='10.0', description='Hz'),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument(
            'record', default_value='false',
            description=f'Record /livox/lidar and /livox/imu to {bag_dir} (MCAP)'),
        OpaqueFunction(function=_driver),
        Node(
            package='rviz2',
            executable='rviz2',
            arguments=['-d', os.path.join(SHARE, 'config', 'display_point_cloud_ROS2.rviz')],
            condition=IfCondition(LaunchConfiguration('rviz')),
        ),
        ExecuteProcess(
            cmd=['ros2', 'bag', 'record', '-s', 'mcap', '-o', bag_dir,
                 '--topics', '/livox/lidar', '/livox/imu'],
            output='screen',
            condition=IfCondition(LaunchConfiguration('record')),
        ),
    ])
