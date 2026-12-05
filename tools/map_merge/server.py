"""The drop-files interface: a small web server on 127.0.0.1 that takes the dropped scan files, runs
each merge as a `main.py --json` subprocess (so it can be cancelled, and a crash can't take the
server down), and serves the result to the 3D explorer in static/.

Only this computer can reach it. API calls need the token embedded in the page, and the Host
header must be this server's own address, so other web pages can't drive it.
"""

import json
import os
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
from urllib.parse import parse_qs, unquote, urlsplit

import cloudio

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HERE, 'static')
MIME = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
        '.css': 'text/css; charset=utf-8', '.txt': 'text/plain; charset=utf-8',
        '.svg': 'image/svg+xml'}
DOWNLOADS = {'merged.pcd': 'application/octet-stream', 'merged.ply': 'application/octet-stream',
             'report.json': 'application/json'}
ID = re.compile(r'^[A-Za-z0-9_-]{1,40}$')


class HttpError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


class Job:
    """One set of dropped files and the latest merge of them."""

    def __init__(self, root):
        self.id = secrets.token_hex(6)
        self.dir = os.path.join(root, self.id)
        os.makedirs(os.path.join(self.dir, 'inputs'))
        self.files = {}         # file id -> {'label', 'path', 'size'}
        self.state = 'idle'     # idle, running, done, failed, cancelled
        self.log = []
        self.progress = 0.0
        self.error = None
        self.result = None      # the merge's 'done' event: out_dir, report, labels, warnings
        self.view = None        # folder holding view.json and view.bin
        self.proc = None
        self.run = 0
        self.lock = threading.Lock()

    def status(self, since=0):
        with self.lock:
            return {
                'id': self.id, 'state': self.state, 'progress': self.progress,
                'log': self.log[since:], 'log_total': len(self.log), 'error': self.error,
                'result': self.result, 'view': self.view is not None, 'run': self.run,
                'files': [{'id': k, 'label': f['label'], 'size': f['size']}
                          for k, f in self.files.items()],
            }


class App:
    def __init__(self, out_root):
        self.out_root = os.path.expanduser(out_root or '~/cave_maps')
        self.token = secrets.token_urlsafe(24)
        self.tmp = tempfile.mkdtemp(prefix='map_merge_')
        self.extra_dirs = []
        self.jobs = {}
        self.lock = threading.Lock()
        self.port = None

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
            job.state, job.log, job.progress = 'running', [], 0.0
            job.error = job.result = job.view = None
            job.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        stdin=subprocess.DEVNULL, text=True, bufsize=1,
                                        start_new_session=True)
            threading.Thread(target=self._follow, args=(job, job.proc, view_dir),
                             daemon=True).start()

    def _follow(self, job, proc, view_dir):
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
                    job.result = event['done']
        code = proc.wait()
        with job.lock:
            if job.proc is not proc or job.state == 'cancelled':
                return
            if code == 0 and job.result is not None:
                job.state, job.progress = 'done', 1.0
                job.view = view_dir if os.path.exists(os.path.join(view_dir, 'view.bin')) else None
            else:
                job.state = 'failed'
                if not job.error:
                    job.error = (f'The merge stopped unexpectedly (exit code {code}). '
                                 f'The log may say why.')

    def cancel(self, job):
        with job.lock:
            if job.state != 'running':
                return
            job.state = 'cancelled'
            job.log.append('Cancelled')
            _kill(job.proc)

    def close(self):
        for job in self.jobs.values():
            if job.proc and job.proc.poll() is None:
                _kill(job.proc)
        shutil.rmtree(self.tmp, ignore_errors=True)
        for d in self.extra_dirs:
            shutil.rmtree(d, ignore_errors=True)


