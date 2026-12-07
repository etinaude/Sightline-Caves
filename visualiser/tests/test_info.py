"""Tests for a scan's Info (the Info tab): info.json and the entrance photo in the scan's own
folder, the one thing the editor writes there, through /api/library/{id}/info.
Run: scripts/test_map_merge.sh -k info"""

import json
import os
import stat
import sys
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]
import info as scaninfo  # noqa: E402
import library  # noqa: E402
from test_edit import finished, prepared, root, site  # noqa: E402,F401  (fixtures)
from test_library import snapshot  # noqa: E402

WEBP = b'RIFF\x24\x00\x00\x00WEBPVP8 ' + bytes(28)
JPEG = b'\xff\xd8\xff\xe0' + bytes(60)
INFO = {'description': ' Shakehole by the wall, then a crawl. ', 'tags': ['wet', 'squeeze'],
        'entrance': {'lat': 51.2345678912, 'lon': -2.3456, 'alt': 312.04},
        'entrance_online': 'exact'}


def send(app, path, method='GET', body=None, raw=None, ctype=None):
    data = json.dumps(body).encode() if body is not None else raw
    req = urllib.request.Request(f'http://127.0.0.1:{app.port}/api/{path}', method=method,
                                 data=data, headers={'X-Token': app.token})
    if ctype:
        req.add_header('Content-Type', ctype)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            out = r.read()
            return r.status, (json.loads(out) if r.headers['Content-Type'] == 'application/json'
                              else (r.headers['Content-Type'], out))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def sid(rel):
    return library.make_id(rel)


def test_info_round_trip(site, root):
    folder = root / 'big_room'
    when = os.stat(folder).st_mtime_ns
    status, body = send(site, f'library/{sid("big_room")}/info')
    assert status == 200
    assert body == {'info': None, 'info_photo': None, 'info_problem': None, 'info_writable': True}
    detail = send(site, f'library/{sid("big_room")}')[1]
    assert (detail['info'], detail['info_writable'], detail['tags']) == (None, True, [])

    status, body = send(site, f'library/{sid("big_room")}/info', 'PUT', INFO)
    assert status == 200, body
    assert body['info'] == {
        'description': 'Shakehole by the wall, then a crawl.', 'tags': ['wet', 'squeeze'],
        'entrance': {'lat': 51.2345679, 'lon': -2.3456, 'alt': 312.0}, 'photo': None,
        'entrance_online': 'exact'}
    on_disk = json.loads((folder / 'info.json').read_text())
    assert on_disk == body['info']
    assert os.stat(folder).st_mtime_ns == when  # the folder still dates from its save
    assert not [n for n in os.listdir(folder) if n.endswith('.part')]

    scans = {s['folder']: s for s in send(site, 'library')[1]['scans']}
    assert scans['big_room']['tags'] == ['wet', 'squeeze']
    assert scans['big_room']['kind'] == 'final'
    assert send(site, f'library/{sid("big_room")}')[1]['info'] == body['info']

    # Keys a later version adds are kept; the defaults fill what's missing.
    (folder / 'info.json').write_text(json.dumps({'tags': ['bats'], 'zip': {'v': 2}}))
    assert send(site, f'library/{sid("big_room")}/info')[1]['info'] == {
        'description': '', 'tags': ['bats'], 'entrance': None, 'photo': None,
        'entrance_online': 'approximate'}
    status, body = send(site, f'library/{sid("big_room")}/info', 'PUT',
                        {'description': 'x', 'tags': [], 'entrance': None})
    assert status == 200 and body['info']['entrance_online'] == 'approximate'
    assert json.loads((folder / 'info.json').read_text())['zip'] == {'v': 2}


def test_info_is_checked(site, root):
    before = snapshot(root)
    for bad in ({**INFO, 'entrance': {'lat': 91, 'lon': 0}},
                {**INFO, 'entrance': {'lat': 1, 'lon': 'east'}},
                {**INFO, 'entrance': {'lat': 1, 'lon': 2, 'alt': 'high'}},
                {**INFO, 'tags': ['Wet']},
                {**INFO, 'tags': ['ok'] * 33},
                {**INFO, 'tags': 'wet'},
                {**INFO, 'description': 5},
                {**INFO, 'description': 'x' * 5001},
                {**INFO, 'entrance_online': 'public'}):
        status, body = send(site, f'library/{sid("big_room")}/info', 'PUT', bad)
        assert status == 400, (bad, body)
    assert send(site, f'library/{sid("big_room")}/info', 'POST', INFO)[0] == 404
    assert snapshot(root) == before


