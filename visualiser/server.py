"""The drop-files interface: a small web server on 127.0.0.1 (opened as localhost, the name
Firebase sign-in allows) that takes the dropped scan files, runs each merge as a `main.py --json`
subprocess (so it can be cancelled, and a crash can't take the server down), and serves the result
to the 3D explorer: the editor build of the Svelte app in web/, built into web/build-editor by
map_merge.sh (with Bun). (The same app's website build is the public library, on Cloudflare
Pages; it has no server of ours.)

After a merge, the Finish tools work on it in steps, each a `finish.py --json` subprocess: trim
stray points (a new stage of the map, which Undo drops), make walls (a mesh on the current
stage), and save the current stage, with its walls, as the final scan in a named folder.
Photos added to markers are sent here as they're added (made small by the page), kept in the
job's photos/ folder, and copied into the saved scan's own photos/ with the markers that have them.

The Scans page lists the scans saved in out_root and opens them view-only (library.py): nothing
it asks for writes there, but for a scan's Info (info.json, its entrance photo and files, or a
loose cloud's beside it: info.py).
Their view files are made in a cache folder by `viewdata.py build` subprocesses, one at a time
and at low priority. A scan can also be opened to edit: a job like a merge's, whose one stage is
the scan as saved (shown from its view files), finished with the same tools and saved, like any
other, as a new scan in a new folder (its Info copied over).

To publish a scan to the online library, `publish.py prepare` makes its two copies (raw.laz with
every point, and small.laz, a thinned copy, with the view files the website shows made from it) in
a cache folder beside the views, named with publish.FORMAT so older copies are made again, in the
same queue but first. The page previews them and uploads them to Firebase itself.

Only this computer can reach it. API calls need the token embedded in the page, and the Host
header must be this server's own address, so other web pages can't drive it.
"""

import itertools
import json
import math
import os
import queue
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

import cloudio
import info as scaninfo
import library
import publish

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(HERE, 'web', 'build-editor')  # the editor's build (web/, by map_merge.sh)
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
        '.css': 'text/css; charset=utf-8', '.txt': 'text/plain; charset=utf-8',
        '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png',
        '.woff2': 'font/woff2', '.laz': 'application/vnd.laszip', '.gz': 'application/gzip'}
NOT_BUILT = ("The interface isn't built. Start it with scripts/map_merge.sh, which builds it (with "
             "Bun) the first time.")
DOWNLOADS = {'merged.pcd': 'application/octet-stream', 'merged.ply': 'application/octet-stream',
             'report.json': 'application/json'}
ID = re.compile(r'^[A-Za-z0-9_-]{1,40}$')
PATH_MAX = 64 << 20  # bytes in an uploaded path file: 10 h of FAST-LIO's is about 20 MB
NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')
STRENGTHS = ('light', 'normal', 'strong')   # as finish.py's, without importing numpy here
DETAILS = ('coarse', 'normal', 'fine')
VERBS = {'merge': 'merge', 'trim': 'trim', 'walls': 'make the walls', 'save': 'save',
         'prepare': 'prepare the view', 'publish': 'prepare the copies to publish'}
# small.ply: the small copy before publish.FORMAT 2 (small.laz), left in older caches.
PUBLISH_FILES = ('raw.laz', 'small.laz', 'small.ply', 'view.json', 'view.bin.gz', 'mesh.json',
                 'mesh.bin.gz', 'thumb.png', 'manifest.json')
PUBLISH_LIMIT = 10 << 30  # bytes of publish copies kept, least recently used go first
MARKER_PHOTOS = 50  # photos on one marker, at most
# A photo's name never changes what it shows (a new photo gets a new name), so it's kept.
PHOTO_CACHE = 'private, max-age=31536000, immutable'


class HttpError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class Job:
    """One set of dropped files, the latest merge of them, and the finishing steps since."""

    def __init__(self, root):
        self.id = secrets.token_hex(6)
        self.dir = os.path.join(root, self.id)
        os.makedirs(os.path.join(self.dir, 'inputs'))
        self.photos = os.path.join(self.dir, 'photos')  # the markers' photos, as they're added
        self.files = {}         # file id -> {'label', 'path', 'size'}
        self.state = 'idle'     # of the latest task: idle, running, done, failed, cancelled
        self.task = None        # merge, trim, walls or save
        self.log = []
        self.progress = 0.0
        self.error = None
        self.result = None      # the merge's 'done' event: out_dir, report, labels, warnings
        self.view = None        # folder holding view.json and view.bin of the current stage
        # The merged map, then each trim of it: {'kind': 'merge' or 'trim', 'points': file,
        # 'view': folder, 'dir': folder or None, 'info': trim counts, 'walls': [{'dir', 'info'}
        # (dir holding mesh.json and mesh.bin, and walls.ply unless 'ply' names the mesh)]}.
        self.stages = []
        self.saved = None       # the latest save's 'done' event: dir, files
        # Opened from the library (App.edit): {'id', 'name', 'kind'} of the scan, and what its
        # report says was done before ('trims', 'merged_folder', 'folder'), for the next save's.
        self.source = None
        self.prior = {}
        self.proc = None
        self.run = 0
        self.seq = 0
        self.lock = threading.Lock()

    def status(self, since=0):
        with self.lock:
            return {
                'id': self.id, 'state': self.state, 'task': self.task,
                'progress': self.progress, 'log': self.log[since:], 'log_total': len(self.log),
                'error': self.error, 'result': self.result, 'view': self.view is not None,
                'run': self.run, 'saved': self.saved, 'source': self.source,
                'stages': [{'kind': s['kind'], 'info': s['info'],
                            'walls': [w['info'] for w in s['walls']]} for s in self.stages],
                'files': [{'id': k, 'label': f['label'], 'size': f['size']}
                          for k, f in self.files.items()],
            }

    def next_dir(self, kind):
        self.seq += 1
        return os.path.join(self.dir, f'{kind}{self.seq}')

    def stage(self):
        if not self.stages:
            raise HttpError(409, 'Merge or view some files first')
        return self.stages[-1]

    def photo(self, name):
        """A marker photo sent to this job: its path, or None."""
        path = os.path.join(self.photos, name)
        return path if library.PHOTO.match(name) and os.path.isfile(path) else None