def _kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass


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

    def _send_file(self, path, ctype, headers=()):
        size = os.path.getsize(path)
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(size))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            with open(path, 'rb') as f:
                shutil.copyfileobj(f, self.wfile, 1 << 20)

    def _route(self):
        app = self.app
        if self.headers.get('Host', '') not in (f'127.0.0.1:{app.port}', f'localhost:{app.port}'):
            raise HttpError(403, 'Wrong host')
        url = urlsplit(self.path)
        parts = [unquote(p) for p in url.path.split('/') if p]
        query = parse_qs(url.query)
        get = self.command in ('GET', 'HEAD')

        if get and parts in ([], ['index.html']):
            with open(os.path.join(STATIC, 'index.html'), encoding='utf-8') as f:
                page = f.read().replace('__TOKEN__', app.token)
            return self._send(200, page, MIME['.html'])
        if get and parts and parts[0] == 'static':
            path = os.path.realpath(os.path.join(STATIC, *parts[1:]))
            if not path.startswith(STATIC + os.sep) or not os.path.isfile(path):
                raise HttpError(404, 'Not found')
            ext = os.path.splitext(path)[1]
            return self._send_file(path, MIME.get(ext, 'application/octet-stream'))
        if not parts or parts[0] != 'api':
            raise HttpError(404, 'Not found')

        token = self.headers.get('X-Token') or (query.get('t', [''])[0] if get else '')
        if not secrets.compare_digest(token, app.token):
            raise HttpError(403, 'Bad token; reload the page')
        api = parts[1:]

        if api == ['jobs'] and self.command == 'POST':
            return self._send(200, {'id': app.new_job().id})
        if len(api) < 2 or api[0] != 'jobs':
            raise HttpError(404, 'Not found')
        job = app.job(api[1])
        rest = api[2:]

        if rest == [] and get:
            since = int(query.get('since', ['0'])[0] or 0)
            return self._send(200, job.status(max(since, 0)))
        if len(rest) == 2 and rest[0] == 'files' and ID.match(rest[1]):
            if self.command == 'PUT':
                return self._upload(job, rest[1])
            if self.command == 'DELETE':
                return self._remove(job, rest[1])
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
        if rest in (['view.json'], ['view.bin']) and get:
            with job.lock:
                view = job.view
            if view is None:
                raise HttpError(404, 'Nothing to show yet')
            name = rest[0]
            return self._send_file(os.path.join(view, name), 'application/json'
                                   if name.endswith('.json') else 'application/octet-stream')
        if len(rest) == 2 and rest[0] == 'download' and rest[1] in DOWNLOADS and get:
            with job.lock:
                out_dir = (job.result or {}).get('out_dir')
            if not out_dir or not os.path.isfile(os.path.join(out_dir, rest[1])):
                raise HttpError(404, 'No merged file to download')
            return self._send_file(os.path.join(out_dir, rest[1]), DOWNLOADS[rest[1]],
                                   [('Content-Disposition', f'attachment; filename="{rest[1]}"')])
        if rest == ['reveal'] and self.command == 'POST':
            with job.lock:
                out_dir = (job.result or {}).get('out_dir')
            if not out_dir or not os.path.isdir(out_dir):
                raise HttpError(404, 'No output folder')
            subprocess.Popen(['xdg-open', out_dir], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True)
            return self._send(200, {'ok': True})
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

    def _remove(self, job, fid):
        with job.lock:
            if job.state == 'running':
                raise HttpError(409, 'Wait for the merge to finish, or cancel it')
            job.files.pop(fid, None)
        shutil.rmtree(os.path.join(job.dir, 'inputs', fid), ignore_errors=True)
        return self._send(200, {'ok': True})


def serve(out_root, port, open_browser, preload=None):
    """Run the interface until Ctrl-C. preload: a finished merge to show (main.py --view)."""
    app = App(out_root)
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
    url = f'http://127.0.0.1:{app.port}/'
    if preload:
        job = app.new_job()
        job.state, job.progress, job.view = 'done', 1.0, preload['view']
        job.result = {k: preload[k] for k in ('out_dir', 'report', 'labels', 'warnings')}
        app.extra_dirs.append(preload['view'])
        url += f'#job={job.id}'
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
