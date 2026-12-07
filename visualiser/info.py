"""A scan's Info (the Info tab): what it's called, which cave, notes, and about the cave: where
the entrance is, a photo of it, a description, tags and files added to it, kept in the scan's own
folder:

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


def _raw(folder):
    try:
        with open(os.path.join(folder, FILE), encoding='utf-8') as f:
            value = json.load(f)
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def read(folder):
    """The folder's info, or None when it has none."""
    if not os.path.isfile(os.path.join(folder, FILE)):
        return None
    info = normalise(_raw(folder))
    if info['photo'] and not os.path.isfile(os.path.join(folder, info['photo'])):
        info['photo'] = None
    return info


def problem(scan):
    """Why a library scan can't have info of its own, or None."""
    if scan.kind == 'cloud':
        return ('This file shares its folder with other files, so it has no info of its own. '
                'Move it into a folder of its own to add some.')
    if scan.kind == 'saving':
        return "It's still being saved."
    return None


def state(scan):
    """What a scan's page needs to show and edit its info."""
    info = None if scan.kind == 'cloud' else read(scan.dir)
    files = [] if scan.kind == 'cloud' else list_files(scan.dir)
    photo = None
    if info and info['photo']:
        try:
            st = os.stat(os.path.join(scan.dir, info['photo']))
            photo = {'name': info['photo'], 'size': st.st_size, 'modified': st.st_mtime_ns}
        except OSError:
            pass
    why = problem(scan)
    return {'info': info, 'info_photo': photo, 'info_files': files, 'info_problem': why,
            'info_writable': why is None and os.access(scan.dir, os.W_OK)}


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
            try:
                os.utime(self.folder, ns=self.times)
            except OSError:
                pass


def _refused(folder, err):
    if isinstance(err, OSError) and err.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
        return InfoError(409, f"Can't save the info: the scan's folder is read-only ({folder}). "
                              'Copy the scan somewhere you can write to, or change the '
                              "folder's permissions.")
    return InfoError(500, f"Couldn't save the info in {folder}: {err}")


def _put(folder, name, data):
    """Write a file in the folder all at once: a temporary file, then renamed over it."""
    tmp = os.path.join(folder, f'.{name}.{os.getpid()}.part')
    try:
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, os.path.join(folder, name))
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _save(folder, changes):
    raw = _raw(folder)
    raw.update(changes)
    _put(folder, FILE, json.dumps(raw, indent=2, ensure_ascii=False).encode() + b'\n')


def write(folder, body):
    """Save the details, description, tags, entrance and its sharing; the photo and the files
    stay as they are."""
    values = validate(body)
    if not os.access(folder, os.W_OK):
        raise _refused(folder, PermissionError(errno.EACCES, 'read-only'))
    with _Keep(folder):
        try:
            current = read(folder) or empty()
            _save(folder, {**values, 'photo': current['photo']})
        except OSError as e:
            raise _refused(folder, e)
    return read(folder)


def _photo_type(data):
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'entrance.webp'
    if data[:3] == b'\xff\xd8\xff':
        return 'entrance.jpg'
    return None


def write_photo(folder, data):
    """The entrance photo (WebP, or JPEG), in place of any before it."""
    if len(data) > PHOTO_MAX:
        raise InfoError(413, f'The photo is too big (at most {PHOTO_MAX >> 20} MB)')
    name = _photo_type(data)
    if not name:
        raise InfoError(415, 'The photo must be a WebP or JPEG image')
    if not os.access(folder, os.W_OK):
        raise _refused(folder, PermissionError(errno.EACCES, 'read-only'))
    with _Keep(folder):
        try:
            _put(folder, name, data)
            for other in PHOTOS:
                if other != name and os.path.isfile(os.path.join(folder, other)):
                    os.remove(os.path.join(folder, other))
            _save(folder, {**(read(folder) or empty()), 'photo': name})
        except OSError as e:
            raise _refused(folder, e)
    return read(folder)


def remove_photo(folder):
    info = read(folder)
    if not info or not info['photo']:
        return info
    if not os.access(folder, os.W_OK):
        raise _refused(folder, PermissionError(errno.EACCES, 'read-only'))
    with _Keep(folder):
        try:
            try:
                os.remove(os.path.join(folder, info['photo']))
            except FileNotFoundError:
                pass
            _save(folder, {**info, 'photo': None})
        except OSError as e:
            raise _refused(folder, e)
    return read(folder)


