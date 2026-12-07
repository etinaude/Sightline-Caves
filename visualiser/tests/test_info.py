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
import numpy as np  # noqa: E402

import info as scaninfo  # noqa: E402
import library  # noqa: E402
from synthetic import write_pcd  # noqa: E402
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
    assert body == {'info': None, 'info_photo': None, 'info_files': [], 'info_problem': None,
                    'info_writable': True, 'name': 'big_room', 'cave': 'Migovec', 'notes': None,
                    'tags': []}
    detail = send(site, f'library/{sid("big_room")}')[1]
    assert (detail['info'], detail['info_writable'], detail['tags']) == (None, True, [])
    assert detail['saved_name'] == 'big_room' and detail['info_files'] == []

    status, body = send(site, f'library/{sid("big_room")}/info', 'PUT', INFO)
    assert status == 200, body
    assert body['info'] == {
        'name': None, 'cave': None, 'notes': None,
        'description': 'Shakehole by the wall, then a crawl.', 'tags': ['wet', 'squeeze'],
        'entrance': {'lat': 51.2345679, 'lon': -2.3456, 'alt': 312.0}, 'photo': None,
        'entrance_online': 'exact'}
    assert body['tags'] == ['wet', 'squeeze']
    on_disk = json.loads((folder / 'info.json').read_text())
    assert on_disk == {k: v for k, v in body['info'].items() if v is not None or k == 'photo'}
    assert os.stat(folder).st_mtime_ns == when  # the folder still dates from its save
    assert not [n for n in os.listdir(folder) if n.endswith('.part')]

    scans = {s['folder']: s for s in send(site, 'library')[1]['scans']}
    assert scans['big_room']['tags'] == ['wet', 'squeeze']
    assert scans['big_room']['kind'] == 'final'
    assert send(site, f'library/{sid("big_room")}')[1]['info'] == body['info']

    # Keys a later version adds are kept; the defaults fill what's missing.
    (folder / 'info.json').write_text(json.dumps({'tags': ['bats'], 'zip': {'v': 2}}))
    assert send(site, f'library/{sid("big_room")}/info')[1]['info'] == {
        'name': None, 'cave': None, 'notes': None, 'description': '', 'tags': ['bats'],
        'entrance': None, 'photo': None, 'entrance_online': 'approximate'}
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
                {**INFO, 'entrance_online': 'public'},
                {**INFO, 'name': 5},
                {**INFO, 'cave': ['Migovec']},
                {**INFO, 'name': 'x' * 201},
                {**INFO, 'notes': 'x' * 5001}):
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


def test_a_loose_cloud_keeps_its_info_beside_it(site, root, tmp_path):
    """A loose cloud shares its folder, so its Info is kept beside it under its file name: each
    cloud there has its own, none of it is listed as a scan, and a new scan saved from it takes
    it into a folder of its own."""
    demo = root / 'demo'
    write_pcd(str(demo / 'other.pcd'), np.random.default_rng(0).uniform(0, 1, (200, 3)))
    send(site, 'library')
    scan, other = sid('demo/my scan (1).pcd'), sid('demo/other.pcd')
    before = os.stat(demo).st_mtime_ns
    state = send(site, f'library/{scan}/info')[1]
    assert state['info_writable'] is True and state['info_problem'] is None
    assert state['info'] is None and state['name'] == 'my scan (1)'

    status, body = send(site, f'library/{scan}/info', 'PUT', {**INFO, 'cave': 'Xitu'})
    assert status == 200 and body['cave'] == 'Xitu' and body['tags'] == ['wet', 'squeeze']
    assert send(site, f'library/{scan}/info/photo', 'PUT', raw=WEBP)[1]['info']['photo'] == \
        'entrance.webp'
    assert send(site, f'library/{scan}/info/files/survey.pdf', 'PUT', raw=b'%PDF')[0] == 200
    assert sorted(os.listdir(demo)) == [
        'my scan (1).pcd', 'my scan (1).pcd.attachments', 'my scan (1).pcd.entrance.webp',
        'my scan (1).pcd.info.json', 'other.pcd']
    assert os.listdir(demo / 'my scan (1).pcd.attachments') == ['survey.pdf']
    assert os.stat(demo).st_mtime_ns == before
    assert send(site, f'library/{scan}/info/photo')[1] == ('image/webp', WEBP)
    assert send(site, f'library/{scan}/info/files/survey.pdf')[1][1] == b'%PDF'

    mine = send(site, f'library/{other}/info')[1]
    assert mine['info'] is None and mine['info_files'] == [] and mine['cave'] is None
    found = {s['folder']: s for s in library.Library(str(root), str(tmp_path / 'c')).list()}
    assert sorted(f for f in found if f.startswith('demo/')) == ['demo/my scan (1).pcd',
                                                                  'demo/other.pcd']
    assert found['demo/my scan (1).pcd']['cave'] == 'Xitu'
    assert found['demo/my scan (1).pcd']['tags'] == ['wet', 'squeeze']

    new = root / 'from_loose'
    new.mkdir()
    assert scaninfo.copy(scaninfo.Place(str(demo), 'my scan (1).pcd.'), str(new))
    assert json.loads((new / 'info.json').read_text())['cave'] == 'Xitu'
    assert (new / 'entrance.webp').read_bytes() == WEBP
    assert (new / 'attachments' / 'survey.pdf').read_bytes() == b'%PDF'

    assert send(site, f'library/{scan}/info/files/survey.pdf', 'DELETE')[0] == 200
    assert send(site, f'library/{scan}/info/photo', 'DELETE')[0] == 200
    assert sorted(os.listdir(demo)) == ['my scan (1).pcd', 'my scan (1).pcd.info.json',
                                        'other.pcd']


