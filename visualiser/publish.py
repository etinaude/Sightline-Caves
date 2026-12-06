"""Publishing a saved scan: the two copies the online library keeps of it, made into one folder.

Run as `publish.py prepare CLOUD OUT [--walls WALLS.ply] [--label L]... [--percent P] [--name N]`.
It writes into OUT (only there):
- raw.laz: every point. LAS 1.4, point format 6, 0.1 mm steps from an offset near the cloud's
  minimum. The intensity is rounded into the standard field, with an exact float copy in the
  extra-bytes field intensity_f; point_source_id is the scan each point came from (0 if the cloud
  doesn't say). A VLR (user_id cave-mapping, record 1) holds JSON {name, labels}.
- small.ply: the copy the viewer shows. About P% of the points (3% by default), at least 150 000
  (or all of them) and at most 2 000 000, thinned evenly: one real point kept per voxel, the voxel
  size found by bisection. Float32 x y z (map coordinates) and intensity, uchar source.
- view.json and view.bin.gz: viewdata's format, made from the small copy (all of it, with the
  fit colours for a merge), gzipped. total is the raw count, shown the small one.
- mesh.json and mesh.bin.gz, with --walls: the walls, at most 400 000 triangles, viewdata's mesh
  format, gzipped.
- thumb.png: the picture from above.
- manifest.json: the counts, view.json, mesh.json and each file's name, size and content type.
"""

import argparse
import gzip
import json
import math
import os
import signal
import sys

import numpy as np

import cloudio
import viewdata

SMALL_MIN = 150_000     # points in the small copy, unless the scan has fewer
SMALL_MAX = 2_000_000   # about 30 MB in the browser
POOL = 20               # thin from at most this many times the target, picked at random
TOLERANCE = 0.1         # the small copy is within 10% of the target count
TRIES = 30              # voxel sizes tried at most
MESH_MAX = 400_000      # triangles in the published walls
CHUNK = 2_000_000       # points written to raw.laz at a time
SCALE = 0.0001          # metres per step in raw.laz
VLR_USER = 'cave-mapping'
TYPES = {'.laz': 'application/vnd.laszip', '.ply': 'application/octet-stream',
         '.gz': 'application/gzip', '.png': 'image/png'}


class PublishError(Exception):
    """Something that stops the copies being made, explained for the user."""


def _quiet(msg, progress=None):
    pass


def target_count(n, percent):
    return int(min(max(round(n * percent / 100), min(n, SMALL_MIN)), SMALL_MAX))


def thin_to(xyz, target, seed=0, log=_quiet):
    """Indices (sorted) of about `target` points, spread evenly: the first point in each voxel,
    with the voxel size bisected until the count is within TOLERANCE of target (or the closest
    found). Positions are kept as they are, not averaged."""
    n = len(xyz)
    if n <= target:
        return np.arange(n)
    pool = None
    if n > POOL * target:
        # A random subset first keeps it quick and small for maps of 100 million points.
        pool = np.sort(np.random.default_rng(seed).choice(n, POOL * target, replace=False))
        xyz = xyz[pool]
    # Voxel sizes keeping too many (small) and too few (large) points: the bracket narrows on
    # every try.
    small, large = 1e-4, max(float(np.ptp(xyz, axis=0).max()), 1e-3) * 2
    size = math.sqrt(small * large)
    best = None
    for _ in range(TRIES):
        keep = cloudio.thin(xyz, size)
        if best is None or abs(len(keep) - target) < abs(len(best) - target):
            best = keep
        log(f'Thinning: {len(keep):,} points at {size * 100:.2f} cm')
        if abs(len(keep) - target) <= TOLERANCE * target:
            break
        if len(keep) > target:
            small = size
        else:
            large = size
        if large / small < 1.01:
            break  # the count jumps past the target here (many identical points)
        # On surfaces the count goes as 1 / size², so try where that says, if it's inside the
        # bracket; else halve the bracket (in log scale).
        guess = size * math.sqrt(len(keep) / target)
        size = guess if small < guess < large else math.sqrt(small * large)
    return best if pool is None else pool[best]