class Build:
    """Making one library scan's view files (viewdata.py build) or its copies to publish
    (publish.py prepare) in the cache. Queued: one runs at a time, a scan someone is waiting for
    before the background ones."""

    def __init__(self, key, cmd, tmp, folder, priority, task='prepare', made='view.json'):
        self.key, self.cmd, self.tmp, self.folder = key, cmd, tmp, folder
        self.priority = priority  # 0: someone opened the scan; 1: a thumbnail for the list
        self.state = 'queued'     # then running, done, failed or cancelled
        self.task = task          # prepare or publish
        self.made = made          # the file that's there once the folder is complete
        self.log = []
        self.progress = 0.0
        self.error = None
        self.proc = None
        self.lock = threading.Lock()

    def status(self):
        with self.lock:
            return {'state': self.state, 'progress': self.progress, 'error': self.error,
                    'log': self.log[-1] if self.log else None}


class App:
    def __init__(self, out_root, cache=None):
        self.out_root = os.path.expanduser(out_root or '~/cave_maps')
        self.token = secrets.token_urlsafe(24)
        self.tmp = tempfile.mkdtemp(prefix='map_merge_')
        self.extra_dirs = []
        self.jobs = {}
        self.lock = threading.Lock()
        self.port = None
        self.library = library.Library(self.out_root, cache)
        self.publish_cache = os.path.join(os.path.dirname(self.library.cache), 'publish')
        self.builds = {}          # cache key (or publish:<folder name>) -> Build
        self.build_queue = queue.PriorityQueue()
        self.build_seq = itertools.count()
        self.builder = None

    def new_job(self):
        job = Job(self.tmp)
        with self.lock:
            self.jobs[job.id] = job
        return job

    def job(self, job_id):
        job = self.jobs.get(job_id)
        if job is None:
            raise HttpError(404, 'No such merge; reload the page')
        return job

    def next_out_dir(self):
        base = os.path.join(self.out_root, time.strftime('merged_%Y%m%d_%H%M%S'))
        path, n = base, 1
        while os.path.exists(path):
            n += 1
            path = f'{base}_{n}'
        return path

    def start(self, job, order, voxel, min_overlap, resolution):
        with job.lock:
            if job.state == 'running':
                raise HttpError(409, 'A merge is already running')
            if not order:
                raise HttpError(400, 'Drop some scan files first')
            missing = [f for f in order if f not in job.files]
            if missing:
                raise HttpError(400, 'Some files are still uploading or were removed')
            files = [job.files[f] for f in order]
            job.run += 1
            view_dir = os.path.join(job.dir, f'view{job.run}')
            cmd = [sys.executable, os.path.join(HERE, 'main.py'), '--json',
                   f'--view-cache={view_dir}', f'--voxel={voxel}',
                   f'--min-overlap={min_overlap}', f'--resolution={resolution}']
            if len(files) > 1:
                cmd.append('--out=' + self.next_out_dir().replace('%', '%%'))
            cmd += [f"--label={f['label']}" for f in files]
            cmd += ['--'] + [f['path'] for f in files]
            job.result = job.view = job.saved = None
            job.stages = []
            job.source, job.prior = None, {}  # a new merge, not the library scan any more
            first = files[0]['path']

            def merged(done):
                job.result = done
                if not os.path.exists(os.path.join(view_dir, 'view.bin')):
                    return
                job.view = view_dir
                points = (os.path.join(done['out_dir'], 'merged.pcd') if done.get('out_dir')
                          else first)
                job.stages = [{'kind': 'merge', 'points': points, 'view': view_dir, 'dir': None,
                               'info': None, 'walls': []}]
            self._launch(job, 'merge', cmd, merged)

    def _launch(self, job, task, cmd, on_done):
        """Run cmd (JSON events on stdout) as job's task; on_done(event) when it succeeds.
        The caller holds job.lock."""
        job.task = task
        job.state, job.log, job.progress, job.error = 'running', [], 0.0, None
        job.proc = _spawn(cmd)
        threading.Thread(target=self._follow, args=(job, job.proc, task, on_done),
                         daemon=True).start()

    def _follow(self, job, proc, task, on_done):
        done = None
        for line in proc.stdout:
            line = line.rstrip('\n')
            try:
                event = json.loads(line)
            except ValueError:
                event = None
            if not isinstance(event, dict):
                event = {'log': line}  # stray output: library warnings, a traceback
            with job.lock:
                if job.proc is not proc:
                    continue
                if 'log' in event:
                    job.log.append(str(event['log']))
                if 'progress' in event:
                    job.progress = float(event['progress'])
                if 'error' in event:
                    job.error = str(event['error'])
                if 'done' in event:
                    done = event['done']
        code = proc.wait()
        with job.lock:
            if job.proc is not proc or job.state == 'cancelled':
                return
            if code == 0 and done is not None:
                try:
                    on_done(done)
                except (OSError, ValueError, KeyError, TypeError) as e:
                    job.state, job.error = 'failed', f"Couldn't use the result: {e}"
                    return
                job.state, job.progress = 'done', 1.0
            else:
                job.state = 'failed'
                if not job.error:
                    job.error = (f"Couldn't {VERBS[task]}: it stopped unexpectedly (exit code "
                                 f"{code}). The log may say why.")

    def _finish_cmd(self, step, *args):
        return [sys.executable, os.path.join(HERE, 'finish.py'), step, '--json', *args]

    def trim(self, job, strength):
        with job.lock:
            self._idle(job)
            stage = job.stage()
            out = job.next_dir('stage')
            cmd = self._finish_cmd('trim', f'--strength={strength}',
                                   f"--base-view={job.stages[0]['view']}", '--', stage['points'],
                                   out)

            def trimmed(info):
                job.stages.append({'kind': 'trim', 'points': os.path.join(out, 'points.pcd'),
                                   'view': out, 'dir': out, 'info': info, 'walls': []})
                job.view = out
            self._launch(job, 'trim', cmd, trimmed)

    def walls(self, job, detail):
        with job.lock:
            self._idle(job)
            stage = job.stage()
            out = job.next_dir('walls')
            cmd = self._finish_cmd('walls', f'--detail={detail}',
                                   f"--base-view={job.stages[0]['view']}", '--', stage['points'],
                                   out)

            def made(info):
                stage['walls'].append({'dir': out, 'info': info})
            self._launch(job, 'walls', cmd, made)

    def undo(self, job):
        """Take back the latest trim or walls."""
        with job.lock:
            self._idle(job)
            stage = job.stage()
            if stage['walls']:
                stage['walls'].pop()
            elif len(job.stages) > 1:
                job.stages.pop()
                job.view = job.stages[-1]['view']
            else:
                raise HttpError(409, 'Nothing to undo')

    def save(self, job, name, level=None, markers=(), cave='', notes=''):
        if not NAME.match(name or ''):
            raise HttpError(400, 'Name the scan with letters, digits, - _ or . (starting with a '
                                 'letter or digit)')
        dest = os.path.join(self.out_root, name)
        with job.lock:
            self._idle(job)
            stage = job.stage()
            if os.path.exists(dest):
                raise HttpError(409, f'{dest} already exists; choose another name')
            walls = stage['walls'][-1] if stage['walls'] else None
            try:
                with open(os.path.join(stage['view'], 'view.json')) as f:
                    points = json.load(f)['total']
            except (OSError, ValueError, KeyError):
                points = None
            result = job.result or {}
            prior = job.prior
            report = {
                'name': name, 'saved': time.strftime('%Y-%m-%d %H:%M:%S'), 'points': points,
                'scans': result.get('labels'),
                'merged_folder': result.get('out_dir') or prior.get('merged_folder'),
                'merge': result.get('report'),
                # A library scan's own trims first, then this job's.
                'trims': list(prior.get('trims') or [])
                + [s['info'] for s in job.stages if s['kind'] == 'trim'],
                'walls': walls['info'] if walls else None,
                'cave': cave or None, 'notes': notes or None,
            }
            if prior.get('folder'):
                report['edited_from'] = prior['folder']  # the library scan, relative to out_root
            report_path = job.next_dir('report') + '.json'
            with open(report_path, 'w') as f:
                json.dump(report, f)
            args = [f'--name={name}', f'--report={report_path}']
            if level:
                args += ['--up=' + ','.join(f'{v:.9f}' for v in level['up']),
                         f"--up-from={level['from']}"]
            if markers:
                photos = {n for m in markers for n in m.get('photos', [])}
                if any(job.photo(n) is None for n in photos):
                    raise HttpError(409, "A marker's photo isn't here any more (was map_merge.sh "
                                         'restarted?): take it off and add it again')
                markers_path = job.next_dir('markers') + '.json'
                with open(markers_path, 'w') as f:
                    json.dump(list(markers), f)
                args.append(f'--markers={markers_path}')
                if photos:
                    args.append(f'--photos={job.photos}')
            if walls:
                # A library scan's walls are its own <name>_walls.ply; made walls, walls.ply.
                args.append('--walls=' + (walls.get('ply')
                                          or os.path.join(walls['dir'], 'walls.ply')))
            cmd = self._finish_cmd('save', *args, '--', stage['points'], dest)

            def saved(done):
                job.saved = done
                # The cave's info goes with it (the Info tab's, as it is now).
                try:
                    scaninfo.copy(prior.get('info_from'), done.get('dir'))
                except OSError as e:
                    job.log.append(f"Couldn't copy the info: {e}")
                # Its thumbnail and view files, so it opens at once from the Scans page.
                scan = next((s for s in self.library.refresh() if s.path == done.get('dir')),
                            None)
                if scan:
                    self.prepare(scan, background=True)
            self._launch(job, 'save', cmd, saved)

    @staticmethod
    def _idle(job):
        if job.state == 'running':
            raise HttpError(409, f'Wait for the {job.task} to finish, or cancel it')

    def cancel(self, job):
        with job.lock:
            if job.state != 'running':
                return
            job.state = 'cancelled'
            job.log.append('Cancelled')
            _kill(job.proc)

    # ------------------------------------------------------------ editing a library scan

    def edit(self, scan):
        """A job whose one stage is the library scan as it stands, shown from its prepared view
        files, to trim, make walls, level, mark and save as a new scan like a merge. Writes
        nothing in out_root (only the save does, in a new folder). (job, a free name to save as)."""
        if not scan.cloud or scan.kind == 'saving':
            raise HttpError(409, 'This scan has no point cloud to edit' if not scan.cloud
                            else "This scan is still being saved; open it when it's done")
        build = self.builds.get(scan.key)
        view = self.library.view_file(scan, 'view.json')
        if view is None:
            raise HttpError(409, 'Its view is still being prepared; edit it when it opens'
                            if build and build.state in ('queued', 'running')
                            else "Its view isn't prepared yet: prepare it, then edit it")
        folder = os.path.dirname(view)
        final = scan.kind == 'final'
        report = scan.report or {}
        walls = []
        if final and scan.walls and all(os.path.isfile(os.path.join(folder, n))
                                        for n in ('mesh.json', 'mesh.bin')):
            # Its walls as they are: the mesh files the view build made, and its own PLY to save.
            info = report.get('walls')
            if not isinstance(info, dict):  # an older report: the counts from the mesh files
                try:
                    with open(os.path.join(folder, 'mesh.json'), encoding='utf-8') as f:
                        mesh = json.load(f)
                    info = {'vertices': mesh['vertices'], 'triangles': mesh['triangles']}
                except (OSError, ValueError, KeyError, TypeError):
                    info = {}
            walls.append({'dir': folder, 'info': info, 'ply': scan.walls})
        trims = report.get('trims') if final else None
        job = self.new_job()
        # Its markers' photos, as this job's, so a new scan saved from it keeps them (linked when
        # they can be: a photo is never changed in place).
        for name in scan.photos():
            src, dest = os.path.join(scan.dir, library.PHOTOS, name), os.path.join(job.photos, name)
            os.makedirs(job.photos, exist_ok=True)
            try:
                os.link(src, dest)
            except OSError:
                shutil.copyfile(src, dest)
        with job.lock:
            job.state, job.task, job.progress, job.view = 'done', 'merge', 1.0, folder
            job.result = {'out_dir': scan.dir if scan.kind == 'merge' else None,
                          'report': report.get('merge') if final else (
                              scan.report if scan.kind == 'merge' else None),
                          'labels': scan.labels(), 'warnings': []}
            job.stages = [{'kind': 'merge', 'points': scan.cloud, 'view': folder, 'dir': None,
                           'info': None, 'walls': walls}]
            job.source = {'id': scan.id, 'name': scan.name(), 'kind': scan.kind}
            job.prior = {'trims': list(trims) if isinstance(trims, list) else [],
                         'merged_folder': report.get('merged_folder') if final else None,
                         'folder': scan.rel,
                         'info_from': None if scaninfo.problem(scan) else scaninfo.place(scan)}
        return job, self.suggest_name(scan)

    def suggest_name(self, scan):
        """A name to save an edit of scan as, free in out_root: its own name (made fit for NAME)
        unless it's a final scan, then <name>_2, <name>_3..."""
        base = re.sub(r'[^A-Za-z0-9_.-]', '_', scan.name())
        base = re.sub(r'^[^A-Za-z0-9]+', '', base)[:80] or 'scan'

        def free(name):
            return not os.path.lexists(os.path.join(self.out_root, name))
        if scan.kind != 'final' and free(base):
            return base
        for i in itertools.count(2):
            suffix = f'_{i}'
            name = base[:80 - len(suffix)] + suffix
            if free(name):
                return name

    def _live_views(self):
        """The view cache folders jobs show (scans opened to edit), which pruning must keep."""
        cache = os.path.realpath(self.library.cache)
        keep = set()
        for job in list(self.jobs.values()):
            with job.lock:
                folders = [s['view'] for s in job.stages]
            keep.update(os.path.basename(f) for f in folders
                        if f and os.path.dirname(os.path.realpath(f)) == cache)
        return keep

    # ------------------------------------------------------------ the library's view files

    def prepare(self, scan, background=False):
        """Queue making scan's view files, or join the build already queued. None when they're
        made already (or, in the background, when the scan is too big to do unasked)."""
        key = scan.key
        if not key:
            raise HttpError(409, 'This scan has no point cloud to show')
        folder = os.path.join(self.library.cache, key)
        priority = 1 if background else 0
        with self.lock:
            build = self.builds.get(key)
            if build and build.state in ('queued', 'running'):
                if priority < build.priority:
                    build.priority = priority
                    self.build_queue.put((priority, next(self.build_seq), build))
                return build
            if os.path.isfile(os.path.join(folder, 'view.json')):
                return None
            if background and (build or os.path.getsize(scan.cloud) > library.BACKGROUND_MAX):
                return build  # a failed one isn't tried again unasked
            labels = [f'--label={label}' for label in scan.labels()] if scan.report else []
            walls = [f'--walls={scan.walls}'] if scan.walls else []
            tmp = f'{folder}.part{os.getpid()}'
            cmd = [sys.executable, os.path.join(HERE, 'viewdata.py'), 'build', '--json',
                   *walls, *labels, '--', scan.cloud, tmp]
            build = Build(key, cmd, tmp, folder, priority)
            self._queue(build)
        return build

    def _queue(self, build):
        """The caller holds self.lock."""
        self.builds[build.key] = build
        self.build_queue.put((build.priority, next(self.build_seq), build))
        if self.builder is None:
            self.builder = threading.Thread(target=self._builder, daemon=True)
            self.builder.start()

    def _publish_folder(self, scan, spacing):
        """The copies' cache folder: named by the scan's view key, publish.py's format (so copies
        made by an older publish.py are made again, not served) and the spacing asked for (the
        manifest says the one used, coarser if that kept too many points)."""
        key = scan.key
        if not key:
            raise HttpError(409, 'This scan has no point cloud to publish')
        return os.path.join(self.publish_cache, f'{key}-f{publish.FORMAT}-s{spacing}')

    @staticmethod
    def _manifest(folder):
        """The folder's manifest.json if it's complete and of the current format, else None."""
        try:
            with open(os.path.join(folder, 'manifest.json'), encoding='utf-8') as f:
                manifest = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(manifest, dict) or manifest.get('format') != publish.FORMAT:
            return None
        return manifest

    def publish(self, scan, spacing):
        """Queue making scan's copies to publish (publish.py prepare), ahead of the view builds,
        or join the one already queued. None when they're made already."""
        folder = self._publish_folder(scan, spacing)
        key = 'publish:' + os.path.basename(folder)
        with self.lock:
            build = self.builds.get(key)
            if build and build.state in ('queued', 'running'):
                return build
            if self._manifest(folder) is not None:
                return None
            # Anything else there (an older format's copies) is made again.
            shutil.rmtree(folder, ignore_errors=True)
            labels = [f'--label={label}' for label in scan.labels()] if scan.report else []
            walls = [f'--walls={scan.walls}'] if scan.walls else []
            raw = self._raw_made(scan, folder)
            raw = [f'--raw-from={raw}'] if raw else []
            tmp = f'{folder}.part{os.getpid()}'
            cmd = [sys.executable, os.path.join(HERE, 'publish.py'), 'prepare', '--json',
                   f'--spacing={spacing}', f'--name={scan.name()}', *walls, *labels, *raw, '--',
                   scan.cloud, tmp]
            build = Build(key, cmd, tmp, folder, 0, 'publish', 'manifest.json')
            self._queue(build)
        return build

    def _raw_made(self, scan, folder):
        """raw.laz made already for another spacing of the same scan (the same cloud, so every
        point is the same), for publish.py to reuse; None if there's none."""
        prefix = os.path.basename(folder).rsplit('-s', 1)[0] + '-s'
        try:
            names = sorted(os.listdir(self.publish_cache))
        except OSError:
            return None
        for name in names:
            other = os.path.join(self.publish_cache, name)
            raw = os.path.join(other, 'raw.laz')
            if (name.startswith(prefix) and '.part' not in name and other != folder
                    and os.path.isfile(raw) and self._manifest(other) is not None):
                return raw
        return None

    def publish_state(self, scan, spacing):
        """The preparation's status, with the manifest once it's made, or {'state': 'none'}."""
        folder = self._publish_folder(scan, spacing)
        build = self.builds.get('publish:' + os.path.basename(folder))
        if build and build.state in ('queued', 'running'):
            return build.status()
        manifest = self._manifest(folder)
        if manifest is not None:
            try:
                os.utime(folder)  # so the cache keeps the copies used most recently
            except OSError:
                pass
            return {'state': 'done', 'progress': 1.0, 'error': None,
                    'log': build.status()['log'] if build else None, 'manifest': manifest}
        if build is None or build.state == 'done':  # done, then pruned
            return {'state': 'none'}
        return build.status()

    def publish_file(self, scan, spacing, name):
        """One of the files made to publish scan, or None if it hasn't been made (by this
        publish.py's format)."""
        folder = self._publish_folder(scan, spacing)
        path = os.path.join(folder, name)
        if name not in PUBLISH_FILES or not os.path.isfile(path):
            return None
        return path if self._manifest(folder) is not None else None

    def cancel_publish(self, scan, spacing):
        self.cancel_build('publish:' + os.path.basename(self._publish_folder(scan, spacing)))

    def _builder(self):
        while True:
            priority, _, build = self.build_queue.get()
            if build.state != 'queued' or priority != build.priority:
                continue  # cancelled, or queued again sooner
            if priority and any(j.state == 'running' for j in list(self.jobs.values())):
                # Thumbnails wait while a merge or finishing step needs the computer.
                time.sleep(2)
                self.build_queue.put((priority, next(self.build_seq), build))
                continue
            shutil.rmtree(build.tmp, ignore_errors=True)  # left by a crash
            with build.lock:
                if build.state != 'queued':
                    continue
                build.state = 'running'
                nice = ['nice', '-n', '10'] if shutil.which('nice') else []
                build.proc = _spawn(nice + build.cmd)
            self._follow(build, build.proc, build.task,
                         lambda done: _place(build.tmp, build.folder, build.made))
            if build.state == 'done':
                keep = {os.path.basename(build.folder)}
                if build.task == 'publish':
                    library.prune(self.publish_cache, PUBLISH_LIMIT, keep)
                else:
                    self.library.prune(keep | self._live_views())
            else:
                shutil.rmtree(build.tmp, ignore_errors=True)

    def cancel_build(self, key):
        with self.lock:
            build = self.builds.get(key)
        if build is None:
            return
        with build.lock:
            if build.state == 'running':
                _kill(build.proc)
            if build.state in ('queued', 'running'):
                build.state, build.error = 'cancelled', None

    def close(self):
        for job in [*self.jobs.values(), *self.builds.values()]:
            if job.proc and job.proc.poll() is None:
                _kill(job.proc)
        shutil.rmtree(self.tmp, ignore_errors=True)
        for d in self.extra_dirs:
            shutil.rmtree(d, ignore_errors=True)


