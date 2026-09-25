import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import xacro
import yaml

PKG = Path(__file__).resolve().parents[1]
XACRO_FILE = PKG / 'urdf' / 'cave_rig.urdf.xacro'
GEOMETRY_FILE = PKG / 'config' / 'rig_geometry.yaml'


def build(**args):
    mappings = {'geometry_file': str(GEOMETRY_FILE)}
    mappings.update({k: str(v).lower() if isinstance(v, bool) else str(v)
                     for k, v in args.items()})
    doc = xacro.process_file(str(XACRO_FILE), mappings=mappings)
    return ET.fromstring(doc.toxml())


def joints(robot):
    return {j.get('name'): j for j in robot.findall('joint')}


def origin(joint):
    o = joint.find('origin')
    return ([float(v) for v in o.get('xyz').split()],
            [float(v) for v in o.get('rpy').split()])


def rpy_matrix(roll, pitch, yaw):
    """URDF rpy: fixed-axis X, then Y, then Z."""
    cr, sr, cp, sp, cy, sy = (math.cos(roll), math.sin(roll), math.cos(pitch),
                              math.sin(pitch), math.cos(yaw), math.sin(yaw))
    rx = np.array([[1, 0, 0], [0, cr, -sr], [0, sr, cr]])
    ry = np.array([[cp, 0, sp], [0, 1, 0], [-sp, 0, cp]])
    rz = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    return rz @ ry @ rx


def test_tree_is_rooted_at_base_link():
    robot = build()
    links = {link.get('name') for link in robot.findall('link')}
    parents = {}
    for j in robot.findall('joint'):
        child = j.find('child').get('link')
        assert child not in parents, f'{child} has two parents'
        parents[child] = j.find('parent').get('link')
    assert links - set(parents) == {'base_link'}
    assert {'imu_link', 'horizontal_lidar_link', 'tilted_lidar_link',
            'camera_link', 'camera_optical_frame'} <= links


@pytest.mark.parametrize('tilt_deg', [0.0, 30.0, 45.0, 60.0])
def test_tilt_argument_sets_plate_pitch(tilt_deg):
    _, rpy = origin(joints(build(tilted_lidar_tilt_deg=tilt_deg))['tilted_lidar_mount_joint'])
    assert rpy == pytest.approx([0.0, math.radians(tilt_deg), 0.0])


def test_positive_tilt_points_front_of_scan_plane_down():
    _, rpy = origin(joints(build(tilted_lidar_tilt_deg=45.0))['tilted_lidar_mount_joint'])
    forward = rpy_matrix(*rpy) @ np.array([1.0, 0.0, 0.0])
    assert forward[0] > 0 and forward[2] < 0
    assert forward[2] == pytest.approx(-math.sin(math.radians(45.0)))


def test_mount_poses_come_from_geometry_file():
    geo = yaml.safe_load(GEOMETRY_FILE.read_text())
    js = joints(build())
    for frame in ('imu', 'horizontal_lidar', 'camera'):
        xyz, rpy = origin(js[f'{frame}_link_joint'])
        assert xyz == pytest.approx(geo[frame]['xyz'])
        assert rpy == pytest.approx([math.radians(d) for d in geo[frame]['rpy_deg']])
    xyz, _ = origin(js['tilted_lidar_mount_joint'])
    assert xyz == pytest.approx(geo['tilted_lidar']['xyz'])


def test_optional_sensors_can_be_left_out():
    links = {link.get('name')
             for link in build(use_tilted_lidar=False, use_camera=False).findall('link')}
    assert 'tilted_lidar_link' not in links
    assert 'camera_link' not in links
    assert {'base_link', 'imu_link', 'horizontal_lidar_link'} <= links