def test_save_as_a_new_scan_carries_the_info_over(site, root):
    scan = prepared(site, 'big_room')
    send(site, f'library/{scan}/info', 'PUT', {**INFO, 'name': 'The Big Room', 'cave': 'Xitu'})
    send(site, f'library/{scan}/info/photo', 'PUT', raw=WEBP)
    send(site, f'library/{scan}/info/files/survey.pdf', 'PUT', raw=b'%PDF')
    job = send(site, f'library/{scan}/edit', 'POST', {})[1]['id']
    # Changed after the edit began: the save takes the info as it is then.
    send(site, f'library/{scan}/info', 'PUT', {**INFO, 'tags': ['starter']})
    assert send(site, f'jobs/{job}/save', 'POST', {'name': 'big_room_2'})[0] == 200
    finished(site, job)
    new = root / 'big_room_2'
    saved = json.loads((new / 'info.json').read_text())
    assert saved['tags'] == ['starter'] and saved['cave'] == 'Xitu' and 'name' not in saved
    assert (new / 'entrance.webp').read_bytes() == WEBP
    assert (new / 'attachments' / 'survey.pdf').read_bytes() == b'%PDF'
    detail = send(site, f'library/{sid("big_room_2")}')[1]
    assert detail['info']['photo'] == 'entrance.webp' and detail['tags'] == ['starter']
    assert detail['name'] == 'big_room_2' and detail['cave'] == 'Xitu'  # named as saved
    assert [f['name'] for f in detail['info_files']] == ['survey.pdf']
    assert {'info.json', 'entrance.webp'} <= {f['name'] for f in detail['files']}


def test_the_details_are_the_scans_own(site, root):
    """Name, cave and notes set in Info are the scan's, in place of its save's; a cave cleared
    there is none, and a name cleared is the saved one again."""
    report = root / 'big_room' / 'report.json'
    data = json.loads(report.read_text())
    report.write_text(json.dumps({**data, 'cave': 'Migovec', 'notes': 'From the save'}))
    scan = sid('big_room')

    def listed():
        s = {s['folder']: s for s in send(site, 'library')[1]['scans']}['big_room']
        return s['name'], s['cave'], s['notes']

    assert listed() == ('big_room', 'Migovec', 'From the save')
    status, body = send(site, f'library/{scan}/info', 'PUT',
                        {**INFO, 'name': ' Big Room ', 'cave': 'Vrtiglavica', 'notes': 'Trip 3'})
    assert status == 200, body
    assert (body['name'], body['cave'], body['notes']) == ('Big Room', 'Vrtiglavica', 'Trip 3')
    assert body['info']['name'] == 'Big Room'
    assert listed() == ('Big Room', 'Vrtiglavica', 'Trip 3')
    detail = send(site, f'library/{scan}')[1]
    assert detail['name'] == 'Big Room' and detail['saved_name'] == 'big_room'

    # A save from an older page (no details) keeps them.
    send(site, f'library/{scan}/info', 'PUT', INFO)
    assert listed()[1] == 'Vrtiglavica'
    body = send(site, f'library/{scan}/info', 'PUT',
                {**INFO, 'name': '', 'cave': '', 'notes': None})[1]
    assert (body['name'], body['cave'], body['notes']) == ('big_room', None, None)
    assert listed() == ('big_room', None, None)
    assert json.loads(report.read_text())['cave'] == 'Migovec'  # the save's is as it was


