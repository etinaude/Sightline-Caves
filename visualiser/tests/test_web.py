"""Tests for how the server hands out the built interface (web/build-editor).
Run: scripts/test_map_merge.sh -k web"""

import json
import os
import sys
import threading
import urllib.error
import urllib.request

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import server  # noqa: E402

PAGE = '<html><meta name="token" content="__TOKEN__" /><body>app</body></html>'


@pytest.fixture
def site(tmp_path, monkeypatch):
    """A server whose interface is a small fake build."""
    build = tmp_path / 'build-editor'
    (build / '_app' / 'immutable').mkdir(parents=True)
    (build / 'index.html').write_text(PAGE)
    (build / '_app' / 'immutable' / 'start.abc123.js').write_text('console.log(1)')
    (build / 'favicon.png').write_bytes(b'\x89PNG')
    (tmp_path / 'secret.txt').write_text('not yours')
    monkeypatch.setattr(server, 'WEB', str(build))
    httpd, app = server.make_server(str(tmp_path / 'out'), 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield app, build
    httpd.shutdown()
    httpd.server_close()
    app.close()


def get(app, path, host=None):
    req = urllib.request.Request(f'http://127.0.0.1:{app.port}{path}')
    if host:
        req.add_header('Host', host)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers, r.read().decode(errors='replace')
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode(errors='replace')


def test_page_carries_this_runs_token(site):
    app, _ = site
    for path in ('/', '/index.html'):
        status, headers, body = get(app, path)
        assert status == 200 and headers['Content-Type'].startswith('text/html')
        assert app.token in body and '__TOKEN__' not in body
        assert headers['Cache-Control'] == 'no-store'


def test_app_paths_fall_back_to_the_page(site):
    app, _ = site
    status, _, body = get(app, '/library/some-cave')
    assert status == 200 and app.token in body


def test_assets_and_their_caching(site):
    app, _ = site
    status, headers, body = get(app, '/_app/immutable/start.abc123.js')
    assert status == 200 and body == 'console.log(1)'
    assert headers['Content-Type'].startswith('text/javascript')
    assert 'immutable' in headers['Cache-Control']
    status, headers, _ = get(app, '/favicon.png')
    assert status == 200 and headers['Content-Type'] == 'image/png'
    assert headers['Cache-Control'] == 'no-store'


def test_missing_asset_is_not_found(site):
    app, _ = site
    status, _, _ = get(app, '/_app/immutable/gone.js')
    assert status == 404


def test_nothing_outside_the_build(site):
    app, _ = site
    for path in ('/../secret.txt', '/%2E%2E/secret.txt', '/_app/%2E%2E/%2E%2E/secret.txt'):
        status, _, body = get(app, path)
        assert 'not yours' not in body
        assert status in (404, 200)  # 200 only for the page itself
        if status == 200:
            assert app.token in body


def test_wrong_host_is_refused(site):
    app, _ = site
    status, _, _ = get(app, '/', host=f'evil.example:{app.port}')
    assert status == 403


def test_api_still_needs_the_token(site):
    app, _ = site
    status, _, _ = get(app, '/api/jobs/x')
    assert status == 403


def test_unbuilt_interface_says_how_to_build_it(site):
    app, build = site
    (build / 'index.html').unlink()
    status, _, body = get(app, '/')
    assert status == 503 and 'map_merge.sh' in body


def test_save_levelling_and_markers_are_checked():
    assert server._level(None) is None
    assert server._level({'up': [0, 0, 2]}) == {'up': [0.0, 0.0, 1.0], 'from': 'points'}
    for bad in ({'up': [0, 0]}, {'up': [0, 0, 0]}, {'up': ['x', 1, 1]},
                {'up': [float('nan'), 0, 1]}, {'nope': 1}, 'up'):
        with pytest.raises(server.HttpError):
            server._level(bad)
    assert server._markers(None) == []
    assert server._markers([{'name': ' Sump ', 'p': [1, 2, 3]}]) == [
        {'name': 'Sump', 'note': '', 'p': [1.0, 2.0, 3.0]}]
    assert server._markers([{'name': '', 'p': [0, 0, 0]}])[0]['name'] == 'Marker'
    assert server._markers([{'p': [0, 0, 0], 'photos': ['a1.webp', 'b2.jpg', 'a1.webp']}])[0][
        'photos'] == ['a1.webp', 'b2.jpg']
    for bad in ([{'p': [1, 2]}], [{'name': 'x'}], 'x', [{'p': [1, 2, float('inf')]}], [3],
                [{'p': [0, 0, 0], 'photos': ['../x.webp']}], [{'p': [0, 0, 0], 'photos': 'a.webp'}],
                [{'p': [0, 0, 0], 'photos': ['a.png']}],
                [{'p': [0, 0, 0], 'photos': [f'{i}.webp' for i in range(51)]}]):
        with pytest.raises(server.HttpError):
            server._markers(bad)


WEBP = b'RIFF\x10\x00\x00\x00WEBPVP8 ' + bytes(8)


def test_marker_photos_are_kept_under_new_names_and_served(site):
    app, _ = site
    job = send(app, 'jobs', 'POST')[1]['id']
    status, body = send(app, f'jobs/{job}/photos', 'POST', WEBP)
    assert status == 200 and server.library.PHOTO.match(body['name'])
    name = body['name']
    assert name.endswith('.webp')
    assert send(app, f'jobs/{job}/photos', 'POST', WEBP)[1]['name'] != name  # a new name each
    status, headers, data = get(app, f'/api/jobs/{job}/photos/{name}?t={app.token}')
    assert status == 200 and headers['Content-Type'] == 'image/webp'
    assert 'immutable' in headers['Cache-Control']
    assert send(app, f'jobs/{job}/photos', 'POST', b'<svg/>')[0] == 415
    for bad in ('nope.webp', '..%2Fx.webp', 'a.png'):
        assert get(app, f'/api/jobs/{job}/photos/{bad}?t={app.token}')[0] == 404
    # Saving a marker whose photo isn't there says so, before anything is written.
    j = app.job(job)
    j.stages = [{'kind': 'merge', 'points': 'x.pcd', 'view': j.dir, 'dir': None, 'info': None,
                 'walls': []}]
    with pytest.raises(server.HttpError) as e:
        app.save(j, 'cave', markers=[{'name': 'm', 'note': '', 'p': [0, 0, 0],
                                      'photos': [name, 'gone12.webp']}])
    assert e.value.code == 409 and 'photo' in str(e.value)


def send(app, path, method, body=b'', label=None):
    req = urllib.request.Request(f'http://127.0.0.1:{app.port}/api/{path}', data=body,
                                 method=method, headers={'X-Token': app.token})
    if label:
        req.add_header('X-Label', label)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


def test_a_scans_path_file_goes_beside_it(site):
    """map.pcd dropped with its map.path.csv: the path is sent after the cloud, and kept as
    the cloud's name with .path.csv, where the merge looks for it."""
    app, _ = site
    job = send(app, 'jobs', 'POST')[1]['id']
    assert send(app, f'jobs/{job}/files/f1/path', 'PUT', b'time,x,y,z\n')[0] == 409
    assert send(app, f'jobs/{job}/files/f1', 'PUT', b'pcd', 'trip%2Fmap.pcd')[0] == 200
    status, _ = send(app, f'jobs/{job}/files/f1/path', 'PUT', b'time,x,y,z\n0.1,0,0,0\n')
    assert status == 200
    cloud = app.job(job).files['f1']['path']
    with open(os.path.splitext(cloud)[0] + '.path.csv') as f:
        assert f.read() == 'time,x,y,z\n0.1,0,0,0\n'
