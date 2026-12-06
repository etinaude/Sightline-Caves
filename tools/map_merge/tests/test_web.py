"""Tests for how the server hands out the built interface (web/build).
Run: scripts/test_map_merge.sh -k web"""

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
    build = tmp_path / 'build'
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