def photo_path(folder):
    info = read(folder)
    return os.path.join(folder, info['photo']) if info and info['photo'] else None


def copy(src, dest):
    """Carry a scan's info over to a new scan saved from it (Save as a new scan): info.json but
    its name (the new scan is named as saved), its photo and its files (linked where they can be:
    they're never changed in place). True if there was any."""
    if not src:
        return False
    names = list_files(src)
    has_info = os.path.isfile(os.path.join(src, FILE))
    if not has_info and not names:
        return False
    if has_info:
        raw = _raw(src)
        raw.pop('name', None)
        _put(dest, FILE, json.dumps(raw, indent=2, ensure_ascii=False).encode() + b'\n')
        photo = (read(src) or {}).get('photo')
        if photo:
            shutil.copyfile(os.path.join(src, photo), os.path.join(dest, photo))
    if names:
        os.makedirs(os.path.join(dest, FILES), exist_ok=True)
        for f in names:
            a, b = os.path.join(src, FILES, f['name']), os.path.join(dest, FILES, f['name'])
            try:
                os.link(a, b)
            except OSError:
                shutil.copyfile(a, b)
    return True


# ------------------------------------------------------------ files added to the Info

def file_name(name):
    """Whether an added file may have this name: one every system can save (as the page makes
    them: web/src/lib/info.ts fileName), not hidden, at most FILE_NAME_MAX characters."""
    return (isinstance(name, str) and 0 < len(name) <= FILE_NAME_MAX
            and name == unicodedata.normalize('NFC', name) and not _BAD_NAME.search(name)
            and name[0] not in '. ' and name[-1] not in '. ' and not _RESERVED.match(name))


def list_files(folder):
    """The files added to the Info: [{name, size, modified}], by name. Ones put in the folder by
    hand are listed too, if they have names the page could have given."""
    out = []
    try:
        entries = list(os.scandir(os.path.join(folder, FILES)))
    except OSError:
        return out
    for e in entries:
        try:
            if file_name(e.name) and e.is_file():
                st = e.stat()
                out.append({'name': e.name, 'size': st.st_size, 'modified': st.st_mtime_ns})
        except OSError:
            pass
    return sorted(out, key=lambda f: (f['name'].casefold(), f['name']))


def file_path(folder, name):
    """An added file's path, or None if there's no such file."""
    if not file_name(name):
        return None
    path = os.path.join(folder, FILES, name)
    return path if os.path.isfile(path) else None


def check_file(folder, name, length):
    """Why a file can't be added (an InfoError), before any of it is read."""
    if not file_name(name):
        raise InfoError(400, "That file name can't be used: no / \\ : * ? \" < > |, not starting "
                             f'with a dot, at most {FILE_NAME_MAX} characters')
    if length > FILE_MAX:
        raise InfoError(413, f'{name} is too big (at most {FILE_MAX >> 20} MB)')
    if file_path(folder, name) is None and len(list_files(folder)) >= MAX_FILES:
        raise InfoError(409, f'The Info has {MAX_FILES} files already, the most it takes')
    if not os.access(folder, os.W_OK):
        raise _refused(folder, PermissionError(errno.EACCES, 'read-only'))


def write_file(folder, name, length, read_chunk):
    """Add a file (or put a new one in place of one so named): length bytes from read_chunk(n),
    written to a temporary file and renamed."""
    check_file(folder, name, length)
    files = os.path.join(folder, FILES)
    with _Keep(folder):
        tmp = os.path.join(files, f'.{name}.{os.getpid()}.part')
        try:
            os.makedirs(files, exist_ok=True)
            left = length
            with open(tmp, 'wb') as f:
                while left > 0:
                    chunk = read_chunk(min(left, 1 << 20))
                    if not chunk:
                        break
                    f.write(chunk)
                    left -= len(chunk)
            if left:
                raise InfoError(400, f'{name}: the upload stopped before the end')
            os.replace(tmp, os.path.join(files, name))
        except OSError as e:
            raise _refused(folder, e)
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass


def remove_file(folder, name):
    """Take an added file away (and its folder, once that's empty)."""
    path = file_path(folder, name)
    if path is None:
        raise InfoError(404, 'No such file')
    files = os.path.join(folder, FILES)
    if not os.access(files, os.W_OK):
        raise _refused(folder, PermissionError(errno.EACCES, 'read-only'))
    with _Keep(folder):
        try:
            os.remove(path)
            if not os.listdir(files):
                os.rmdir(files)
        except OSError as e:
            raise _refused(folder, e)
