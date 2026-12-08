"""Finishing a merged map: trimming stray points, and making walls (a surface mesh).

trim() finds the strays: isolated points (dust, mist, ghost points trailing off edges) and
small clumps floating free of the main map (a person walking past, a reflection).

walls() makes a triangle mesh of the surfaces with screened Poisson reconstruction. Poisson
needs every point's normal to face the same way, here out of the rock into the open space, so
each normal is turned by a free-space test (orient()). The mesh is then cut back to where there
are points, so it doesn't invent walls across openings and unscanned gaps.

The interface runs each step as a subprocess (so it can be cancelled):
    finish.py trim  MAP OUT_DIR --strength normal --base-view VIEW_DIR --json
    finish.py walls MAP OUT_DIR --detail normal --base-view VIEW_DIR --json
    finish.py save  MAP DEST_DIR --name NAME [--walls walls.ply] [--report report.json]
                    [--markers markers.json [--photos PHOTO_DIR]] --json

A map's path (where the scanner went) and its points' times (track.py) go along with the points:
a trim keeps the times of the points it keeps, and a save levels the path with the map.
"""

import argparse
import csv
import json
import os
import shutil
import signal
import sys

import numpy as np

import cloudio
import track
import viewdata

STRENGTHS = ('light', 'normal', 'strong')
DETAILS = ('coarse', 'normal', 'fine')

# Trim settings. A point is a stray if it has
#   fewer than far_n other points within far_r m (at least 3 point spacings): alone in the air,
#   or a typical distance to its NEIGHBOURS nearest points `ratio` times theirs: it floats just off
#     a surface they lie on. Relative, so a sparse but real surface (a floor far from the lidar)
#     stays, as its points are as far apart as their neighbours are.
# A clump is a piece of the map holding under `clump` of the points; the biggest piece always
# stays. Pieces join where points are within about `link` m, but (with `core` set) only through
# points with at least `core` others that close, as in DBSCAN: a thin trail of ghost points can't
# tie a floating clump to a wall. Points short of that follow a piece within `link`, or form their
# own. Calibrated on synthetic caves with dust, floating blobs and edge streaks, and on the
# 2026-12-05 bench maps. On the bench maps light removes 0-0.03% of the points, normal
# 0.15-0.55% and strong 0.6-2%. On synthetic caves normal removes 75-85% of the dust in the air,
# about 60% of edge streaks and every clump more than 0.75 m clear of the walls, and no wall
# points; strong removes 90%+, 85%+ and every clump more than 0.3 m clear.
TRIM = {
    'light':  dict(far_r=0.5, far_n=2, ratio=None, link=0.5, core=None, clump=0.002),
    'normal': dict(far_r=0.3, far_n=2, ratio=3.0, link=0.3, core=4, clump=0.005),
    'strong': dict(far_r=0.2, far_n=3, ratio=2.0, link=0.2, core=4, clump=0.02),
}
NEIGHBOURS = 8
TEST_CELL = 0.02               # metres; the merge's default output spacing

WALL_SPACING = {'coarse': 0.10, 'normal': 0.05, 'fine': 0.03}  # metres between wall points
MAX_WALL_POINTS = 800_000      # coarser spacing past this, to bound time and memory
MAX_DEPTH = 11                 # Poisson octree depth
KEEP_WITHIN = 2.0              # mesh vertices further than this many spacings from a point go
MIN_PIECE = 0.002              # mesh pieces with fewer triangles than this share go
TRIANGLES_PER_CELL = 2.5       # decimate to about this many per spacing-sized square of wall
MAX_TRIANGLES = 3_000_000      # for the browser
PROBE = 2.5                    # orient(): how far out (cells) to test each side of a surface
REACH = 20.0                   # orient(): metres a ray looks for a wall


def _quiet(msg, progress=None):
    pass


def _o3d():
    import open3d as o3d
    o3d.utility.set_verbosity_level(o3d.utility.VerbosityLevel.Error)
    return o3d


def _cloud(points):
    o3d = _o3d()
    return o3d.geometry.PointCloud(o3d.utility.Vector3dVector(np.asarray(points, np.float64)))


_knn = cloudio.knn


