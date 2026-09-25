"""Publish the rig's static TF tree from cave_rig.urdf.xacro."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import (
    Command,
    FindExecutable,
    LaunchConfiguration,
    PathJoinSubstitution,
)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare

XACRO_ARGS = ('tilted_lidar_tilt_deg', 'use_tilted_lidar', 'use_camera', 'geometry_file')


def generate_launch_description():
    pkg = FindPackageShare('cave_mapping_description')

    args = [
        DeclareLaunchArgument(
            'tilted_lidar_tilt_deg', default_value='45.0',
            description='Tilt of the 3D-sweep lidar; positive tips the front of its scan '
                        'plane down. 0 = second horizontal lidar.'),
        DeclareLaunchArgument(
            'use_tilted_lidar', default_value='true',
            description='Include the tilted lidar frames.'),
        DeclareLaunchArgument(
            'use_camera', default_value='true',
            description='Include the camera frames.'),
        DeclareLaunchArgument(
            'geometry_file',
            default_value=PathJoinSubstitution([pkg, 'config', 'rig_geometry.yaml']),
            description='Measured sensor mount poses.'),
        DeclareLaunchArgument(
            'use_sim_time', default_value='false',
            description='Use /clock (bag replay).'),
    ]

    xacro_cmd = [FindExecutable(name='xacro'), ' ',
                 PathJoinSubstitution([pkg, 'urdf', 'cave_rig.urdf.xacro'])]
    for name in XACRO_ARGS:
        xacro_cmd += [f' {name}:=', LaunchConfiguration(name)]

    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        parameters=[{
            'robot_description': ParameterValue(Command(xacro_cmd), value_type=str),
            'use_sim_time': LaunchConfiguration('use_sim_time'),
        }],
    )

    return LaunchDescription(args + [robot_state_publisher])