def write_laz(path, xyz, intensity, source, name, labels, log=_quiet):
    """Every point as LAZ, written a chunk at a time so a big map needs little more memory."""
    try:
        import laspy
    except ImportError as e:
        raise PublishError("laspy isn't installed: scripts/map_merge.sh installs it on its next "
                           "run") from e
    n = len(xyz)
    header = laspy.LasHeader(point_format=6, version='1.4')
    header.scales = np.full(3, SCALE)
    header.offsets = np.floor(xyz.min(0))
    header.add_extra_dim(laspy.ExtraBytesParams(name='intensity_f', type=np.float32,
                                                description='Exact intensity'))
    header.vlrs.append(laspy.VLR(user_id=VLR_USER, record_id=1, description='Name and labels',
                                 record_data=json.dumps({'name': name, 'labels': labels})
                                 .encode('utf-8')))
    if intensity is None:
        intensity = np.zeros(n, np.float32)
    try:
        with laspy.open(path, mode='w', header=header, do_compress=True) as out:
            for a in range(0, n, CHUNK):
                b = min(a + CHUNK, n)
                rec = laspy.ScaleAwarePointRecord.zeros(b - a, header=header)
                rec.x, rec.y, rec.z = xyz[a:b, 0], xyz[a:b, 1], xyz[a:b, 2]
                rec.intensity = np.clip(np.round(intensity[a:b]), 0, 65535).astype(np.uint16)
                rec['intensity_f'] = intensity[a:b].astype(np.float32)
                if source is not None:
                    rec.point_source_id = source[a:b].astype(np.uint16)
                out.write_points(rec)
                log(f'Writing raw.laz: {b:,} of {n:,} points', b / n)
    except laspy.LaspyException as e:
        raise PublishError(f"Couldn't write raw.laz: {e}") from e


def write_small_ply(path, xyz, intensity, source):
    """Binary little-endian PLY: float32 x y z intensity, and uchar source if there is one."""
    fields = [('x', '<f4'), ('y', '<f4'), ('z', '<f4'), ('intensity', '<f4')]
    if source is not None:
        fields.append(('source', 'u1'))
    rec = np.empty(len(xyz), fields)
    rec['x'], rec['y'], rec['z'] = xyz[:, 0], xyz[:, 1], xyz[:, 2]
    rec['intensity'] = 0 if intensity is None else intensity
    if source is not None:
        rec['source'] = source
    header = ('ply\nformat binary_little_endian 1.0\ncomment published by cave-mapping\n'
              f'element vertex {len(xyz)}\n'
              + ''.join(f'property {"uchar" if t == "u1" else "float"} {f}\n' for f, t in fields)
              + 'end_header\n')
    with open(path, 'wb') as f:
        f.write(header.encode('ascii'))
        f.write(rec.tobytes())


def write_gz(path, data):
    with open(path, 'wb') as f:
        f.write(gzip.compress(data, compresslevel=6, mtime=0))


def walls_mesh(path, log=_quiet):
    """The walls' vertices and triangles, decimated to MESH_MAX triangles if there are more."""
    import finish  # it imports viewdata; only needed for walls
    o3d = finish._o3d()
    mesh = o3d.io.read_triangle_mesh(path)
    if len(mesh.triangles) > MESH_MAX:
        log(f'Simplifying the walls: {len(mesh.triangles):,} triangles to {MESH_MAX:,}')
        mesh = mesh.simplify_quadric_decimation(MESH_MAX)
        mesh.remove_unreferenced_vertices()
    return np.asarray(mesh.vertices), np.asarray(mesh.triangles)