def _neighbour_counts(points, radius, most):
    """For each point, how many points (itself included) lie within radius, counting up to most."""
    o3d = _o3d()
    t = o3d.core.Tensor(np.asarray(points, np.float32))
    nns = o3d.core.nns.NearestNeighborSearch(t)
    nns.hybrid_index(radius)
    out = np.empty(len(points), np.int64)
    for i in range(0, len(points), 500_000):
        _, _, counts = nns.hybrid_search(t[i:i + 500_000], radius, most)
        out[i:i + 500_000] = counts.numpy()
    return out


def _cubes(xyz, size):
    """(index of the first point in each occupied cube of side size, each point's cube number)."""
    c = np.floor(xyz / size).astype(np.int64)
    c -= c.min(0)
    span = c.max(0) + 1
    keys = (c[:, 0] * span[1] + c[:, 1]) * span[2] + c[:, 2]
    _, first, cube = np.unique(keys, return_index=True, return_inverse=True)
    return first, cube.reshape(-1)


# ---------------------------------------------------------------- connected pieces

# Half of the 26 neighbours of a cell; with the other half implied, every touching pair once.
_HALF = [(x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1) if (x, y, z) > (0, 0, 0)]


def _roots(a, b, n):
    """Union-find over n nodes joined by edges a-b: each node's root (the piece's smallest node)."""
    parent = np.arange(n)
    while len(a):
        ra, rb = parent[a], parent[b]
        apart = ra != rb
        if not apart.any():
            break
        # An edge whose ends share a root keeps sharing it, so it can be dropped.
        a, b, ra, rb = a[apart], b[apart], ra[apart], rb[apart]
        np.minimum.at(parent, np.maximum(ra, rb), np.minimum(ra, rb))
        while True:  # point every node straight at its root
            grand = parent[parent]
            if np.array_equal(grand, parent):
                break
            parent = grand
    return parent


def pieces(xyz, cell):
    """Label of the connected piece each point is in (points join when their cells touch)."""
    c = np.floor(xyz / cell).astype(np.int64)
    c -= c.min(0) - 1          # a margin of one cell, so a neighbour's key never wraps
    dims = c.max(0) + 2
    keys = (c[:, 0] * dims[1] + c[:, 1]) * dims[2] + c[:, 2]
    occupied, inverse = np.unique(keys, return_inverse=True)
    a, b = [], []
    for dx, dy, dz in _HALF:
        k = occupied + (dx * dims[1] + dy) * dims[2] + dz
        j = np.minimum(np.searchsorted(occupied, k), len(occupied) - 1)
        hit = occupied[j] == k
        a.append(np.nonzero(hit)[0])
        b.append(j[hit])
    return _roots(np.concatenate(a), np.concatenate(b), len(occupied))[inverse.reshape(-1)]


def _small(label, weight, share):
    """Per label: holding under `share` of the weight, and not the biggest."""
    counts = np.bincount(label, weights=weight)
    small = counts < share * weight.sum()
    small[counts.argmax()] = False
    return small, counts


def clumps(points, weight, link, core, share):
    """Which points are in floating clumps: pieces holding under `share` of the points (each
    point standing for `weight` of them), joined where points are about `link` apart.

    With `core`, dense pieces join only through points with at least `core` others within link
    (as in DBSCAN), so a thin trail of ghost points can't tie a floating clump to a wall. Sparse
    points go with a dense piece within link, or else are judged by plain joining, so a sparse
    but real surface hanging off the map (a far wall) stays."""
    plain = pieces(points, link / 2)
    small_plain, _ = _small(plain, weight, share)
    if not core or len(points) <= core:
        return small_plain[plain]
    is_core = _neighbour_counts(points, link, core + 1) > core
    ci, others = np.nonzero(is_core)[0], np.nonzero(~is_core)[0]
    out = small_plain[plain]
    if len(ci) == 0:
        return out
    dense = pieces(points[ci], link / 2)
    owner = np.full(len(others), -1)
    if len(others):
        near, d2 = _knn(points[ci], points[others], 1)
        attach = np.sqrt(d2[:, 0]) <= link
        owner[attach] = dense[near[attach, 0]]
    label = np.concatenate([dense, owner[owner >= 0]])
    w = np.concatenate([weight[ci], weight[others[owner >= 0]]])
    small_dense, _ = _small(label, w, share)
    out[ci] = small_dense[dense]
    out[others[owner >= 0]] = small_dense[owner[owner >= 0]]
    return out


# ---------------------------------------------------------------- trimming