def test_files_added_to_the_info(site, root):
    folder = root / 'big_room'
    when = os.stat(folder).st_mtime_ns
    scan = sid('big_room')
    url = f'library/{scan}/info/files'
    survey = bytes(range(256)) * 3000
    status, body = send(site, f'{url}/Survey%20%C3%A9t%C3%A9.pdf', 'PUT', raw=survey)
    assert status == 200, body
    assert [f['name'] for f in body['info_files']] == ['Survey été.pdf']
    assert body['info_files'][0]['size'] == len(survey)
    assert (folder / 'attachments' / 'Survey été.pdf').read_bytes() == survey
    send(site, f'{url}/notes.txt', 'PUT', raw=b'hello')
    send(site, f'{url}/a.TXT', 'PUT', raw=b'')
    state = send(site, f'library/{scan}/info')[1]
    assert [f['name'] for f in state['info_files']] == ['a.TXT', 'notes.txt', 'Survey été.pdf']
    assert state['info'] is None  # files need no info.json
    assert send(site, f'library/{scan}')[1]['info_files'] == state['info_files']
    # A file put there by hand, with a name the page could give, is listed; others aren't.
    (folder / 'attachments' / '.hidden').write_bytes(b'x')
    (folder / 'attachments' / 'sub').mkdir()
    assert len(send(site, f'library/{scan}/info')[1]['info_files']) == 3
    (folder / 'attachments' / 'sub').rmdir()
    (folder / 'attachments' / '.hidden').unlink()

    req = urllib.request.Request(
        f'http://127.0.0.1:{site.port}/api/{url}/Survey%20%C3%A9t%C3%A9.pdf',
        headers={'X-Token': site.token})
    with urllib.request.urlopen(req) as r:
        assert r.read() == survey
        assert r.headers['Content-Disposition'] == (
            "attachment; filename=\"Survey _t_.pdf\"; "
            "filename*=UTF-8''Survey%20%C3%A9t%C3%A9.pdf")
    # The same name again replaces it.
    send(site, f'{url}/notes.txt', 'PUT', raw=b'hello again')
    assert send(site, f'{url}/notes.txt')[1][1] == b'hello again'
    for bad in ('.env', '..', 'a%2Fb', 'a%5Cb', 'con.txt', 'x%20', 'a%3Fb', 'x' * 121):
        status, body = send(site, f'{url}/{bad}', 'PUT', raw=b'x')
        assert status in (400, 404), (bad, status)
    assert send(site, f'{url}/missing.txt')[0] == 404
    assert send(site, f'{url}/missing.txt', 'DELETE')[0] == 404
    assert os.stat(folder).st_mtime_ns == when  # the folder still dates from its save
    assert not [n for n in os.listdir(folder / 'attachments') if n.endswith('.part')]
    # Not among the scan's own files (it's a folder), nor taken for a scan.
    detail = send(site, f'library/{scan}')[1]
    assert 'attachments' not in {f['name'] for f in detail['files']}
    assert sum(s['folder'].startswith('big_room') for s in send(site, 'library')[1]['scans']) == 1

    for name in ('a.TXT', 'notes.txt', 'Survey%20%C3%A9t%C3%A9.pdf'):
        status, body = send(site, f'{url}/{name}', 'DELETE')
        assert status == 200, body
    assert body['info_files'] == [] and not (folder / 'attachments').exists()
    assert os.stat(folder).st_mtime_ns == when


def test_files_are_checked(root, monkeypatch):
    folder = str(root / 'big_room')
    monkeypatch.setattr(scaninfo, 'MAX_FILES', 2)
    for name in ('a', 'b'):
        scaninfo.write_file(folder, name, 1, lambda n: b'x')
    for name, length, code in (('c', 1, 409), ('a', scaninfo.FILE_MAX + 1, 413),
                               ('a', 10, 400)):  # 400: the upload stopped, so nothing changes
        try:
            scaninfo.write_file(folder, name, length, lambda n: b'')
            raise AssertionError('took it')
        except scaninfo.InfoError as e:
            assert e.code == code, (name, e)
    with open(scaninfo.file_path(folder, 'a'), 'rb') as f:
        assert f.read() == b'x'
    assert sorted(os.listdir(os.path.join(folder, 'attachments'))) == ['a', 'b']
    assert not scaninfo.file_name('a/b') and not scaninfo.file_name('e\u0301')  # not NFC
    assert scaninfo.file_name('Cueva Pozu del Xitu – survey (2019).pdf')


def test_files_in_a_read_only_folder(site, root):
    folder = root / 'merged_20261201_100000'
    os.chmod(folder, stat.S_IREAD | stat.S_IEXEC)
    try:
        before = snapshot(root)
        scan = sid('merged_20261201_100000')
        status, body = send(site, f'library/{scan}/info/files/a.txt', 'PUT', raw=b'x')
        assert status == 409 and 'read-only' in body['error'], body
        assert snapshot(root) == before
    finally:
        os.chmod(folder, stat.S_IRWXU)