def _place(tmp, folder, made='view.json'):
    """Move a finished build into place (another server may have made the same one)."""
    try:
        os.rename(tmp, folder)
    except OSError:
        if not os.path.isfile(os.path.join(folder, made)):
            raise


def _spawn(cmd):
    """A step's subprocess: JSON events on stdout, in its own process group so it can be
    cancelled with everything it started."""
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, bufsize=1,
                            start_new_session=True)


def _kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


def _level(value):
    """The levelling the page sends ({up: [x, y, z], from}), checked; None for none."""
    if value is None:
        return None
    try:
        up = [float(v) for v in value['up']]
        length = math.sqrt(sum(v * v for v in up))
    except (TypeError, KeyError, ValueError):
        raise HttpError(400, 'Bad levelling')
    if len(up) != 3 or not math.isfinite(length) or length < 1e-6:
        raise HttpError(400, 'Bad levelling')
    source = value.get('from')
    return {'up': [v / length for v in up], 'from': source if source in ('points', 'saved') else 'points'}


def _markers(value):
    """The markers the page sends ([{name, note, p: [x, y, z], photos: [name]}]), checked. photos
    (the names this server gave them) is left out when there are none."""
    if not value:
        return []
    if not isinstance(value, list) or len(value) > 2000:
        raise HttpError(400, 'Bad markers')
    out = []
    for m in value:
        try:
            p = [float(v) for v in m['p']]
            name = str(m.get('name') or '').strip()[:60] or 'Marker'
            note = str(m.get('note') or '').strip()[:500]
            photos = m.get('photos') or []
        except (TypeError, KeyError, ValueError, AttributeError):
            raise HttpError(400, 'Bad markers')
        if len(p) != 3 or not all(math.isfinite(v) for v in p):
            raise HttpError(400, 'Bad markers')
        if not isinstance(photos, list) or len(photos) > MARKER_PHOTOS or not all(
                isinstance(n, str) and library.PHOTO.match(n) for n in photos):
            raise HttpError(400, 'Bad marker photos')
        out.append({'name': name, 'note': note, 'p': p,
                    **({'photos': list(dict.fromkeys(photos))} if photos else {})})
    return out