def trim(xyz, strength='normal', log=_quiet):
    """Which points to keep (bool mask), and counts of what goes, for the given strength."""
    if strength not in TRIM:
        raise ValueError(f'strength must be one of {", ".join(STRENGTHS)}')
    p = TRIM[strength]
    n = len(xyz)
    keep = np.ones(n, bool)
    info = {'strength': strength, 'points': n, 'alone': 0, 'off_surface': 0, 'clumps': 0,
            'clump_points': 0}
    if n <= NEIGHBOURS:
        info['kept'] = n
        return keep, info
    # The tests run on one point per TEST_CELL cube, and every point goes with its cube: raw
    # lidar maps bunch points along scan lines, which would make neighbour distances meaningless.
    first, cube = _cubes(xyz, TEST_CELL)
    rep = xyz[first]
    far_r = max(p['far_r'], 3 * viewdata.spacing(rep))
    log('Measuring how far apart the points are', 0.1)
    stray = np.zeros(len(rep), bool)
    if len(rep) > NEIGHBOURS:
        nbr, d2 = _knn(rep, rep, NEIGHBOURS + 1)   # the first is the point itself
        dist = np.sqrt(np.maximum(d2[:, 1:], 0))
        alone = dist[:, p['far_n'] - 1] > far_r
        stray |= alone
        if p['ratio']:
            typical = dist.mean(1)
            theirs = np.median(typical[nbr[:, 1:]], axis=1)
            off = (typical > p['ratio'] * np.maximum(theirs, 1e-6)) & ~alone
            stray |= off
            info['off_surface'] = int(np.count_nonzero(off[cube]))
        info['alone'] = int(np.count_nonzero(alone[cube]))
        del nbr, d2, dist

    log(f'Looking for floating clumps (more than {p["link"] * 100:.0f} cm from the rest)', 0.6)
    idx = np.nonzero(~stray)[0]
    if len(idx):
        weight = np.bincount(cube, minlength=len(rep))[idx]   # points each one stands for
        clump = clumps(rep[idx], weight, p['link'], p['core'], p['clump'])
        stray[idx[clump]] = True
        if clump.any():
            info['clumps'] = int(len(np.unique(pieces(rep[idx[clump]], p['link'] / 2))))
        info['clump_points'] = int(weight[clump].sum())
    keep &= ~stray[cube]
    info['kept'] = int(keep.sum())
    return keep, info


# ---------------------------------------------------------------- walls

def _rotations():
    """Frames to cast axis-aligned rays in: 4 frames x 6 directions = 24 ray directions."""
    out = [np.eye(3)]
    for seed in (1, 2, 3):
        q = np.random.default_rng(seed).normal(size=4)
        w, x, y, z = q / np.linalg.norm(q)
        out.append(np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                             [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                             [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]))
    return out