def run_prepare(args, log):
    """Both copies of one saved scan, into args.out."""
    out = args.out
    log(f'Reading {os.path.basename(args.cloud)}', 0.02)
    xyz, intensity, source = cloudio.read_cloud(args.cloud, with_source=True)
    n = len(xyz)
    log(f'Read {n:,} points', 0.2)
    labels = list(args.label or []) or [os.path.basename(args.cloud)]
    if source is not None and len(source) and int(source.max()) >= len(labels):
        labels += [f'scan {i + 1}' for i in range(len(labels), int(source.max()) + 1)]
    name = args.name or os.path.splitext(os.path.basename(args.cloud))[0]
    os.makedirs(out, exist_ok=True)

    write_laz(os.path.join(out, 'raw.laz'), xyz, intensity, source, name, labels,
              lambda m, p=None: log(m, 0.2 + 0.35 * (p or 0)))

    target = target_count(n, args.percent)
    log(f'Thinning to about {target:,} points', 0.55)
    keep = thin_to(xyz, target, log=lambda m, p=None: log(m, 0.6))
    s_xyz = xyz[keep]
    s_inten = None if intensity is None else intensity[keep]
    s_source = None if source is None else source[keep]
    log(f'Kept {len(keep):,} points', 0.65)
    write_small_ply(os.path.join(out, 'small.ply'), s_xyz, s_inten, s_source)

    view, data = viewdata.build(s_xyz, s_inten, s_source, labels, max_points=len(s_xyz),
                                log=lambda m, p=None: log(m, 0.7))
    view['total'] = n
    with open(os.path.join(out, 'view.json'), 'w') as f:
        json.dump(view, f)
    write_gz(os.path.join(out, 'view.bin.gz'), data)

    mesh = None
    if args.walls:
        log('Reading the walls', 0.85)
        vertices, triangles = walls_mesh(args.walls, lambda m, p=None: log(m, 0.87))
        if len(triangles):
            import finish
            # The vertices take their colours from the small copy, so they match the points.
            finish.mesh_view(out, vertices, triangles, s_xyz, s_inten, s_source, view['centre'])
            bin_path = os.path.join(out, 'mesh.bin')
            with open(bin_path, 'rb') as f:
                write_gz(os.path.join(out, 'mesh.bin.gz'), f.read())
            os.remove(bin_path)
            with open(os.path.join(out, 'mesh.json')) as f:
                mesh = json.load(f)

    log('Drawing the picture from above', 0.95)
    viewdata.write_png(os.path.join(out, 'thumb.png'), viewdata.thumbnail(xyz))

    def entry(name, **extra):
        return {'name': name, 'size': os.path.getsize(os.path.join(out, name)),
                'contentType': TYPES[os.path.splitext(name)[1]], **extra}
    manifest = {
        'format': 1, 'percent': args.percent, 'points': n, 'smallPoints': int(len(keep)),
        'view': view, 'mesh': mesh,
        'files': {'raw': entry('raw.laz', points=n), 'small': entry('small.ply',
                                                                    points=int(len(keep))),
                  'view': entry('view.bin.gz'), 'mesh': entry('mesh.bin.gz') if mesh else None,
                  'thumb': entry('thumb.png')},
    }
    with open(os.path.join(out, 'manifest.json'), 'w') as f:
        json.dump(manifest, f)
    log('Ready', 0.99)
    return {'points': n, 'smallPoints': int(len(keep))}


def main(argv=None):
    p = argparse.ArgumentParser(prog='publish.py', description=__doc__.split('\n\n')[0])
    sub = p.add_subparsers(dest='step', required=True)
    b = sub.add_parser('prepare', help="make a saved scan's copies for the online library")
    b.add_argument('cloud')
    b.add_argument('out')
    b.add_argument('--walls', help='its walls mesh (PLY)')
    b.add_argument('--label', action='append', help='source scan names, in order')
    b.add_argument('--percent', type=int, default=3, choices=range(1, 11), metavar='1-10',
                   help='how much of the scan the small copy keeps (default 3)')
    b.add_argument('--name', help="the scan's name, kept in raw.laz")
    b.add_argument('--json', action='store_true', help='progress as JSON lines')
    args = p.parse_args(argv)

    def log(msg, progress=None):
        if not args.json:
            print(msg, flush=True)
            return
        event = {'log': msg}
        if progress is not None:
            event['progress'] = round(progress, 3)
        print(json.dumps(event), flush=True)
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(143))
    try:
        done = run_prepare(args, log)
    except (cloudio.CloudError, OSError, PublishError) as e:
        print(json.dumps({'error': str(e)}) if args.json else f'Error: {e}', flush=True)
        return 1
    if args.json:
        print(json.dumps({'done': done}), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