def test_the_entrance_photo(site, root):
    folder = root / 'Migovec' / 'trip4'  # a session: its folder's time is its date
    scan = sid('Migovec/trip4')
    modified = {s['folder']: s for s in send(site, 'library')[1]['scans']}['Migovec/trip4'][
        'modified']
    status, body = send(site, f'library/{scan}/info/photo', 'PUT', raw=WEBP, ctype='image/webp')
    assert status == 200, body
    assert body['info']['photo'] == 'entrance.webp' and body['info']['tags'] == []
    assert body['info_photo']['name'] == 'entrance.webp'
    assert body['info_photo']['size'] == len(WEBP)
    assert send(site, f'library/{scan}/info/photo')[1] == ('image/webp', WEBP)

    send(site, f'library/{scan}/info', 'PUT', INFO)  # the photo stays
    status, body = send(site, f'library/{scan}/info/photo', 'PUT', raw=JPEG, ctype='image/jpeg')
    assert body['info']['photo'] == 'entrance.jpg' and body['info']['tags'] == ['wet', 'squeeze']
    assert not (folder / 'entrance.webp').exists()
    assert send(site, f'library/{scan}/info/photo')[1] == ('image/jpeg', JPEG)

    assert send(site, f'library/{scan}/info/photo', 'PUT', raw=b'<svg/>')[0] == 415
    try:
        scaninfo.write_photo(str(folder), WEBP + bytes(scaninfo.PHOTO_MAX))
        raise AssertionError('took a photo too big')
    except scaninfo.InfoError as e:
        assert e.code == 413
    status, body = send(site, f'library/{scan}/info/photo', 'DELETE')
    assert status == 200 and body['info']['photo'] is None and body['info_photo'] is None
    assert not (folder / 'entrance.jpg').exists()
    assert send(site, f'library/{scan}/info/photo')[0] == 404
    assert sorted(os.listdir(folder)) == ['info.json', 'map.pcd']
    scans = {s['folder']: s for s in send(site, 'library')[1]['scans']}
    assert scans['Migovec/trip4']['modified'] == modified  # still dated as recorded


def test_a_read_only_folder_says_so_and_stays_as_it_is(site, root):
    folder = root / 'merged_20261201_100000'
    os.chmod(folder, stat.S_IREAD | stat.S_IEXEC)
    try:
        before = snapshot(root)
        scan = sid('merged_20261201_100000')
        assert send(site, f'library/{scan}/info')[1]['info_writable'] is False
        status, body = send(site, f'library/{scan}/info', 'PUT', INFO)
        assert status == 409 and 'read-only' in body['error'], body
        status, body = send(site, f'library/{scan}/info/photo', 'PUT', raw=WEBP)
        assert status == 409 and 'read-only' in body['error'], body
        assert snapshot(root) == before
    finally:
        os.chmod(folder, stat.S_IRWXU)


def test_a_loose_cloud_has_no_info_of_its_own(site, root):
    before = snapshot(root)
    scan = sid('demo/my scan (1).pcd')
    state = send(site, f'library/{scan}/info')[1]
    assert state['info_writable'] is False and 'folder of its own' in state['info_problem']
    status, body = send(site, f'library/{scan}/info', 'PUT', INFO)
    assert status == 409 and 'folder of its own' in body['error']
    assert send(site, f'library/{scan}/info/photo', 'PUT', raw=WEBP)[0] == 409
    assert snapshot(root) == before


def test_save_as_a_new_scan_carries_the_info_over(site, root):
    scan = prepared(site, 'big_room')
    send(site, f'library/{scan}/info', 'PUT', INFO)
    send(site, f'library/{scan}/info/photo', 'PUT', raw=WEBP)
    job = send(site, f'library/{scan}/edit', 'POST', {})[1]['id']
    # Changed after the edit began: the save takes the info as it is then.
    send(site, f'library/{scan}/info', 'PUT', {**INFO, 'tags': ['starter']})
    assert send(site, f'jobs/{job}/save', 'POST', {'name': 'big_room_2'})[0] == 200
    finished(site, job)
    new = root / 'big_room_2'
    assert json.loads((new / 'info.json').read_text())['tags'] == ['starter']
    assert (new / 'entrance.webp').read_bytes() == WEBP
    detail = send(site, f'library/{sid("big_room_2")}')[1]
    assert detail['info']['photo'] == 'entrance.webp' and detail['tags'] == ['starter']
    assert {'info.json', 'entrance.webp'} <= {f['name'] for f in detail['files']}