def openness(walls, probes, cell, reach=REACH):
    """For each probe, how many of 24 rays hit a wall cell within reach (0-24). High in the open
    space a map was made from (walls all round), low out in the rock behind a wall."""
    hits = np.zeros(len(probes), np.int64)
    span = int(np.ceil(reach / cell))
    for R in _rotations():
        w = walls @ R.T
        q = probes @ R.T
        lo = np.minimum(w.min(0), q.min(0)) - cell
        cw = np.floor((w - lo) / cell).astype(np.int64)
        cq = np.floor((q - lo) / cell).astype(np.int64)
        dims = np.maximum(cw.max(0), cq.max(0)) + 1
        for axis in range(3):
            b, c = [i for i in range(3) if i != axis]
            # Cells keyed so those on one line along `axis` sort together, in order along it.
            occ = np.unique((cw[:, b] * dims[c] + cw[:, c]) * dims[axis] + cw[:, axis])
            line = cq[:, b] * dims[c] + cq[:, c]
            key = line * dims[axis] + cq[:, axis]
            j = np.searchsorted(occ, key, side='right')          # next wall cell going +axis
            jj = np.minimum(j, len(occ) - 1)
            hits += (j < len(occ)) & (occ[jj] // dims[axis] == line) & (occ[jj] - key <= span)
            j = np.searchsorted(occ, key, side='left') - 1       # next wall cell going -axis
            jj = np.maximum(j, 0)
            hits += (j >= 0) & (occ[jj] // dims[axis] == line) & (key - occ[jj] <= span)
    return hits


def orient(points, normals, spacing, log=_quiet):
    """Flip normals to face the open space: test both sides of each point with openness(), then
    let points the test can't decide (or got wrong) follow their neighbours."""
    cell = max(2 * spacing, 0.08)
    d = PROBE * cell
    plus = openness(points, points + d * normals, cell)
    minus = openness(points, points - d * normals, cell)
    vote = (plus - minus).astype(np.float64)
    decided = np.count_nonzero(vote) / max(len(vote), 1)
    log(f'  free-space test decided {decided:.0%} of the normals', None)

    k = min(12, len(points))
    nbr, _ = _knn(points, points, k)
    sign = np.where(vote < 0, -1.0, 1.0)
    weight = np.abs(vote) / 24.0
    # Agreement between each point's normal and its neighbours': +1 same way, -1 opposite.
    align = np.sign(np.einsum('ij,ikj->ik', normals, normals[nbr]))
    for _ in range(40):
        field = weight * sign + np.sum((weight * sign)[nbr] * align, axis=1)
        new = np.where(field > 0, 1.0, np.where(field < 0, -1.0, sign))
        # Points settled by their neighbours pass a little of that on.
        weight = np.maximum(weight, 0.05 * (field != 0))
        if np.array_equal(new, sign):
            break
        sign = new
    return normals * sign[:, None], decided


def walls(xyz, detail='normal', log=_quiet):
    """A triangle mesh of the surfaces: (vertices (V, 3), triangles (T, 3) int32, info)."""
    if detail not in WALL_SPACING:
        raise ValueError(f'detail must be one of {", ".join(DETAILS)}')
    o3d = _o3d()
    w = WALL_SPACING[detail]
    full = _cloud(xyz)
    down = full.voxel_down_sample(w)
    while len(down.points) > MAX_WALL_POINTS:
        w *= 1.25
        down = full.voxel_down_sample(w)
    pts = np.asarray(down.points)
    if len(pts) < 100:
        raise ValueError('Too few points to make walls from')
    # Where the map is sparser than asked for, work at its own spacing, or the cut-back below
    # would leave holes between the points.
    _, d2 = _knn(pts, pts, 2)
    w = max(w, float(np.median(np.sqrt(d2[:, 1]))))
    log(f'Working from {len(pts):,} points about {w * 100:.0f} cm apart', 0.05)

    down.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=3 * w, max_nn=30))
    log('Working out which side of each surface is open space', 0.15)
    normals, decided = orient(pts, np.asarray(down.normals), w, log)
    down.normals = o3d.utility.Vector3dVector(normals)

    extent = float((pts.max(0) - pts.min(0)).max())
    depth = int(np.clip(np.ceil(np.log2(extent * 1.1 / w)), 6, MAX_DEPTH))
    log(f'Building the surface (octree depth {depth})', 0.35)
    mesh, _ = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
        down, depth=depth, scale=1.1, linear_fit=False)

    log('Cutting it back to where there are points', 0.8)
    v = np.asarray(mesh.vertices)
    _, d2 = _knn(pts, v, 1)
    mesh.remove_vertices_by_mask(np.sqrt(d2[:, 0]) > KEEP_WITHIN * w)
    if len(mesh.triangles):
        piece, counts, _ = mesh.cluster_connected_triangles()
        piece, counts = np.asarray(piece), np.asarray(counts)
        mesh.remove_triangles_by_mask((counts < MIN_PIECE * len(piece))[piece])
    mesh.remove_unreferenced_vertices()
    mesh.remove_degenerate_triangles()
    # Poisson's octree is finer than the points in places; thin the mesh to suit their spacing.
    target = int(min(TRIANGLES_PER_CELL * mesh.get_surface_area() / w ** 2, MAX_TRIANGLES))
    if len(mesh.triangles) > 1.2 * target > 0:
        log(f'Simplifying {len(mesh.triangles):,} triangles to about {target:,}', 0.9)
        mesh = mesh.simplify_quadric_decimation(target)
        mesh.remove_unreferenced_vertices()
        mesh.remove_degenerate_triangles()
    vertices = np.asarray(mesh.vertices).copy()
    triangles = np.asarray(mesh.triangles).astype(np.int32)
    if len(triangles) == 0:
        raise ValueError("Couldn't make any walls from these points")
    return vertices, triangles, {'detail': detail, 'spacing_m': round(w, 3), 'depth': depth,
                                 'points_used': int(len(pts)), 'vertices': int(len(vertices)),
                                 'triangles': int(len(triangles)),
                                 'oriented_by_test': round(float(decided), 3)}


