"""A scan's Info (the Info tab): what it's called, which cave, notes, and about the cave: where
the entrance is, a photo of it, a description, tags and files added to it, kept in the scan's own
folder (a loose cloud, which shares its folder with others, keeps them beside it under its file
name instead: cave.pcd.info.json, cave.pcd.entrance.webp, cave.pcd.attachments/; see Place):

    info.json       {"name": str, "cave": str, "notes": str, "description": str, "tags": [id],
                     "entrance": {"lat", "lon", "alt"} | null, "photo": "entrance.webp" | null,
                     "entrance_online": "exact" | "approximate" | "none"}
    entrance.webp   the photo, at most about 1600 px (entrance.jpg from a browser without WebP)
    attachments/    files added to the Info (a survey, a PDF, a trip report…), kept as they
                    came, only offered for downloading

name, cave and notes, when info.json has them, are the scan's own (library.py), in place of
report.json's from its save: a cave of '' is no cave, but a name of '' is the save's name again.
A new scan saved from this one (Save as a new scan) takes the rest, not the name.

These files are the one exception to the editor never writing in a scan's folder: they're about
the cave, not the scan's points, so they're changed in place rather than saved as a new scan.
Each is written to a temporary file and renamed, and the folder's modified time is put back,
because it dates sessions and a fresh final folder without report.json reads as still saving.
Keys this version doesn't know are kept. Tag ids are checked for shape only: the list is the web
app's (web/src/lib/info.ts).
"""

import contextlib
import errno
import json
import math
import os
import re
import shutil
import unicodedata

FILE = 'info.json'
PHOTOS = {'entrance.webp': 'image/webp', 'entrance.jpg': 'image/jpeg'}
PHOTO_MAX = 8 << 20          # bytes: a 1600 px WebP is a few hundred kB
SHARES = ('exact', 'approximate', 'none')
DEFAULT_SHARE = 'approximate'
TAG = re.compile(r'^[a-z0-9][a-z0-9-]{0,31}$')
MAX_TAGS = 32
MAX_DESCRIPTION = 5000
TEXTS = {'name': 200, 'cave': 200, 'notes': 5000}  # the details, and their most characters
FILES = 'attachments'        # the folder of files added to the Info
FILE_MAX = 500 << 20         # bytes in one file
MAX_FILES = 100
FILE_NAME_MAX = 120          # characters
_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVED = re.compile(r'(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)', re.I)


class InfoError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def empty():
    return {'name': None, 'cave': None, 'notes': None, 'description': '', 'tags': [],
            'entrance': None, 'photo': None, 'entrance_online': DEFAULT_SHARE}


def _entrance(value, strict):
    """{lat, lon, alt} in range, or None. Strict: anything else is an error, not None."""
    if value is None:
        return None
    try:
        lat, lon = float(value['lat']), float(value['lon'])
        alt = value.get('alt')
        alt = None if alt is None or alt == '' else float(alt)
        ok = (math.isfinite(lat) and math.isfinite(lon) and abs(lat) <= 90 and abs(lon) <= 180
              and (alt is None or (math.isfinite(alt) and -1000 <= alt <= 9000)))
    except (TypeError, KeyError, ValueError, AttributeError):
        ok = False
    if not ok:
        if strict:
            raise InfoError(400, 'The entrance needs a latitude (-90 to 90), a longitude (-180 to '
                                 '180) and, if given, an altitude in metres')
        return None
    return {'lat': round(lat, 7), 'lon': round(lon, 7),
            'alt': None if alt is None else round(alt, 1)}


def _tags(value, strict):
    if not isinstance(value, list) or (strict and (
            len(value) > MAX_TAGS or not all(isinstance(t, str) and TAG.match(t) for t in value))):
        if strict:
            raise InfoError(400, 'Bad tags')
        return []
    out = []
    for t in value:
        if isinstance(t, str) and TAG.match(t) and t not in out:
            out.append(t)
    return out[:MAX_TAGS]


def _text(value, most):
    return value.strip()[:most] if isinstance(value, str) else None


