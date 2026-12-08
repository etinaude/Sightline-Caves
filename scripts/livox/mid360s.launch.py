"""Livox Mid-360S: livox_ros_driver2 + RViz, optionally FAST-LIO2 SLAM, with the IPs as arguments.

    ros2 launch scripts/livox/mid360s.launch.py lidar_ip:=192.168.1.1XX [slam:=true]

visualise.sh, record.sh and slam.sh find the lidar and call this. The driver reads its IPs from
a JSON file, so this writes one from the driver's MID360s_config.json with the IPs filled in.

Topics: /livox/lidar (PointCloud2, or Livox CustomMsg with xfer_format:=1 or slam:=true) and
/livox/imu (the built-in IMU, 200 Hz), both in frame livox_frame.

With slam:=true, FAST-LIO2 also publishes /cloud_registered (latest scan), /Laser_map (the map so
far), /Odometry and /path in frame camera_init. It saves the map to <out_dir>/map.pcd as it
grows (setup.sh's fast_lio.patch), and
    ros2 service call /map_save std_srvs/srv/Trigger
saves the rest now: slam.sh calls that when you press Ctrl-C.
"""

import json
import os
import tempfile
import time

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, OpaqueFunction, TimerAction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

HERE = os.path.dirname(os.path.realpath(__file__))


def _true(value):
    return value.strip().lower() in ('true', '1', 'yes')


def _launch(context):
    def arg(name):
        return LaunchConfiguration(name).perform(context)

    slam = _true(arg('slam'))
    out_dir = os.path.expanduser(arg('out_dir'))
    driver_share = get_package_share_directory('livox_ros_driver2')

    with open(os.path.join(driver_share, 'config', 'MID360s_config.json')) as f:
        cfg = json.load(f)
    for host in cfg['Mid360s']['host_net_info']:
        host['host_ip'] = arg('host_ip')
    cfg['lidar_configs'][0]['ip'] = arg('lidar_ip')
    config_path = os.path.join(tempfile.gettempdir(), f"livox_mid360s_{arg('lidar_ip')}.json")
    with open(config_path, 'w') as f:
        json.dump(cfg, f, indent=2)

    actions = [Node(
        package='livox_ros_driver2',
        executable='livox_ros_driver2_node',
        name='livox_lidar_publisher',
        output='screen',
        parameters=[{
            # FAST-LIO needs CustomMsg: unlike PointCloud2, it carries each point's time, which
            # FAST-LIO uses to undo the rig's motion during a scan.
            'xfer_format': 1 if slam else int(arg('xfer_format')),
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

    rviz_config = os.path.join(driver_share, 'config', 'display_point_cloud_ROS2.rviz')
    if slam:
        os.makedirs(out_dir, exist_ok=True)
        # When its publishers come up, the driver first sends a burst of queued data: ~2 s of
        # clouds and sparse IMU samples. FAST-LIO initialised on that burst diverges, so start it
        # once the data is streaming steadily.
        actions.append(TimerAction(period=float(arg('slam_delay')), actions=[Node(
            package='fast_lio',
            executable='fastlio_mapping',
            name='fast_lio',
            output='screen',
            parameters=[
                os.path.expanduser(arg('slam_config')),
                {'map_file_path': os.path.join(out_dir, 'map.pcd')},
            ],
        )]))
        rviz_config = os.path.join(
            get_package_share_directory('fast_lio'), 'rviz', 'fastlio.rviz')

    if _true(arg('rviz')):
        actions.append(Node(package='rviz2', executable='rviz2', arguments=['-d', rviz_config]))

    if _true(arg('record')):
        actions.append(ExecuteProcess(
            cmd=['ros2', 'bag', 'record', '-s', 'mcap', '-o', os.path.join(out_dir, 'bag'),
                 '--topics', '/livox/lidar', '/livox/imu'],
            output='screen',
        ))
    return actions


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            'lidar_ip', description='192.168.1.1XX, XX = last two digits of the serial number'),
        DeclareLaunchArgument('host_ip', default_value='192.168.1.50'),
        DeclareLaunchArgument(
            'slam', default_value='false',
            description='Run FAST-LIO2 and build a map (forces xfer_format 1)'),
        DeclareLaunchArgument(
            'slam_config', default_value=os.path.join(HERE, 'fast_lio_mid360s.yaml'),
            description='FAST-LIO parameters file'),
        DeclareLaunchArgument(
            'slam_delay', default_value='8.0',
            description='Seconds after the driver starts before FAST-LIO starts'),
        DeclareLaunchArgument(
            'xfer_format', default_value='0',
            description='0 = PointCloud2 (RViz/Foxglove), 1 = Livox CustomMsg (FAST-LIO)'),
        DeclareLaunchArgument('publish_freq', default_value='10.0', description='Hz'),
        DeclareLaunchArgument('rviz', default_value='true'),
        DeclareLaunchArgument(
            'record', default_value='false',
            description='Record /livox/lidar and /livox/imu to <out_dir>/bag (MCAP)'),
        DeclareLaunchArgument(
            'out_dir', default_value=time.strftime('~/cave_maps/livox_%Y%m%d_%H%M%S'),
            description='Session folder for the bag and the map'),
        OpaqueFunction(function=_launch),
    ])