# ---------------------------------------------------------------- files

MAX_REMOVED_SHOWN = 1_000_000


class FinishError(Exception):
    """A step that can't be done, explained for the user."""


def _mesh(vertices, triangles):
    """An Open3D mesh with normals, coloured by height like merged.ply."""
    o3d = _o3d()
    mesh = o3d.geometry.TriangleMesh(o3d.utility.Vector3dVector(vertices),
                                     o3d.utility.Vector3iVector(triangles))
    mesh.compute_vertex_normals()
    mesh.vertex_colors = o3d.utility.Vector3dVector(
        cloudio.height_colours(vertices[:, 2]).astype(np.float64) / 255)
    return mesh


def write_mesh(path, vertices, triangles):
    o3d = _o3d()
    if not o3d.io.write_triangle_mesh(path, _mesh(vertices, triangles), write_ascii=False,
                                      write_vertex_normals=True, write_vertex_colors=True):
        raise FinishError(f"Couldn't write {path}")


def mesh_view(directory, vertices, triangles, xyz, intensity, source, centre):
    """mesh.json and mesh.bin for the explorer: float32 vertex positions (relative to centre),
    uint32 triangle corners, then uint8 intensity and source per vertex (its nearest point's)."""
    near = _knn(xyz, vertices, 1)[0][:, 0]
    inten = (viewdata.scale_intensity(intensity[near], intensity) if intensity is not None
             else np.zeros(len(vertices), np.uint8))
    if len(inten) == 0:
        inten = np.zeros(len(vertices), np.uint8)
    src = source[near] if source is not None else np.zeros(len(vertices), np.uint8)
    pos = (vertices - np.asarray(centre)).astype('<f4')
    with open(os.path.join(directory, 'mesh.bin'), 'wb') as f:
        f.write(pos.tobytes())
        f.write(triangles.astype('<u4').tobytes())
        f.write(inten.astype(np.uint8).tobytes())
        f.write(src.astype(np.uint8).tobytes())
    with open(os.path.join(directory, 'mesh.json'), 'w') as f:
        json.dump({'vertices': int(len(vertices)), 'triangles': int(len(triangles)),
                   'centre': list(map(float, centre))}, f)


def _read(path, log=_quiet):
    """(xyz, intensity, source, times, route): the points, and where the scanner went (track.py)
    and when it scanned each point, or None, None."""
    try:
        xyz, intensity, source, times = cloudio.read_cloud(path, with_source=True, with_time=True)
    except cloudio.CloudError as e:
        raise FinishError(str(e)) from e
    route = track.read(path, log) if times is not None else None
    return xyz, intensity, source, (times if route else None), (route or None)


def _base_view(directory):
    with open(os.path.join(directory, 'view.json')) as f:
        return json.load(f)


def run_trim(args, log):
    xyz, intensity, source, times, route = _read(args.map, log)
    log(f'Read {len(xyz):,} points', 0.05)
    keep, info = trim(xyz, args.strength, log)
    if info['kept'] < 100:
        raise FinishError('Trimming would leave almost nothing; try a lighter setting.')
    os.makedirs(args.out, exist_ok=True)
    log('Writing the trimmed map', 0.85)
    n = len(xyz)
    inten = intensity if intensity is not None else np.zeros(n, np.float32)
    src = source if source is not None else np.zeros(n, np.uint8)
    kept_times = None if times is None else times[keep]
    points = os.path.join(args.out, 'points.pcd')
    cloudio.write_pcd(points, xyz[keep], inten[keep], src[keep], kept_times)
    if route:
        track.write(points, route)
    base = _base_view(args.base_view)
    viewdata.write(args.out, xyz[keep], inten[keep], src[keep], base['labels'],
                   centre=base['centre'], log=lambda m, p=None: log(m, 0.9), time=kept_times,
                   path=route)
    gone = xyz[~keep]
    if len(gone) > MAX_REMOVED_SHOWN:
        gone = gone[np.random.default_rng(0).choice(len(gone), MAX_REMOVED_SHOWN, False)]
    with open(os.path.join(args.out, 'removed.bin'), 'wb') as f:
        f.write((gone - np.asarray(base['centre'])).astype('<f4').tobytes())
    info['removed'] = int(n - info['kept'])
    info['removed_shown'] = int(len(gone))
    with open(os.path.join(args.out, 'stage.json'), 'w') as f:
        json.dump(info, f)
    gone_pct = info['removed'] / n
    log(f'Removed {info["removed"]:,} points ({gone_pct:.2%}): {info["alone"]:,} alone, '
        f'{info["off_surface"]:,} just off surfaces, {info["clump_points"]:,} in '
        f'{info["clumps"]} floating clumps', 0.98)
    return info