def normalise(raw):
    """info.json as read: what's usable of it, with defaults for the rest. A detail (name, cave,
    notes) it doesn't have is None: the save's (report.json) stands."""
    raw = raw if isinstance(raw, dict) else {}
    photo = raw.get('photo')
    share = raw.get('entrance_online')
    return {
        **{k: _text(raw.get(k), most) for k, most in TEXTS.items()},
        'description': raw['description'][:MAX_DESCRIPTION]
        if isinstance(raw.get('description'), str) else '',
        'tags': _tags(raw.get('tags'), False),
        'entrance': _entrance(raw.get('entrance'), False),
        'photo': photo if photo in PHOTOS else None,
        'entrance_online': share if share in SHARES else DEFAULT_SHARE,
    }


def validate(body):
    """What the page sends to save (all but the photo, which has its own call), checked."""
    if not isinstance(body, dict):
        raise InfoError(400, 'Bad info')
    description = body.get('description', '')
    if not isinstance(description, str):
        raise InfoError(400, 'The description must be text')
    if len(description) > MAX_DESCRIPTION:
        raise InfoError(400, f'The description is too long (at most {MAX_DESCRIPTION:,} '
                             f'characters)')
    share = body.get('entrance_online', DEFAULT_SHARE)
    if share not in SHARES:
        raise InfoError(400, f"entrance_online must be {', '.join(SHARES)}")
    details = {}
    for key, most in TEXTS.items():  # each only when sent: an older page's save keeps them
        if key not in body:
            continue
        value = body[key]
        if value is not None and not isinstance(value, str):
            raise InfoError(400, f'The {key} must be text')
        if value and len(value.strip()) > most:
            raise InfoError(400, f'The {key} is too long (at most {most:,} characters)')
        details[key] = (value or '').strip()
    return {**details, 'description': description.strip(),
            'tags': _tags(body.get('tags', []), True),
            'entrance': _entrance(body.get('entrance'), True), 'entrance_online': share}


class Place:
    """Where a scan's Info is kept: in its own folder (info.json, entrance.webp, attachments/), or,
    for a loose cloud sharing its folder with others, beside it under its file name
    (cave.pcd.info.json, cave.pcd.entrance.webp, cave.pcd.attachments/), so each has its own."""

    def __init__(self, folder, prefix=''):
        self.dir = folder
        self.prefix = prefix

    def path(self, name):
        return os.path.join(self.dir, self.prefix + name)


def place(scan):
    """Where a library scan's Info is kept."""
    if scan.kind == 'cloud':
        return Place(scan.dir, os.path.basename(scan.path) + '.')
    return Place(scan.dir)


def _at(where):
    """A Place: as given, or a scan's own folder."""
    return where if isinstance(where, Place) else Place(where)


def _raw(where):
    try:
        with open(_at(where).path(FILE), encoding='utf-8') as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def read(where):
    """The info kept there (a scan's folder, or a Place), or None when it has none."""
    where = _at(where)
    if not os.path.isfile(where.path(FILE)):
        return None
    info = normalise(_raw(where))
    if info['photo'] and not os.path.isfile(where.path(info['photo'])):
        info['photo'] = None
    return info


def problem(scan):
    """Why a library scan's info can't be changed, or None."""
    if scan.kind == 'saving':
        return "It's still being saved."
    return None


def state(scan):
    """What a scan's page needs to show and edit its info."""
    where = place(scan)
    info = read(where)
    photo = None
    if info and info['photo']:
        with contextlib.suppress(OSError):
            st = os.stat(where.path(info['photo']))
            photo = {'name': info['photo'], 'size': st.st_size, 'modified': st.st_mtime_ns}
    why = problem(scan)
    return {'info': info, 'info_photo': photo, 'info_files': list_files(where),
            'info_problem': why, 'info_writable': why is None and os.access(scan.dir, os.W_OK)}


