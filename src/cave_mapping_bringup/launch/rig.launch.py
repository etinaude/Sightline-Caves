"""Bring up the whole rig. Subsystems are added here stage by stage (see docs/PLAN.md)."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    args = [
        DeclareLaunchArgument(
            'tilted_lidar_tilt_deg', default_value='45.0',
            description='Tilt of the 3D-sweep lidar; positive tips the front of its scan '
                        'plane down.'),
        DeclareLaunchArgument('use_tilted_lidar', default_value='true'),
        DeclareLaunchArgument('use_camera', default_value='true'),
        DeclareLaunchArgument('use_sim_time', default_value='false'),
        DeclareLaunchArgument(
            'use_foxglove', default_value='true',
            description='Run foxglove_bridge for Foxglove Studio.'),
        DeclareLaunchArgument(
            'foxglove_address', default_value='127.0.0.1',
            description='Interface foxglove_bridge listens on. It has no authentication: '
                        'keep it on localhost or the wired link to the Pi.'),
    ]

    description = IncludeLaunchDescription(
        PathJoinSubstitution(
            [FindPackageShare('cave_mapping_description'), 'launch', 'description.launch.py']),
        launch_arguments={
            name: LaunchConfiguration(name)
            for name in ('tilted_lidar_tilt_deg', 'use_tilted_lidar', 'use_camera',
                         'use_sim_time')
        }.items(),
    )

    foxglove_bridge = Node(
        package='foxglove_bridge',
        executable='foxglove_bridge',
        condition=IfCondition(LaunchConfiguration('use_foxglove')),
        parameters=[{
            'address': LaunchConfiguration('foxglove_address'),
            'port': 8765,
            'use_sim_time': LaunchConfiguration('use_sim_time'),
        }],
    )

    return LaunchDescription(args + [description, foxglove_bridge])