def run_walls(args, log):
    xyz, intensity, source, _, _ = _read(args.map)
    log(f'Read {len(xyz):,} points', 0.03)
    try:
        vertices, triangles, info = walls(xyz, args.detail, log)
    except ValueError as e:
        raise FinishError(str(e)) from e
    os.makedirs(args.out, exist_ok=True)
    log('Writing the walls', 0.93)
    write_mesh(os.path.join(args.out, 'walls.ply'), vertices, triangles)
    mesh_view(args.out, vertices, triangles, xyz, intensity, source,
              _base_view(args.base_view)['centre'])
    with open(os.path.join(args.out, 'walls.json'), 'w') as f:
        json.dump(info, f)
    log(f'Walls: {info["triangles"]:,} triangles, {info["spacing_m"] * 100:.0f} cm detail', 0.98)
    return info


def level_rotation(up):
    """The smallest rotation taking `up` to +z, which keeps the heading as near as it can (the
    viewer's coords.levelRotation does the same)."""
    u = np.asarray(up, np.float64)
    u = u / np.linalg.norm(u)
    v = np.cross(u, [0.0, 0.0, 1.0])
    s, c = np.linalg.norm(v), u[2]
    if s < 1e-12:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    k = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + k + k @ k * ((1 - c) / s ** 2)


def run_save(args, log):
    dest = os.path.abspath(args.dest)
    if os.path.exists(dest) and (not os.path.isdir(dest) or os.listdir(dest)):
        raise FinishError(f'{dest} already exists; choose another name.')
    xyz, intensity, source, times, route = _read(args.map, log)
    n = len(xyz)
    inten = intensity if intensity is not None else np.zeros(n, np.float32)
    src = source if source is not None else np.zeros(n, np.uint8)
    # Levelled: everything turned about the map's origin (the start), so up is +z.
    rot = None
    if args.up:
        up = [float(v) for v in args.up.split(',')]
        rot = level_rotation(up)
        xyz = xyz @ rot.T
        if route:
            route = route.moved(rot)
    markers = []
    if args.markers:
        with open(args.markers) as f:
            markers = json.load(f)
        for m in markers:
            m['p'] = (rot @ np.asarray(m['p']) if rot is not None else np.asarray(m['p'])).round(4).tolist()
    # The markers' photos, copied into the scan's photos/ folder.
    photos = sorted({p for m in markers for p in m.get('photos') or []})
    for p in photos:
        if os.path.basename(p) != p or not args.photos or not os.path.isfile(
                os.path.join(args.photos, p)):
            raise FinishError(f"A marker's photo, {p}, isn't in --photos.")
    os.makedirs(dest, exist_ok=True)
    try:
        files = []
        log(f'Writing {n:,} points', 0.2)
        for ext, writer in (('.pcd', cloudio.write_pcd), ('.ply', cloudio.write_ply)):
            writer(os.path.join(dest, args.name + ext), xyz, inten, src, times)
            files.append(args.name + ext)
        if route:
            files.append(track.write(os.path.join(dest, args.name + '.pcd'), route))
        if args.walls:
            log('Writing the walls', 0.6)
            ply = os.path.join(dest, args.name + '_walls.ply')
            mesh = _o3d().io.read_triangle_mesh(args.walls)
            vertices = np.asarray(mesh.vertices)
            triangles = np.asarray(mesh.triangles)
            if rot is None:
                shutil.copyfile(args.walls, ply)
            else:
                vertices = vertices @ rot.T
                write_mesh(ply, vertices, triangles)  # height colours along the new up
            files.append(args.name + '_walls.ply')
            write_obj(os.path.join(dest, args.name + '_walls.obj'), vertices, triangles)
            files.append(args.name + '_walls.obj')
        if markers:
            with open(os.path.join(dest, 'markers.json'), 'w') as f:
                json.dump({'levelled': rot is not None, 'markers': markers}, f, indent=2)
            with open(os.path.join(dest, 'markers.csv'), 'w', newline='') as f:
                w = csv.writer(f)
                # A photos column (each photo's file, by ; ) only when there are photos.
                w.writerow(['name', 'x', 'y', 'z', 'note'] + (['photos'] if photos else []))
                for m in markers:
                    w.writerow([m['name'], *m['p'], m.get('note', '')] + (
                        [';'.join(f'photos/{p}' for p in m.get('photos') or [])] if photos else []))
            files += ['markers.json', 'markers.csv']
        if photos:
            log(f"Copying the markers' {len(photos)} photo{'s' * (len(photos) > 1)}", 0.9)
            os.makedirs(os.path.join(dest, 'photos'))
            for p in photos:
                shutil.copyfile(os.path.join(args.photos, p), os.path.join(dest, 'photos', p))
            files += [f'photos/{p}' for p in photos]
        report = {}
        if args.report:
            with open(args.report) as f:
                report = json.load(f)
        report['levelled'] = None if rot is None else {
            'from': args.up_from, 'up_in_map': up, 'rotation': rot.round(9).tolist()}
        report['markers'] = markers
        report['files'] = files + ['report.json']
        with open(os.path.join(dest, 'report.json'), 'w') as f:
            json.dump(report, f, indent=2)
    except BaseException:
        shutil.rmtree(dest, ignore_errors=True)
        raise
    log(f'Saved {dest}', 0.99)
    return {'dir': dest, 'files': report['files']}


