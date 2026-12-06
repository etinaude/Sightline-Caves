"""Tests for publishing: publish.py's two copies of a scan, and the server routes that make and
serve them without writing in out_root.
Run: scripts/test_map_merge.sh -k publish"""

import argparse
import gzip
import io
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request

import numpy as np
import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import cloudio  # noqa: E402
import finish  # noqa: E402
import library  # noqa: E402
import publish  # noqa: E402
import server  # noqa: E402
from test_library import listing, scans, site  # noqa: E402,F401 (fixtures)


def tunnel(n, seed=0, offset=(1000.0, 2000.0, 300.0), scans=3):
    """n points on the wall of a rough 30 m tunnel, far from the origin like a real map, with
    fractional intensities and the scan each came from."""
    rng = np.random.default_rng(seed)
    s, theta = rng.uniform(0, 30, n), rng.uniform(0, 2 * np.pi, n)
    r = 2 + 0.2 * np.sin(3 * theta) * np.cos(s) + rng.normal(scale=0.005, size=n)
    xyz = np.column_stack([s, r * np.cos(theta), r * np.sin(theta)]) + offset
    intensity = rng.uniform(0, 154, n).astype(np.float32)
    source = np.minimum(s // (30 / scans), scans - 1).astype(np.uint8)
    return xyz, intensity, source


def prepare(tmp_path, xyz, intensity, source, labels=None, walls=None, percent=3, name='cave'):
    """publish.py prepare on a PCD of these points; (out folder, the points as read back)."""
    cloud = str(tmp_path / 'in.pcd')
    cloudio.write_pcd(cloud, xyz, intensity, source)
    out = str(tmp_path / 'out')
    args = argparse.Namespace(cloud=cloud, out=out, walls=walls, label=labels, percent=percent,
                              name=name)
    publish.run_prepare(args, lambda msg, progress=None: None)
    return out, cloudio.read_cloud(cloud, with_source=True)


def read_small(path):
    """small.laz, checked to be the small copy's format: (las, xyz)."""
    import laspy
    las = laspy.read(path)
    assert str(las.header.version) == '1.4' and las.header.point_format.id == 6
    assert np.all(las.header.scales == 0.001)
    assert list(las.point_format.extra_dimension_names) == []  # no intensity_f
    return las, np.column_stack([las.x, las.y, las.z])


def test_raw_laz_keeps_every_point(tmp_path):
    import laspy
    xyz, intensity, source = tunnel(20_000)
    out, (xyz, intensity, source) = prepare(tmp_path, xyz, intensity, source,
                                            labels=['a', 'b', 'c'], name='Big room')
    las = laspy.read(os.path.join(out, 'raw.laz'))
    assert str(las.header.version) == '1.4' and las.header.point_format.id == 6
    assert las.header.point_count == len(xyz)
    assert np.all(las.header.scales == 0.0001)
    assert np.all(las.header.offsets <= xyz.min(0)) and np.all(las.header.offsets > xyz.min(0) - 1)
    got = np.column_stack([las.x, las.y, las.z])
    assert np.abs(got - xyz).max() < 1e-4  # 0.1 mm
    assert np.array_equal(np.asarray(las.point_source_id), source)
    assert np.array_equal(np.asarray(las.intensity_f), intensity)  # exactly
    assert np.array_equal(np.asarray(las.intensity), np.round(intensity).astype(np.uint16))
    vlr = next(v for v in las.header.vlrs if v.user_id == 'cave-mapping' and v.record_id == 1)
    assert json.loads(vlr.record_data.decode('utf-8')) == {'name': 'Big room',
                                                           'labels': ['a', 'b', 'c']}


def test_raw_laz_without_intensity_or_source(tmp_path):
    import laspy
    xyz = tunnel(2000)[0]
    cloud = str(tmp_path / 'plain.ply')
    o3d = cloudio.o3d()
    o3d.io.write_point_cloud(cloud, o3d.geometry.PointCloud(o3d.utility.Vector3dVector(xyz)))
    args = argparse.Namespace(cloud=cloud, out=str(tmp_path / 'out'), walls=None, label=None,
                              percent=3, name=None)
    publish.run_prepare(args, lambda msg, progress=None: None)
    las = laspy.read(str(tmp_path / 'out' / 'raw.laz'))
    assert np.all(np.asarray(las.point_source_id) == 0) and np.all(np.asarray(las.intensity) == 0)
    vlr = next(v for v in las.header.vlrs if v.user_id == 'cave-mapping')
    assert json.loads(vlr.record_data) == {'name': 'plain', 'labels': ['plain.ply']}
    small, small_xyz = read_small(str(tmp_path / 'out' / 'small.laz'))
    assert len(small_xyz) == 2000 and np.abs(small_xyz - xyz).max() < 0.0006
    assert np.all(np.asarray(small.point_source_id) == 0)
    assert np.all(np.asarray(small.intensity) == 0)


@pytest.mark.parametrize('n, percent, target', [
    (100_000, 3, 100_000), (149_999, 1, 149_999), (1_000_000, 3, 150_000),
    (10_000_000, 3, 300_000), (10_000_000, 10, 1_000_000), (100_000_000, 3, 2_000_000)])
def test_small_target(n, percent, target):
    assert publish.target_count(n, percent) == target


@pytest.mark.parametrize('n, target', [(5000, 6000), (60_000, 20_000), (200_000, 150_000),
                                       (300_000, 4000)])  # the last thins a random 80 000 first
def test_thinning_lands_near_the_target(n, target):
    xyz = tunnel(n, seed=n)[0]
    keep = publish.thin_to(xyz, target)
    if n <= target:
        assert len(keep) == n
    else:
        assert abs(len(keep) - target) <= 0.1 * target
    assert np.all(np.diff(keep) > 0) and keep[-1] < n  # each point once, in order


def test_small_copy_is_real_points_and_the_view_matches(tmp_path, monkeypatch):
    monkeypatch.setattr(publish, 'SMALL_MIN', 3000)  # so 60 000 points are thinned
    xyz, intensity, source = tunnel(60_000)
    out, (xyz, intensity, source) = prepare(tmp_path, xyz, intensity, source, percent=10,
                                            labels=['a', 'b', 'c'], name='Big room')
    small, small_xyz = read_small(os.path.join(out, 'small.laz'))
    n = len(small_xyz)
    assert abs(n - 6000) <= 600
    # Real points, each once, in 1 mm steps, with their rounded intensity and their scan.
    near, d2 = cloudio.knn(xyz, small_xyz, 1)
    near = near[:, 0]
    assert np.sqrt(d2.max()) < 0.0009 and len(np.unique(near)) == n
    assert np.all(np.diff(near) > 0)  # in the cloud's order
    assert np.array_equal(np.asarray(small.intensity), np.round(intensity[near]).astype(np.uint16))
    assert np.array_equal(np.asarray(small.point_source_id), source[near])
    assert np.all(small.header.offsets <= small_xyz.min(0))
    vlr = next(v for v in small.header.vlrs if v.user_id == 'cave-mapping' and v.record_id == 1)
    assert json.loads(vlr.record_data) == {'name': 'Big room', 'labels': ['a', 'b', 'c']}
    view = json.load(open(os.path.join(out, 'view.json')))
    assert view['total'] == 60_000 and view['shown'] == n
    assert view['labels'] == ['a', 'b', 'c'] and view['fit'] is not None
    data = gzip.decompress(open(os.path.join(out, 'view.bin.gz'), 'rb').read())
    assert len(data) == view['shown'] * 15  # xyz, intensity, source and fit bytes
    pos = np.frombuffer(data, '<f4', view['shown'] * 3).reshape(-1, 3) + view['centre']
    assert np.abs(pos - small_xyz).max() < 1e-3
    assert np.array_equal(np.frombuffer(data, np.uint8, n, n * 13), source[near])


def test_small_copy_is_a_third_of_a_ply(tmp_path, monkeypatch):
    """About 5 bytes a point, where the float PLY it replaced took 17."""
    monkeypatch.setattr(publish, 'SMALL_MIN', 3000)
    out = prepare(tmp_path, *tunnel(100_000), percent=10)[0]
    manifest = json.load(open(os.path.join(out, 'manifest.json')))
    per_point = manifest['files']['small']['size'] / manifest['smallPoints']
    assert per_point < 17 / 2, per_point


def test_walls_are_decimated_to_the_cap(tmp_path, monkeypatch):
    o3d = cloudio.o3d()
    sphere = o3d.geometry.TriangleMesh.create_sphere(radius=2, resolution=40)
    sphere.translate([1015.0, 2000.0, 300.0])
    walls = str(tmp_path / 'walls.ply')
    finish.write_mesh(walls, np.asarray(sphere.vertices), np.asarray(sphere.triangles))
    assert len(sphere.triangles) > 3000
    monkeypatch.setattr(publish, 'MESH_MAX', 1000)
    out = prepare(tmp_path, *tunnel(5000), walls=walls)[0]
    mesh = json.load(open(os.path.join(out, 'mesh.json')))
    assert 500 < mesh['triangles'] <= 1000
    data = gzip.decompress(open(os.path.join(out, 'mesh.bin.gz'), 'rb').read())
    assert len(data) == mesh['vertices'] * 14 + mesh['triangles'] * 12
    assert not os.path.exists(os.path.join(out, 'mesh.bin'))
    # Under the cap, the walls are kept as they are.
    monkeypatch.setattr(publish, 'MESH_MAX', 400_000)
    os.rename(out, str(tmp_path / 'first'))
    out = prepare(tmp_path, *tunnel(5000), walls=walls)[0]
    assert json.load(open(os.path.join(out, 'mesh.json')))['triangles'] == len(sphere.triangles)


def test_manifest_describes_the_files(tmp_path):
    out = prepare(tmp_path, *tunnel(5000), percent=4)[0]
    manifest = json.load(open(os.path.join(out, 'manifest.json')))
    assert manifest['format'] == publish.FORMAT == 2 and manifest['percent'] == 4
    assert manifest['points'] == manifest['smallPoints'] == 5000  # below the floor: all of it
    assert manifest['view'] == json.load(open(os.path.join(out, 'view.json')))
    assert manifest['mesh'] is None and manifest['files']['mesh'] is None
    assert sorted(os.listdir(out)) == ['manifest.json', 'raw.laz', 'small.laz', 'thumb.png',
                                       'view.bin.gz', 'view.json']
    assert manifest['files']['small']['name'] == 'small.laz'
    types = {'raw': 'application/vnd.laszip', 'small': 'application/vnd.laszip',
             'view': 'application/gzip', 'thumb': 'image/png'}
    for key, ctype in types.items():
        f = manifest['files'][key]
        assert f['size'] == os.path.getsize(os.path.join(out, f['name']))
        assert f['contentType'] == ctype
    assert manifest['files']['raw']['points'] == 5000
    assert manifest['files']['small']['points'] == 5000


def test_command_line_reports_progress_as_json(tmp_path):
    cloud = str(tmp_path / 'in.pcd')
    cloudio.write_pcd(cloud, *tunnel(3000))
    script = os.path.join(os.path.dirname(HERE), 'publish.py')
    run = subprocess.run([sys.executable, script, 'prepare', '--json', '--percent=2', cloud,
                          str(tmp_path / 'out')], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    events = [json.loads(line) for line in run.stdout.splitlines()]
    assert all('log' in e or 'done' in e for e in events) and any('progress' in e for e in events)
    assert events[-1] == {'done': {'points': 3000, 'smallPoints': 3000}}
    bad = subprocess.run([sys.executable, script, 'prepare', '--percent=11', cloud,
                          str(tmp_path / 'out2')], capture_output=True, text=True, timeout=60)
    assert bad.returncode == 2 and not os.path.exists(tmp_path / 'out2')
    missing = subprocess.run([sys.executable, script, 'prepare', '--json', cloud + '.no',
                              str(tmp_path / 'out3')], capture_output=True, text=True, timeout=60)
    assert missing.returncode == 1 and 'error' in json.loads(missing.stdout.splitlines()[-1])


def test_prune_keeps_the_newest_within_the_limit(tmp_path):
    for i, name in enumerate(['old', 'mid', 'new', 'x.part1']):
        d = tmp_path / name
        d.mkdir()
        (d / 'f').write_bytes(b'.' * 1000)
        os.utime(d, (1000 + i, 1000 + i))
    library.prune(str(tmp_path), 3000, keep={'old'})
    assert sorted(os.listdir(tmp_path)) == ['new', 'old', 'x.part1']


def api(app, path, method='GET', body=None, token=True):
    data = json.dumps(body).encode() if body is not None else (b'{}' if method == 'POST'
                                                                else None)
    req = urllib.request.Request(f'http://127.0.0.1:{app.port}/api/{path}', method=method,
                                 data=data)
    if token:
        req.add_header('X-Token', app.token)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def wait_published(app, scan_id, percent, timeout=120):
    end = time.time() + timeout
    while time.time() < end:
        state = json.loads(api(app, f'library/{scan_id}/publish?percent={percent}')[2])
        if state['state'] not in ('queued', 'running'):
            return state
        time.sleep(0.2)
    raise AssertionError('publishing did not finish')


def test_publish_cache_is_beside_the_views(tmp_path, monkeypatch):
    monkeypatch.setenv('XDG_CACHE_HOME', str(tmp_path / 'xdg'))
    app = server.App(str(tmp_path / 'maps'))
    app.close()
    assert app.library.cache == str(tmp_path / 'xdg' / 'cave-mapping' / 'views')
    assert app.publish_cache == str(tmp_path / 'xdg' / 'cave-mapping' / 'publish')


def test_server_prepares_and_serves_the_copies(site, scans):
    root = scans[0]
    big = listing(site)['big_room']
    base = f'library/{big["id"]}/publish'
    assert json.loads(api(site, f'{base}?percent=5')[2]) == {'state': 'none'}
    status, _, body = api(site, base, 'POST', {'percent': 5})
    assert status == 200 and json.loads(body)['state'] in ('queued', 'running', 'done')
    state = wait_published(site, big['id'], 5)
    assert state['state'] == 'done', state
    manifest = state['manifest']
    assert manifest['percent'] == 5 and manifest['points'] == manifest['smallPoints'] == 3000
    assert manifest['view']['labels'] == ['a.pcd', 'b.pcd'] and manifest['mesh']['triangles'] == 4
    types = {'raw.laz': 'application/vnd.laszip', 'small.laz': 'application/vnd.laszip',
             'view.json': 'application/json', 'view.bin.gz': 'application/gzip',
             'mesh.json': 'application/json', 'mesh.bin.gz': 'application/gzip',
             'thumb.png': 'image/png', 'manifest.json': 'application/json'}
    got = {}
    for name, ctype in types.items():
        status, headers, data = api(site, f'{base}/{name}?percent=5')
        assert status == 200 and headers['Content-Type'] == ctype, name
        assert headers['Cache-Control'] == 'no-store'
        got[name] = data
    assert json.loads(got['manifest.json']) == manifest
    for f in manifest['files'].values():
        assert len(got[f['name']]) == f['size']
    import laspy
    las = laspy.read(io.BytesIO(got['raw.laz']))
    assert las.header.point_count == 3000
    vlr = next(v for v in las.header.vlrs if v.user_id == 'cave-mapping')
    assert json.loads(vlr.record_data) == {'name': 'big_room', 'labels': ['a.pcd', 'b.pcd']}
    small = laspy.read(io.BytesIO(got['small.laz']))
    assert small.header.point_count == 3000 and np.all(small.header.scales == 0.001)
    assert api(site, f'{base}/small.ply?percent=5')[0] == 404  # the old format's, not made
    # Asked again, it's ready at once; the copies are outside out_root.
    again = json.loads(api(site, base, 'POST', {'percent': 5})[2])
    assert again['state'] == 'done' and again['manifest'] == manifest
    assert not os.path.realpath(site.publish_cache).startswith(os.path.realpath(root))
    assert os.path.dirname(site.publish_cache) == os.path.dirname(site.library.cache)
    # Another percentage is another set of copies, not made yet.
    assert json.loads(api(site, f'{base}?percent=7')[2]) == {'state': 'none'}
    assert api(site, f'{base}/raw.laz?percent=7')[0] == 404
    assert api(site, f'{base}/cancel?percent=7', 'POST')[0] == 200


def test_server_publish_without_walls(site):
    merge = listing(site)['merged_20261201_100000']
    base = f'library/{merge["id"]}/publish'
    assert json.loads(api(site, base, 'POST', {})[2])['state'] in ('queued', 'running')
    state = wait_published(site, merge['id'], 3)  # the default
    assert state['state'] == 'done' and state['manifest']['mesh'] is None
    assert state['manifest']['files']['mesh'] is None
    status, _, body = api(site, f'{base}/mesh.json')
    assert status == 404 and json.loads(body)['error'] == 'No walls to publish'
    assert api(site, f'{base}/view.bin.gz?percent=3')[0] == 200


def test_old_copies_are_made_again(site):
    """Copies made by an older publish.py (small.ply, manifest format 1) aren't served as current:
    the next publish makes them again."""
    merge = listing(site)['merged_20261201_100000']
    scan = site.library.get(merge['id'])
    old = os.path.join(site.publish_cache, f'{scan.key}-p3')  # the folder name before format 2
    current = site._publish_folder(scan, 3)
    assert old != current and f'-f{publish.FORMAT}-' in current
    for folder in (old, current):  # current: as if publish.py's format moved on alone
        os.makedirs(folder)
        with open(os.path.join(folder, 'manifest.json'), 'w') as f:
            json.dump({'format': 1, 'files': {'small': {'name': 'small.ply'}}}, f)
        with open(os.path.join(folder, 'small.ply'), 'wb') as f:
            f.write(b'ply\n')
    base = f'library/{merge["id"]}/publish'
    assert json.loads(api(site, f'{base}?percent=3')[2]) == {'state': 'none'}
    assert api(site, f'{base}/small.ply?percent=3')[0] == 404
    assert api(site, f'{base}/manifest.json?percent=3')[0] == 404
    assert json.loads(api(site, base, 'POST', {'percent': 3})[2])['state'] in ('queued',
                                                                              'running')
    state = wait_published(site, merge['id'], 3)
    assert state['state'] == 'done' and state['manifest']['format'] == publish.FORMAT
    assert state['manifest']['files']['small']['name'] == 'small.laz'
    assert sorted(os.listdir(current)) == ['manifest.json', 'raw.laz', 'small.laz', 'thumb.png',
                                           'view.bin.gz', 'view.json']
    assert api(site, f'{base}/small.laz?percent=3')[0] == 200
    assert os.path.isfile(os.path.join(old, 'small.ply'))  # left for the cache's pruning


def test_server_refuses_bad_requests(site):
    big = listing(site)['big_room']
    base = f'library/{big["id"]}/publish'
    for percent in (0, 11, '3', 2.5, True, None, [3]):
        status, _, body = api(site, base, 'POST', {'percent': percent})
        assert status == 400, percent
        assert json.loads(body)['error'] == 'Percent must be a whole number from 1 to 10'
    for query in ('percent=abc', 'percent=0', 'percent=-1', 'percent=3.0'):
        assert api(site, f'{base}?{query}')[0] == 400, query
    for name in ('secret.txt', '..%2Fview.json', 'mesh.bin', 'view.bin'):
        status, _, body = api(site, f'{base}/{name}?percent=3')
        assert status == 404 and json.loads(body)['error'], name
    assert api(site, f'{base}/raw.laz?percent=3')[0] == 404  # not made
    assert api(site, base, token=False)[0] == 403
    assert api(site, base, 'PUT')[0] == 404
    fake = library.make_id('../elsewhere')
    assert api(site, f'library/{fake}/publish', 'POST', {'percent': 3})[0] == 404


def test_serve_opens_localhost(monkeypatch, tmp_path, capsys):
    """Firebase sign-in allows localhost, not 127.0.0.1; the merge tool is at /merge."""
    def stop(self):
        raise KeyboardInterrupt  # as Ctrl-C would
    monkeypatch.setattr(server.ThreadingHTTPServer, 'serve_forever', stop)
    monkeypatch.setattr(server.signal, 'signal', lambda *args: None)  # leave pytest's alone
    view = tmp_path / 'view'
    view.mkdir()
    server.serve(str(tmp_path / 'maps'), 0, False, preload={
        'view': str(view), 'points': 'x.pcd', 'out_dir': None, 'report': None, 'labels': [],
        'warnings': []})
    out = capsys.readouterr().out
    assert 'http://localhost:' in out and '/merge#job=' in out and '127.0.0.1' not in out