class _Keep:
    """Puts the folder's modified time back after writing in it (see the module's note)."""

    def __init__(self, folder):
        self.folder = folder

    def __enter__(self):
        try:
            st = os.stat(self.folder)
            self.times = (st.st_atime_ns, st.st_mtime_ns)
        except OSError:
            self.times = None
        return self

    def __exit__(self, *exc):
        if self.times:
            with contextlib.suppress(OSError):
                os.utime(self.folder, ns=self.times)


def _refused(folder, err):
    if isinstance(err, OSError) and err.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        return InfoError(409, f"Can't save the info: the scan's folder is read-only ({folder}). "
                              'Copy the scan somewhere you can write to, or change the '
                              "folder's permissions.")
    return InfoError(500, f"Couldn't save the info in {folder}: {err}")


def _writable(where):
    if not os.access(where.dir, os.W_OK):
        raise _refused(where.dir, PermissionError(errno.EACCES, 'read-only'))


def _put(path, data):
    """Write a file all at once: a temporary file beside it, then renamed over it."""
    tmp = os.path.join(os.path.dirname(path), f'.{os.path.basename(path)}.{os.getpid()}.part')
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, path)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(tmp)
        raise


def _put_json(path, value):
    _put(path, json.dumps(value, indent=2, ensure_ascii=False).encode() + b'\n')


def _save(where, changes):
    raw = _raw(where)
    raw.update(changes)
    _put_json(where.path(FILE), raw)


def write(where, body):
    """Save the details, description, tags, entrance and its sharing; the photo and the files
    stay as they are."""
    values = validate(body)
    where = _at(where)
    _writable(where)
    with _Keep(where.dir):
        try:
            current = read(where) or empty()
            _save(where, {**values, 'photo': current['photo']})
        except OSError as e:
            raise _refused(where.dir, e)
    return read(where)


def photo_ext(data):
    """A photo's extension from its first bytes: .webp, .jpg, or None for anything else (the
    entrance photo's, and the markers' photos: server.py)."""
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return '.webp'
    if data[:3] == b'\xff\xd8\xff':
        return '.jpg'
    return None


def _photo_type(data):
    ext = photo_ext(data)
    return 'entrance' + ext if ext else None


def write_photo(where, data):
    """The entrance photo (WebP, or JPEG), in place of any before it."""
    if len(data) > PHOTO_MAX:
        raise InfoError(413, f'The photo is too big (at most {PHOTO_MAX >> 20} MB)')
    name = _photo_type(data)
    if not name:
        raise InfoError(415, 'The photo must be a WebP or JPEG image')
    where = _at(where)
    _writable(where)
    with _Keep(where.dir):
        try:
            _put(where.path(name), data)
            for other in PHOTOS:
                if other != name and os.path.isfile(where.path(other)):
                    os.remove(where.path(other))
            _save(where, {**(read(where) or empty()), 'photo': name})
        except OSError as e:
            raise _refused(where.dir, e)
    return read(where)


def remove_photo(where):
    where = _at(where)
    info = read(where)
    if not info or not info['photo']:
        return info
    _writable(where)
    with _Keep(where.dir):
        try:
            with contextlib.suppress(FileNotFoundError):
                os.remove(where.path(info['photo']))
            _save(where, {**info, 'photo': None})
        except OSError as e:
            raise _refused(where.dir, e)
    return read(where)


def photo_path(where):
    where = _at(where)
    info = read(where)
    return where.path(info['photo']) if info and info['photo'] else None


def link_or_copy(src, dest):
    """A hard link where the file system allows one, else a copy: for files never changed in
    place, so the two can share their bytes."""
    try:
        os.link(src, dest)
    except OSError:
        shutil.copyfile(src, dest)


