"""The point data the browser explorer loads: view.json (a description) and view.bin.

view.bin holds, for `shown` points: float32 x y z (relative to `centre`), then uint8 intensity
(scaled over the 1st-99th percentile), then uint8 source (index into `labels`).

Run as `viewdata.py build CLOUD OUT [--walls WALLS.ply] [--label L]...`, it makes everything the
Scans page shows of a saved scan into OUT: view.json and view.bin, mesh.json and mesh.bin for
its walls, and thumb.png, a picture from above.
"""

import argparse
import json
import os
import signal
import struct
import sys
import zlib

import numpy as np

import cloudio

THUMB = 256  # pixels across

MAX_POINTS = 4_000_000


def spacing(xyz, sample=1_000_000):
    """Typical distance between neighbouring points (m), from how many points share a cell."""
    n = len(xyz)
    if n < 10:
        return 0.05
    if n > sample:
        xyz = xyz[np.random.default_rng(1).choice(n, sample, replace=False)]
    cell = 0.1
    for _ in range(12):
        per_cell = len(xyz) / len(cloudio.thin(xyz, cell))
        if per_cell >= 4:
            # Points on surfaces: per_cell ~ (cell / s)^2. Undo the subsampling at the end.
            return float(cell / np.sqrt(per_cell) * np.sqrt(len(xyz) / n))
        cell *= 2
    return float(cell)


def scale_intensity(values, reference):
    """values as uint8, 0-255 over the 1st-99th percentile of reference (all zeros if none)."""
    if values is None or reference is None or not np.any(reference):
        return np.zeros(0 if values is None else len(values), np.uint8)
    a, b = np.percentile(reference, [1, 99])
    return np.clip((values - a) / max(b - a, 1e-9) * 255, 0, 255).astype(np.uint8)


def build(xyz, intensity, source, labels, max_points=MAX_POINTS, centre=None):
    """centre: keep an earlier view's, so the camera stays put when the map is trimmed."""
    n = len(xyz)
    if intensity is None:
        intensity = np.zeros(n, np.float32)
    if source is None:
        source = np.zeros(n, np.uint8)
    if n > max_points:
        idx = np.sort(np.random.default_rng(0).choice(n, max_points, replace=False))
        xyz, intensity, source = xyz[idx], intensity[idx], source[idx]
    lo, hi = xyz.min(0), xyz.max(0)
    centre = np.round((lo + hi) / 2, 1) if centre is None else np.asarray(centre, np.float64)
    pos = (xyz - centre).astype('<f4')
    has_intensity = bool(np.any(intensity))
    inten = scale_intensity(intensity, intensity)
    header = {
        'total': int(n), 'shown': int(len(xyz)), 'centre': centre.tolist(),
        'min': (lo - centre).tolist(), 'max': (hi - centre).tolist(),
        'labels': list(labels), 'intensity': has_intensity, 'spacing': spacing(xyz),
    }
    return header, pos.tobytes() + inten.tobytes() + source.astype(np.uint8).tobytes()


def write(directory, xyz, intensity, source, labels, centre=None):
    header, data = build(xyz, intensity, source, labels, centre=centre)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, 'view.bin'), 'wb') as f:
        f.write(data)
    with open(os.path.join(directory, 'view.json'), 'w') as f:
        json.dump(header, f)
    return header


def thumbnail(xyz, size=THUMB, sample=2_000_000):
    """RGBA picture from above (looking down z): the highest point in each pixel, coloured by
    height like merged.ply, centred on a transparent square."""
    if len(xyz) > sample:
        xyz = xyz[np.random.default_rng(2).choice(len(xyz), sample, replace=False)]
    # Framed on all but the farthest stray points, which would shrink the scan to a speck.
    lo, hi = np.percentile(xyz[:, :2], [0.5, 99.5], axis=0)
    pad = (hi - lo) * 0.03
    lo, hi = lo - pad, hi + pad
    xyz = xyz[np.all((xyz[:, :2] >= lo) & (xyz[:, :2] <= hi), axis=1)]
    scale = (size - 3) / max(float((hi - lo).max()), 1e-6)
    offset = (size - (hi - lo) * scale) / 2
    col, row = np.floor((xyz[:, :2] - lo) * scale + offset).astype(int).T
    row = size - 1 - row
    order = np.argsort(xyz[:, 2], kind='stable')  # the highest is drawn last, so it shows
    img = np.zeros((size, size, 4), np.uint8)
    img[row[order], col[order], :3] = cloudio.height_colours(xyz[:, 2])[order]
    img[row[order], col[order], 3] = 255
    # Fill single-pixel gaps from a neighbour, so sparse scans read as surfaces.
    for dr, dc in ((0, 1), (1, 0), (0, -1), (-1, 0)):
        empty = img[..., 3] == 0
        shifted = np.roll(img, (dr, dc), axis=(0, 1))
        img[empty] = shifted[empty]
    return img


def write_png(path, rgba):
    """An 8-bit RGBA PNG, with only zlib (no image library needed)."""
    h, w = rgba.shape[:2]
    raw = np.hstack([np.zeros((h, 1), np.uint8), rgba.reshape(h, w * 4)]).tobytes()

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data
                + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def run_build(args, log):
    """Everything the Scans page needs of one saved scan, into args.out."""
    log(f'Reading {os.path.basename(args.cloud)}', 0.02)
    xyz, intensity, source = cloudio.read_cloud(args.cloud, with_source=True)
    log(f'Read {len(xyz):,} points', 0.4)
    labels = list(args.label or []) or [os.path.basename(args.cloud)]
    if source is not None and len(source) and int(source.max()) >= len(labels):
        labels += [f'scan {i + 1}' for i in range(len(labels), int(source.max()) + 1)]
    os.makedirs(args.out, exist_ok=True)
    header = write(args.out, xyz, intensity, source, labels)
    log('Drawing the picture from above', 0.6)
    write_png(os.path.join(args.out, 'thumb.png'), thumbnail(xyz))
    if args.walls:
        log('Reading the walls', 0.7)
        import finish  # it imports this module; only needed for walls
        mesh = finish._o3d().io.read_triangle_mesh(args.walls)
        vertices, triangles = np.asarray(mesh.vertices), np.asarray(mesh.triangles)
        if len(triangles):
            finish.mesh_view(args.out, vertices, triangles, xyz, intensity, source,
                             header['centre'])
    log('Ready', 0.99)
    return {'points': header['total'], 'shown': header['shown']}


def main(argv=None):
    p = argparse.ArgumentParser(prog='viewdata.py', description=__doc__.split('\n\n')[0])
    sub = p.add_subparsers(dest='step', required=True)
    b = sub.add_parser('build', help="make a saved scan's view files")
    b.add_argument('cloud')
    b.add_argument('out')
    b.add_argument('--walls', help='its walls mesh (PLY)')
    b.add_argument('--label', action='append', help='source scan names, in order')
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
        done = run_build(args, log)
    except (cloudio.CloudError, OSError) as e:
        print(json.dumps({'error': str(e)}) if args.json else f'Error: {e}', flush=True)
        return 1
    if args.json:
        print(json.dumps({'done': done}), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
