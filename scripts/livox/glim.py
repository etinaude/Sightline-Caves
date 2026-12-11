#!/usr/bin/env python3
"""GLIM's side of glim_bag.sh: feed it a recorded session and turn its result into our files.

    glim.py convert BAG OUT   copy BAG into OUT with the lidar as PointCloud2, the one form GLIM reads
    glim.py config OUT        GLIM's installed settings with ours (glim_mid360s.json) over them
    glim.py export DUMP OUT   GLIM's result as OUT/map.pcd and OUT/map.path.csv, as map_bag.sh writes

convert only reads BAG. Run it with ROS's python (scripts/ros_env.sh).
"""

import argparse
import json
import os
import re
import struct
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / 'visualiser'))
import cloudio  # noqa: E402

LIDAR, IMU = '/livox/lidar', '/livox/imu'

# livox_ros_driver2/CustomPoint as CDR packs it: 19 bytes, padded to 20 so that the next
# offset_time is 4-byte aligned (the last point has no padding).
LIVOX_POINT = np.dtype({'names': ['offset_time', 'x', 'y', 'z', 'reflectivity', 'tag'],
                        'formats': ['<u4', '<f4', '<f4', '<f4', 'u1', 'u1'],
                        'offsets': [0, 4, 8, 12, 16, 17], 'itemsize': 20})
OUT_POINT = np.dtype([('x', '<f4'), ('y', '<f4'), ('z', '<f4'), ('intensity', '<f4'),
                      ('t', '<f4')])  # t: s since the scan's first point, as GLIM reads it


def read_custom_msg(buf):
    """(timebase ns, frame_id, points as LIVOX_POINT records) from a serialized CustomMsg.

    Reading the bytes directly takes milliseconds a scan; deserializing makes a Python object
    for each of its ~20k points."""
    if buf[1] != 1:
        raise ValueError('not little-endian CDR')
    aligned = lambda o, n: 4 + (o - 4 + n - 1) // n * n  # CDR aligns from after its 4-byte header
    o = 4 + 8  # header.stamp (sec, nanosec)
    (n,) = struct.unpack_from('<I', buf, o)
    frame_id = bytes(buf[o + 4:o + 4 + n - 1]).decode()
    o = aligned(o + 4 + n, 8)
    timebase, _point_num = struct.unpack_from('<QI', buf, o)
    o += 8 + 4 + 1 + 3  # timebase, point_num, lidar_id, rsvd[3]
    (count,) = struct.unpack_from('<I', buf, o)
    o += 4
    raw = bytes(buf[o:o + count * LIVOX_POINT.itemsize - 1]) + b'\0'
    return timebase, frame_id, np.frombuffer(raw, LIVOX_POINT, count)


def pointcloud2(timebase, frame_id, points):
    from sensor_msgs.msg import PointCloud2, PointField
    # As FAST-LIO keeps them: first or second returns of a real echo; no return is (0, 0, 0).
    keep = (((points['tag'] & 0x30) == 0x00) | ((points['tag'] & 0x30) == 0x10)) & (
        (points['x'] != 0) | (points['y'] != 0) | (points['z'] != 0))
    p = points[keep]
    out = np.empty(len(p), OUT_POINT)
    out['x'], out['y'], out['z'] = p['x'], p['y'], p['z']
    out['intensity'] = p['reflectivity']
    out['t'] = p['offset_time'] * 1e-9
    msg = PointCloud2()
    msg.header.stamp.sec, msg.header.stamp.nanosec = divmod(timebase, 10**9)
    msg.header.frame_id = frame_id
    msg.height, msg.width = 1, len(out)
    msg.fields = [PointField(name=name, offset=OUT_POINT.fields[name][1],
                             datatype=PointField.FLOAT32, count=1) for name in OUT_POINT.names]
    msg.point_step, msg.row_step = OUT_POINT.itemsize, OUT_POINT.itemsize * len(out)
    msg.data = out.tobytes()
    msg.is_dense = True
    return msg


def convert(bag, out):
    import rosbag2_py
    from rclpy.serialization import serialize_message

    info = rosbag2_py.Info().read_metadata(bag, '')
    types = {t.topic_metadata.name: t.topic_metadata.type for t in info.topics_with_message_count}
    total = sum(t.message_count for t in info.topics_with_message_count
                if t.topic_metadata.name in (LIDAR, IMU))
    if types.get(LIDAR) != 'livox_ros_driver2/msg/CustomMsg' or IMU not in types:
        sys.exit(f'{bag}: expected {LIDAR} (livox_ros_driver2/msg/CustomMsg) and {IMU}')

    reader = rosbag2_py.SequentialReader()
    reader.open(rosbag2_py.StorageOptions(uri=bag, storage_id=info.storage_identifier),
                rosbag2_py.ConverterOptions('', ''))
    reader.set_filter(rosbag2_py.StorageFilter(topics=[LIDAR, IMU]))
    writer = rosbag2_py.SequentialWriter()
    writer.open(rosbag2_py.StorageOptions(uri=out, storage_id='mcap'),
                rosbag2_py.ConverterOptions('cdr', 'cdr'))
    for topic_id, (name, type_) in enumerate(((LIDAR, 'sensor_msgs/msg/PointCloud2'),
                                             (IMU, types[IMU]))):
        writer.create_topic(rosbag2_py.TopicMetadata(
            id=topic_id, name=name, type=type_, serialization_format='cdr'))

    done = 0
    while reader.has_next():
        topic, data, stamp = reader.read_next()
        if topic == LIDAR:
            data = serialize_message(pointcloud2(*read_custom_msg(data)))
        writer.write(topic, data, stamp)
        done += 1
        if done % 20000 == 0:
            print(f'Converted {100 * done // total}%', file=sys.stderr, flush=True)
    del writer  # closes the bag, writing its metadata.yaml