def copy(src, dest):
    """Carry a scan's info (from its folder, or a Place) over to a new scan saved from it, in the
    folder dest (Save as a new scan): info.json but its name (the new scan is named as saved), its
    photo and its files (linked where they can be: they're never changed in place). True if there
    was any."""
    if not src:
        return False
    src, to = _at(src), Place(dest)
    names = list_files(src)
    has_info = os.path.isfile(src.path(FILE))
    if not has_info and not names:
        return False
    if has_info:
        raw = _raw(src)
        raw.pop('name', None)
        _put_json(to.path(FILE), raw)
        photo = (read(src) or {}).get('photo')
        if photo:
            shutil.copyfile(src.path(photo), to.path(photo))
    if names:
        os.makedirs(to.path(FILES), exist_ok=True)
        for f in names:
            link_or_copy(os.path.join(src.path(FILES), f['name']),
                         os.path.join(to.path(FILES), f['name']))
    return True


def file_name(name):
    """Whether an added file may have this name: one every system can save (as the page makes
    them: web/src/lib/info.ts fileName), not hidden, at most FILE_NAME_MAX characters."""
    return (isinstance(name, str) and 0 < len(name) <= FILE_NAME_MAX
            and name == unicodedata.normalize('NFC', name) and not _BAD_NAME.search(name)
            and name[0] not in '. ' and name[-1] not in '. ' and not _RESERVED.match(name))


def list_files(where):
    """The files added to the Info: [{name, size, modified}], by name. Ones put in the folder by
    hand are listed too, if they have names the page could have given."""
    out = []
    try:
        entries = list(os.scandir(_at(where).path(FILES)))
    except OSError:
        return out
    for e in entries:
        with contextlib.suppress(OSError):
            if file_name(e.name) and e.is_file():
                st = e.stat()
                out.append({'name': e.name, 'size': st.st_size, 'modified': st.st_mtime_ns})
    return sorted(out, key=lambda f: (f['name'].casefold(), f['name']))


def file_path(where, name):
    """An added file's path, or None if there's no such file."""
    if not file_name(name):
        return None
    path = os.path.join(_at(where).path(FILES), name)
    return path if os.path.isfile(path) else None


def check_file(where, name, length):
    """Why a file can't be added (an InfoError), before any of it is read."""
    if not file_name(name):
        raise InfoError(400, "That file name can't be used: no / \\ : * ? \" < > |, not starting "
                             f'with a dot, at most {FILE_NAME_MAX} characters')
    if length > FILE_MAX:
        raise InfoError(413, f'{name} is too big (at most {FILE_MAX >> 20} MB)')
    if file_path(where, name) is None and len(list_files(where)) >= MAX_FILES:
        raise InfoError(409, f'The Info has {MAX_FILES} files already, the most it takes')
    _writable(_at(where))


def receive(read_chunk, length, f):
    """Copy length bytes from read_chunk(n) (a request's body) into f, a megabyte at a time.
    Returns how many never came."""
    left = length
    while left > 0:
        chunk = read_chunk(min(left, 1 << 20))
        if not chunk:
            break
        f.write(chunk)
        left -= len(chunk)
    return left


def write_file(where, name, length, read_chunk):
    """Add a file (or put a new one in place of one so named): length bytes from read_chunk(n),
    written to a temporary file and renamed."""
    where = _at(where)
    check_file(where, name, length)
    files = where.path(FILES)
    with _Keep(where.dir):
        tmp = os.path.join(files, f'.{name}.{os.getpid()}.part')
        try:
            os.makedirs(files, exist_ok=True)
            with open(tmp, 'wb') as f:
                left = receive(read_chunk, length, f)
            if left:
                raise InfoError(400, f'{name}: the upload stopped before the end')
            os.replace(tmp, os.path.join(files, name))
        except OSError as e:
            raise _refused(where.dir, e)
        finally:
            with contextlib.suppress(OSError):
                os.remove(tmp)


def remove_file(where, name):
    """Take an added file away (and its folder, once that's empty)."""
    where = _at(where)
    path = file_path(where, name)
    if path is None:
        raise InfoError(404, 'No such file')
    files = where.path(FILES)
    if not os.access(files, os.W_OK):
        raise _refused(where.dir, PermissionError(errno.EACCES, 'read-only'))
    with _Keep(where.dir):
        try:
            os.remove(path)
            if not os.listdir(files):
                os.rmdir(files)
        except OSError as e:
            raise _refused(where.dir, e)