def write_obj(path, vertices, triangles):
    """Wavefront OBJ, the mesh format most 3D programs open: vertices with height colours (the
    common `v x y z r g b` extension), normals, and faces."""
    mesh = _mesh(vertices, triangles)
    normals = np.asarray(mesh.vertex_normals)
    rgb = np.asarray(mesh.vertex_colors)
    with open(path, 'w') as f:
        f.write('# walls made by cave-mapping map_merge\n')
        np.savetxt(f, np.hstack([vertices, rgb]), fmt='v %.4f %.4f %.4f %.3f %.3f %.3f')
        np.savetxt(f, normals, fmt='vn %.4f %.4f %.4f')
        t = triangles.astype(np.int64) + 1
        np.savetxt(f, np.hstack([t[:, :1], t[:, :1], t[:, 1:2], t[:, 1:2], t[:, 2:], t[:, 2:]]),
                   fmt='f %d//%d %d//%d %d//%d')


def _parser():
    p = argparse.ArgumentParser(prog='finish.py', description=__doc__.split('\n\n')[0])
    sub = p.add_subparsers(dest='step', required=True)
    t = sub.add_parser('trim', help='remove stray points')
    t.add_argument('map')
    t.add_argument('out')
    t.add_argument('--strength', choices=STRENGTHS, default='normal')
    t.add_argument('--base-view', required=True)
    w = sub.add_parser('walls', help='make a surface mesh')
    w.add_argument('map')
    w.add_argument('out')
    w.add_argument('--detail', choices=DETAILS, default='normal')
    w.add_argument('--base-view', required=True)
    s = sub.add_parser('save', help='save the final scan')
    s.add_argument('map')
    s.add_argument('dest')
    s.add_argument('--name', required=True)
    s.add_argument('--walls')
    s.add_argument('--report')
    s.add_argument('--up', metavar='X,Y,Z', help='level the saved files: this way is up')
    s.add_argument('--up-from', default='points', help='where up came from, for the report')
    s.add_argument('--markers', metavar='JSON',
                   help='markers to save: [{name, note, p, photos: [file name]}]')
    s.add_argument('--photos', metavar='DIR', help="the folder the markers' photos are in")
    for q in (t, w, s):
        q.add_argument('--json', action='store_true', help='progress as JSON lines')
    return p


def main(argv=None):
    args = _parser().parse_args(argv)
    if args.json:
        def log(msg, progress=None):
            event = {} if msg is None else {'log': msg}
            if progress is not None:
                event['progress'] = round(progress, 3)
            print(json.dumps(event), flush=True)
    else:
        def log(msg, progress=None):
            if msg is not None:
                print(msg, flush=True)
    step = {'trim': run_trim, 'walls': run_walls, 'save': run_save}[args.step]
    # Cancelling sends SIGTERM: exit through the clean-up, so a half-written save is removed.
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit(143))
    try:
        done = step(args, log)
    except FinishError as e:
        if args.json:
            print(json.dumps({'error': str(e)}), flush=True)
        else:
            print(f'Error: {e}', file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({'done': done}), flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