def _spacing(value, text=False):
    """The small copy's point spacing: centimetres from 0.5 to 100, to the millimetre (the page
    sends a JSON number, the query string text)."""
    spacing = publish.parse_spacing(value) if text or not isinstance(value, str) else None
    if spacing is None:
        raise HttpError(400, 'Spacing must be a number of centimetres from 0.5 to 100, to the '
                             'millimetre')
    return spacing


def _attachment(name):
    """Content-Disposition to save a file as name: an ASCII name for old browsers, and the real
    one (RFC 6266), so any name fits in a header."""
    plain = re.sub(r'[^\x20-\x7e]|["\\]', '_', name)
    return f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name, safe='')}"


def _text(value, most):
    """A free-text field from the page: a string, trimmed and capped."""
    return value.strip()[:most] if isinstance(value, str) else ''


def _safe_name(label):
    """A file name for an upload: the label's last part, with only safe characters."""
    name = re.sub(r'[^A-Za-z0-9._-]', '_', label.replace('\\', '/').rsplit('/', 1)[-1])
    return name.lstrip('.') or 'scan'


class Handler(BaseHTTPRequestHandler):
    server_version = 'map_merge'
    protocol_version = 'HTTP/1.1'
    app = None  # set by serve()

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        self._handle()

    def do_HEAD(self):
        self._handle()

    def do_POST(self):
        self._handle()

    def do_PUT(self):
        self._handle()

    def do_DELETE(self):
        self._handle()

    def _handle(self):
        try:
            self._route()
        except HttpError as e:
            self.close_connection = True  # an unread request body must not be parsed as a request
            self._send(e.code, {'error': str(e)})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:  # report it rather than drop the connection
            self.close_connection = True
            self._send(500, {'error': f'{type(e).__name__}: {e}'})

    def _send(self, code, body=b'', ctype='application/json', headers=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _send_file(self, path, ctype, headers=(), cache='no-store'):
        size = os.path.getsize(path)
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', cache)
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            with open(path, 'rb') as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)

    def _web(self, parts):
        """The interface's files. Any other path is one of the app's own pages, which all start
        from index.html (with this run's token in it)."""
        root = os.path.realpath(WEB)
        if parts and parts != ['index.html']:
            path = os.path.realpath(os.path.join(root, *parts))
            if path.startswith(root + os.sep) and os.path.isfile(path):
                # Names under _app/immutable change whenever their contents do.
                immutable = parts[:2] == ['_app', 'immutable']
                return self._send_file(path, MIME.get(os.path.splitext(path)[1],
                                                      'application/octet-stream'),
                                       cache='max-age=31536000, immutable' if immutable
                                       else 'no-store')
            if '.' in parts[-1]:
                raise HttpError(404, 'Not found')
        try:
            with open(os.path.join(root, 'index.html'), encoding='utf-8') as f:
                page = f.read().replace('__TOKEN__', self.app.token)
        except FileNotFoundError:
            return self._send(503, NOT_BUILT, MIME['.txt'])
        return self._send(200, page, MIME['.html'])

    def _route(self):
        app = self.app
        if self.headers.get('Host', '') not in (f'127.0.0.1:{app.port}', f'localhost:{app.port}'):
            raise HttpError(403, 'Wrong host')
        url = urlsplit(self.path)
        parts = [unquote(p) for p in url.path.split('/') if p]
        query = parse_qs(url.query)
        get = self.command in ('GET', 'HEAD')

        if get and (not parts or parts[0] != 'api'):
            return self._web(parts)
        if not parts or parts[0] != 'api':
            raise HttpError(404, 'Not found')

        token = self.headers.get('X-Token') or (query.get('t', [''])[0] if get else '')
        if not secrets.compare_digest(token, app.token):
            raise HttpError(403, 'Bad token; reload the page')
        api = parts[1:]

        if api == ['jobs'] and self.command == 'POST':
            return self._send(200, {'id': app.new_job().id})
        if api and api[0] == 'library':
            return self._library(api[1:], query, get)
        if len(api) < 2 or api[0] != 'jobs':
            raise HttpError(404, 'Not found')
        job = app.job(api[1])
        rest = api[2:]

        if rest == [] and get:
            since = int(query.get('since', ['0'])[0] or 0)
            return self._send(200, {**job.status(max(since, 0)), 'out_root': app.out_root})
        if len(rest) == 2 and rest[0] == 'files' and ID.match(rest[1]):
            if self.command == 'PUT':
                return self._upload(job, rest[1])
            if self.command == 'DELETE':
                return self._remove(job, rest[1])
        if (len(rest) == 3 and rest[0] == 'files' and ID.match(rest[1]) and rest[2] == 'path'
                and self.command == 'PUT'):
            return self._upload_path(job, rest[1])
        if rest == ['run'] and self.command == 'POST':
            opts = self._json_body()
            try:
                voxel = float(opts.get('voxel') or 0)
                min_overlap = float(opts.get('min_overlap', 5))
                resolution = float(opts.get('resolution', 0.02))
            except (TypeError, ValueError):
                raise HttpError(400, 'Settings must be numbers')
            if not (0 <= voxel <= 5 and 0 <= min_overlap <= 100 and 0 <= resolution <= 1):
                raise HttpError(400, 'Settings out of range')
            order = opts.get('order') or []
            if not isinstance(order, list) or not all(isinstance(f, str) for f in order):
                raise HttpError(400, 'Bad file order')
            app.start(job, order, voxel, min_overlap, resolution)
            return self._send(200, {'ok': True})
        if rest == ['cancel'] and self.command == 'POST':
            app.cancel(job)
            return self._send(200, {'ok': True})
        if rest == ['trim'] and self.command == 'POST':
            strength = self._json_body().get('strength', 'normal')
            if strength not in STRENGTHS:
                raise HttpError(400, f"Strength must be {', '.join(STRENGTHS)}")
            app.trim(job, strength)
            return self._send(200, {'ok': True})
        if rest == ['walls'] and self.command == 'POST':
            detail = self._json_body().get('detail', 'normal')
            if detail not in DETAILS:
                raise HttpError(400, f"Detail must be {', '.join(DETAILS)}")
            app.walls(job, detail)
            return self._send(200, {'ok': True})
        if rest == ['undo'] and self.command == 'POST':
            app.undo(job)
            return self._send(200, {'ok': True})
        if rest == ['photos'] and self.command == 'POST':
            return self._add_photo(job)
        if len(rest) == 2 and rest[0] == 'photos' and get:
            path = job.photo(rest[1])
            if path is None:
                raise HttpError(404, 'No such photo')
            return self._send_file(path, library.PHOTO_TYPES[os.path.splitext(path)[1]],
                                   cache=PHOTO_CACHE)
        if rest == ['save'] and self.command == 'POST':
            body = self._json_body()
            name = body.get('name')
            app.save(job, name if isinstance(name, str) else '', _level(body.get('level')),
                     _markers(body.get('markers')), _text(body.get('cave'), 80),
                     _text(body.get('notes'), 2000))
            return self._send(200, {'ok': True})
        if rest in (['view.json'], ['view.bin']) and get:
            with job.lock:
                view = job.view
            if view is None:
                raise HttpError(404, 'Nothing to show yet')
            name = rest[0]
            return self._send_file(os.path.join(view, name), 'application/json'
                                   if name.endswith('.json') else 'application/octet-stream')
        if rest == ['removed.bin'] and get:
            with job.lock:
                stage = job.stage()
            if stage['kind'] != 'trim':
                raise HttpError(404, 'Nothing trimmed')
            return self._send_file(os.path.join(stage['dir'], 'removed.bin'),
                                   'application/octet-stream')
        if rest in (['mesh.json'], ['mesh.bin']) and get:
            with job.lock:
                walls = job.stage()['walls']
                folder = walls[-1]['dir'] if walls else None
            if folder is None:
                raise HttpError(404, 'No walls made')
            return self._send_file(os.path.join(folder, rest[0]), 'application/json'
                                   if rest[0].endswith('.json') else 'application/octet-stream')
        if len(rest) == 2 and rest[0] == 'download' and rest[1] in DOWNLOADS and get:
            with job.lock:
                out_dir = (job.result or {}).get('out_dir')
            if not out_dir or not os.path.isfile(os.path.join(out_dir, rest[1])):
                raise HttpError(404, 'No merged file to download')
            return self._send_file(os.path.join(out_dir, rest[1]), DOWNLOADS[rest[1]],
                                   [('Content-Disposition', f'attachment; filename="{rest[1]}"')])
        if rest == ['reveal'] and self.command == 'POST':
            what = self._json_body().get('what', 'merge')
            with job.lock:
                out_dir = ((job.saved or {}) if what == 'final' else (job.result or {})).get(
                    'dir' if what == 'final' else 'out_dir')
            if not out_dir or not os.path.isdir(out_dir):
                raise HttpError(404, 'No output folder')
            subprocess.Popen(['xdg-open', out_dir], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return self._send(200, {'ok': True})
        raise HttpError(404, 'Not found')

    def _library(self, rest, query, get):
        """The Scans page. Nothing here writes inside out_root but a scan's Info (_info): prepare
        writes only to the view cache, and edit makes a job (in the server's temporary folder)
        whose save is a new scan."""
        app = self.app
        lib = app.library
        if rest == [] and get:
            scans = []
            for scan in lib.refresh():
                s = scan.summary(lib.cache)
                if s['viewable'] and not s['ready']:
                    build = app.prepare(scan, background=True)
                    s['building'] = build.state if build else None
                scans.append(s)
            return self._send(200, {'root': app.out_root, 'scans': scans})
        scan = lib.get(rest[0]) if rest else None
        if scan is None:
            raise HttpError(404, 'No such scan: it may have been moved or deleted')
        rest = rest[1:]
        if rest == [] and get:
            build = app.builds.get(scan.key)
            return self._send(200, {**scan.details(lib.cache),
                                    'build': build.status() if build else None})
        if rest == ['prepare'] and self.command == 'POST':
            build = app.prepare(scan)
            return self._send(200, build.status() if build else {'state': 'done'})
        if rest == ['build'] and get:
            build = app.builds.get(scan.key)
            if build is None:
                ready = lib.view_file(scan, 'view.json') is not None
                return self._send(200, {'state': 'done' if ready else 'none'})
            return self._send(200, build.status())
        if rest == ['cancel'] and self.command == 'POST':
            app.cancel_build(scan.key)
            return self._send(200, {'ok': True})
        if rest == ['edit'] and self.command == 'POST':
            job, suggested = app.edit(scan)
            return self._send(200, {'id': job.id, 'suggested': suggested})
        if len(rest) == 1 and rest[0] in library.VIEW_FILES and get:
            path = lib.view_file(scan, rest[0])
            if path is None:
                raise HttpError(404, 'Not prepared yet' if rest[0] != 'mesh.json'
                                else 'No walls')
            ctype = MIME.get(os.path.splitext(path)[1], 'application/octet-stream')
            # A thumbnail asked for by its cache key never changes.
            same = query.get('k', [''])[0] == scan.key
            return self._send_file(path, ctype, cache='max-age=31536000, immutable'
                                   if same and rest[0] == 'thumb.png' else 'no-store')
        if len(rest) == 2 and rest[0] == 'file' and get:
            path = lib.scan_file(scan, rest[1])
            if path is None:
                raise HttpError(404, 'No such file in this scan')
            return self._send_file(path, 'application/octet-stream',
                                   [('Content-Disposition', _attachment(rest[1]))])
        if len(rest) == 2 and rest[0] == 'photos' and get:
            path = lib.photo(scan, rest[1])
            if path is None:
                raise HttpError(404, 'No such photo in this scan')
            return self._send_file(path, library.PHOTO_TYPES[os.path.splitext(path)[1]],
                                   cache=PHOTO_CACHE)
        if rest[:1] == ['publish']:
            return self._publish(scan, rest[1:], query, get)
        if rest[:1] == ['info']:
            return self._info(scan, rest[1:], get)
        if rest == ['reveal'] and self.command == 'POST':
            subprocess.Popen(['xdg-open', scan.dir], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return self._send(200, {'ok': True})
        raise HttpError(404, 'Not found')

    def _publish(self, scan, rest, query, get):
        """Making a scan's copies for the online library, in the publish cache (not out_root)."""
        app = self.app
        if rest == [] and self.command == 'POST':
            spacing = _spacing(self._json_body().get('spacing', publish.SPACING))
            build = app.publish(scan, spacing)
            return self._send(200, build.status() if build else app.publish_state(scan, spacing))
        spacing = _spacing(query.get('spacing', [str(publish.SPACING)])[0], text=True)
        if rest == [] and get:
            return self._send(200, app.publish_state(scan, spacing))
        if rest == ['cancel'] and self.command == 'POST':
            app.cancel_publish(scan, spacing)
            return self._send(200, {'ok': True})
        if len(rest) == 1 and get:
            if rest[0] not in PUBLISH_FILES:
                raise HttpError(404, 'No such file to publish')
            path = app.publish_file(scan, spacing, rest[0])
            if path is None:
                raise HttpError(404, 'No walls to publish' if rest[0].startswith('mesh.')
                                else 'Not prepared yet')
            return self._send_file(path, MIME.get(os.path.splitext(path)[1],
                                                  'application/octet-stream'))
        raise HttpError(404, 'Not found')

    def _info(self, scan, rest, get):
        """The Info tab's info.json, entrance photo and files, in the scan's own folder or, for a
        loose cloud, beside it (info.py). The page offers changing them only to whoever can edit
        (signed in, as for Edit). Each answer is the Info as it now is, with the scan's name,
        cave, notes and tags that it sets."""
        where = scaninfo.place(scan)

        def answer():
            scan.set_info(scaninfo.read(where))
            return self._send(200, {**scaninfo.state(scan), 'name': scan.name(),
                                    'cave': scan.detail('cave'), 'notes': scan.detail('notes'),
                                    'tags': scan.tags})
        if rest == [] and get:
            return answer()
        why = scaninfo.problem(scan)
        try:
            if len(rest) == 2 and rest[0] == 'files':
                return self._info_file(where, rest[1], why, answer)
            if rest == [] and self.command == 'PUT':
                body = self._json_body()
                if why:
                    raise scaninfo.InfoError(409, why)
                scaninfo.write(where, body)
                return answer()
            if rest == ['photo'] and get:
                path = None if why else scaninfo.photo_path(where)
                if path is None:
                    raise HttpError(404, 'No photo')
                return self._send_file(path, scaninfo.PHOTOS[scaninfo.read(where)['photo']])
            if rest == ['photo'] and self.command == 'PUT':
                try:
                    length = int(self.headers.get('Content-Length', ''))
                except ValueError:
                    raise HttpError(411, 'Content-Length required')
                if length > scaninfo.PHOTO_MAX:
                    raise HttpError(413, f'The photo is too big (at most '
                                         f'{scaninfo.PHOTO_MAX >> 20} MB)')
                data = self.rfile.read(length)
                if why:
                    raise scaninfo.InfoError(409, why)
                scaninfo.write_photo(where, data)
                return answer()
            if rest == ['photo'] and self.command == 'DELETE':
                if why:
                    raise scaninfo.InfoError(409, why)
                scaninfo.remove_photo(where)
                return answer()
        except scaninfo.InfoError as e:
            raise HttpError(e.code, str(e))
        raise HttpError(404, 'Not found')

    def _info_file(self, where, name, why, answer):
        """One of the files added to the Info: downloaded, added (or replaced), or taken away."""
        if self.command in ('GET', 'HEAD'):
            path = None if why else scaninfo.file_path(where, name)
            if path is None:
                raise HttpError(404, 'No such file')
            return self._send_file(path, 'application/octet-stream',
                                   [('Content-Disposition', _attachment(name))])
        if why:
            raise scaninfo.InfoError(409, why)
        if self.command == 'PUT':
            try:
                length = int(self.headers.get('Content-Length', ''))
            except ValueError:
                raise HttpError(411, 'Content-Length required')
            try:
                scaninfo.write_file(where, name, length, self.rfile.read)
            except scaninfo.InfoError:
                self.close_connection = True  # what's left of the body isn't read
                raise
            return answer()
        if self.command == 'DELETE':
            scaninfo.remove_file(where, name)
            return answer()
        raise HttpError(404, 'Not found')

    def _json_body(self):
        length = int(self.headers.get('Content-Length') or 0)
        if length > 1 << 20:
            raise HttpError(413, 'Request too large')
        try:
            body = json.loads(self.rfile.read(length) or b'{}')
        except ValueError:
            raise HttpError(400, 'Bad JSON')
        if not isinstance(body, dict):
            raise HttpError(400, 'Bad JSON')
        return body

    def _upload(self, job, fid):
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise HttpError(411, 'Content-Length required')
        label = unquote(self.headers.get('X-Label', '')).strip()[:300] or 'scan'
        name = _safe_name(label)
        ext = os.path.splitext(name)[1].lower()
        if ext not in cloudio.EXTENSIONS:
            raise HttpError(415, f"{label}: can't read {ext or 'files without an extension'}; "
                                 f"use {', '.join(e[1:].upper() for e in cloudio.EXTENSIONS)}")
        with job.lock:
            if job.state == 'running':
                raise HttpError(409, 'Wait for the merge to finish, or cancel it')
            old = job.files.pop(fid, None)
        folder = os.path.join(job.dir, 'inputs', fid)
        if old:
            shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, name)
        left = length
        with open(path, 'wb') as f:
            while left > 0:
                chunk = self.rfile.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            shutil.rmtree(folder, ignore_errors=True)
            raise HttpError(400, f'{label}: upload interrupted')
        with job.lock:
            job.files[fid] = {'label': label, 'path': path, 'size': length}
        return self._send(200, {'id': fid, 'label': label, 'size': length})

    def _add_photo(self, job):
        """A photo for a marker (WebP or JPEG, made small by the page), kept under a new name,
        which the answer gives."""
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise HttpError(411, 'Content-Length required')
        if length > scaninfo.PHOTO_MAX:
            raise HttpError(413, f'The photo is too big (at most {scaninfo.PHOTO_MAX >> 20} MB)')
        data = self.rfile.read(length)
        if len(data) < length:
            raise HttpError(400, 'Photo upload interrupted')
        ext = scaninfo.photo_ext(data)
        if not ext:
            raise HttpError(415, 'The photo must be a WebP or JPEG image')
        name = secrets.token_hex(6) + ext
        os.makedirs(job.photos, exist_ok=True)
        tmp = os.path.join(job.photos, f'.{name}.part')
        with open(tmp, 'wb') as f:
            f.write(data)
        os.replace(tmp, os.path.join(job.photos, name))
        return self._send(200, {'name': name})

    def _upload_path(self, job, fid):
        """A cloud's path file (track.py), sent after the cloud: it goes beside it, as the
        cloud's name with .path.csv."""
        try:
            length = int(self.headers.get('Content-Length', ''))
        except ValueError:
            raise HttpError(411, 'Content-Length required')
        if length > PATH_MAX:
            raise HttpError(413, 'That path file is too big')
        with job.lock:
            if job.state == 'running':
                raise HttpError(409, 'Wait for the merge to finish, or cancel it')
            cloud = (job.files.get(fid) or {}).get('path')
        if not cloud:
            raise HttpError(409, 'Upload the scan before its path')
        data = self.rfile.read(length)
        if len(data) < length:
            raise HttpError(400, 'Path upload interrupted')
        with open(os.path.splitext(cloud)[0] + library.PATH_SUFFIX, 'wb') as f:
            f.write(data)
        return self._send(200, {'ok': True})

    def _remove(self, job, fid):
        with job.lock:
            if job.state == 'running':
                raise HttpError(409, 'Wait for the merge to finish, or cancel it')
            job.files.pop(fid, None)
        shutil.rmtree(os.path.join(job.dir, 'inputs', fid), ignore_errors=True)
        return self._send(200, {'ok': True})


def make_server(out_root, port, cache=None):
    """The HTTP server and its App, on port (or any free port if that one is busy)."""
    app = App(out_root, cache)
    handler = type('BoundHandler', (Handler,), {'app': app})
    httpd = None
    for p in (port, 0):
        try:
            httpd = ThreadingHTTPServer(('127.0.0.1', p), handler)
            break
        except OSError as e:
            if p == 0:
                raise
            print(f'Port {p} is busy ({e.strerror}), so using another one.')
    httpd.daemon_threads = True
    app.port = httpd.server_address[1]
    return httpd, app


def serve(out_root, port, open_browser, preload=None):
    """Run the interface until Ctrl-C. preload: a finished merge to show (main.py --view)."""
    httpd, app = make_server(out_root, port)
    # localhost, not 127.0.0.1: Firebase's Google sign-in allows only localhost by default. The
    # server still listens on 127.0.0.1 only, and accepts either name.
    url = f'http://localhost:{app.port}/'
    if preload:
        job = app.new_job()
        job.state, job.task, job.progress, job.view = 'done', 'merge', 1.0, preload['view']
        job.result = {k: preload[k] for k in ('out_dir', 'report', 'labels', 'warnings')}
        job.stages = [{'kind': 'merge', 'points': preload['points'], 'view': preload['view'],
                       'dir': None, 'info': None, 'walls': []}]
        app.extra_dirs.append(preload['view'])
        url += f'merge#job={job.id}'
    print(f'\nScan merge interface: {url}\nPress Ctrl-C here to stop it.', flush=True)
    if open_browser:
        threading.Thread(target=webbrowser.open, args=(url,), daemon=True).start()

    # Closing the terminal or `kill` should clean up like Ctrl-C does.
    def stop(signum, frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        httpd.server_close()
        app.close()
    return 0