def load_json(path):
    """GLIM's settings files: JSON with // and /* */ comments."""
    text = Path(path).read_text()
    strip = lambda m: m.group(0) if m.group(0).startswith('"') else ''
    return json.loads(re.sub(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*.*?\*/', strip, text, flags=re.S))


def config(out, installed=None):
    """installed: GLIM's config folder; default, the installed package's."""
    if installed is None:
        import ament_index_python
        installed = Path(ament_index_python.get_package_share_directory('glim')) / 'config'
    ours = json.loads((HERE / 'glim_mid360s.json').read_text())
    ours.pop('//')
    files = {p.name: load_json(p) for p in sorted(Path(installed).glob('*.json'))}
    # A setting GLIM renamed would otherwise be ignored without a word.
    unknown = [f'{name} {section}/{key}' for name, sections in ours.items()
               for section, values in sections.items() for key in values
               if key not in files.get(name, {}).get(section, {})]
    if unknown:
        sys.exit('glim_mid360s.json sets what this GLIM has no setting for: ' + ', '.join(unknown))
    os.makedirs(out, exist_ok=True)
    for name, settings in files.items():
        for section, values in ours.get(name, {}).items():
            settings[section].update(values)
        (Path(out) / name).write_text(json.dumps(settings, indent=2) + '\n')


def read_submap(folder):
    """(T_world_origin 4x4, frame stamps s, points float32 (N, 3) in the submap's frame,
    intensities float32 (N,) or None) from one submap of a GLIM dump."""
    lines = [line.strip() for line in (folder / 'data.txt').read_text().split('\n')]
    at = lines.index('T_world_origin:')
    T =np.array([[float(v) for v in lines[at + 1 + r].split()] for r in range(4)])
    stamps = [float(line.split()[1]) for line in lines if line.startswith('stamp:')]
    xyz = np.fromfile(folder / 'points_compact.bin', '<f4').reshape(-1, 3)
    intensity_file = folder / 'intensities_compact.bin'
    intensity = np.fromfile(intensity_file, '<f4') if intensity_file.exists() else None
    return T, stamps, xyz, intensity


def export(dump, out):
    dump, out = Path(dump), Path(out)
    if not (dump / 'traj_lidar.txt').stat().st_size:
        sys.exit('GLIM mapped nothing: was the rig still for the first few seconds after --skip?')
    traj = np.loadtxt(dump / 'traj_lidar.txt', ndmin=2)  # TUM: stamp x y z qx qy qz qw
    t0 = traj[0, 0]
    xyz, intensity, time = [], [], []
    for folder in sorted(p for p in dump.iterdir() if p.is_dir() and p.name.isdigit()):
        T, stamps, points, values = read_submap(folder)
        xyz.append(points.astype(np.float64) @ T[:3, :3].T + T[:3, 3])
        intensity.append(values if values is not None else np.zeros(len(points), np.float32))
        # A submap keeps no per-point times: give its points its middle frame's, for Play.
        time.append(np.full(len(points), stamps[len(stamps) // 2] - t0 if stamps else 0, np.float32))
    xyz = np.concatenate(xyz)
    out.mkdir(parents=True, exist_ok=True)
    cloudio.write_pcd(out / 'map.pcd', xyz, np.concatenate(intensity),
                      np.zeros(len(xyz), np.uint8), np.concatenate(time))
    path = traj.copy()
    path[:, 0] -= t0
    np.savetxt(out / 'map.path.csv', path, fmt='%.4f,%.4f,%.4f,%.4f,%.6f,%.6f,%.6f,%.6f',
               header='time,x,y,z,qx,qy,qz,qw', comments='')
    print(f'{len(xyz)} points, {len(path)} poses over {path[-1, 0]:.0f} s')


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = p.add_subparsers(dest='command', required=True)
    c = sub.add_parser('convert')
    c.add_argument('bag')
    c.add_argument('out')
    c = sub.add_parser('config')
    c.add_argument('out')
    c = sub.add_parser('export')
    c.add_argument('dump')
    c.add_argument('out')
    args = p.parse_args()
    if args.command == 'convert':
        convert(args.bag, args.out)
    elif args.command == 'config':
        config(args.out)
    else:
        export(args.dump, args.out)


if __name__ == '__main__':
    main()
