#!/usr/bin/env python3
"""The rig's button and status display.

A press of the waterproof button on the SBC's GPIO starts a recording (scripts/livox/record.sh,
or slam.sh with --mode slam); another press stops it. Every second, and on every change, the
rig's state goes to the ESP32's round display (display/ in this repo) as one JSON line over the
SBC's UART.

    scripts/rig/rig.py [--button GPIO4_A5] [--serial /dev/ttyS8] [--mode record|slam]

scripts/rig/setup.sh runs it as the cave-rig systemd service. On a laptop, `--button key` makes
Enter the button and `--serial /dev/ttyACM0` feeds a display plugged in by USB (`-` prints the
lines instead).

The line (sizes in MB, rate in kB/s, t and hold in s, left in minutes):
  {"v":1,"state":"rec","mode":"record","t":754,"hold":0,"size":3210,"rate":4170,"free":812345,
   "total":953869,"left":3245,"lidar":1,"temp":47.5,"n":3,"msg":"","warn":""}
state   idle, starting, rec, stopping, error, or off (the service stopped: the rig is shutting down)
t,size  the recording so far; in idle and error, the last one's
hold    seconds the rig should still be held still, so SLAM can measure gravity and the IMU
left    minutes of recording the SSD has room for
lidar   the lidar port's Ethernet link: 1 up, 0 down, -1 no such port
temp    the hottest thermal zone in degrees C, or null
n       recordings since the service started
msg     why it stopped (error); warn: a problem that hasn't stopped it
"""

import argparse
import collections
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import termios
import threading
import time
import tty
from datetime import datetime
from glob import glob
from pathlib import Path

LIVOX = Path(__file__).resolve().parent.parent / 'livox'
MACHINE = LIVOX.parent / 'machine.sh'

NOMINAL_RATE = 15e9 / 3600  # B/s: what the Mid-360S records (README), until we've measured it
DATA_BYTES = 1 << 20      # a session with this much data is recording, not still starting
START_TIMEOUT = 90        # s without data before giving up on a start (record.sh retries ~20 s)
STALL = 10                # s without the session growing before warning of no data
HOLD = 10                 # s to hold the rig still at the start (README: "~10 s")
MIN_FREE = 2e9            # B: below this, stop recording (and don't start) so the bag closes cleanly
LOW_FREE = 10e9           # B: below this, warn
HOT = 80                  # deg C: warn (the RK3576 throttles at 85)
STOP_TIMEOUT = {'record': 30, 'slam': 150}  # s; slam.sh saves the map first (it allows 120 s)
DEBOUNCE = 0.03           # s the button must be steady
REPEAT = 1.0              # s after a press during which another is ignored (a bounce or a slip)
MEASURE_EVERY = 1.0       # s between looks at the disk, the lidar port and the temperature
FIND_PORT = 5.0           # s between looks for the lidar on another port, while it has no link

# What record.sh and slam.sh say when they fail, shortened to fit the display.
REASONS = (
    ('No Ethernet link', 'LiDAR not connected'),
    ('No lidar found', 'LiDAR not found'),
    ('bind failed', 'LiDAR port busy'),
    ("isn't built", 'Software not installed'),
    ('Not authorized', 'Network not allowed'),
    ('activation failed', 'Network setup failed'),
    ('No bag was written', 'Nothing recorded'),
)


def log(*parts):
    print(*parts, file=sys.stderr, flush=True)


def reason(lines, fallback):
    """The display's wording for the newest failure record.sh or slam.sh printed."""
    for line in reversed(lines):
        for needle, short in REASONS:
            if needle in line:
                return short
    return fallback


def dir_size(path):
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += os.stat(os.path.join(root, name)).st_size
            except OSError:
                pass  # rotated away between listing and stat
    return total


def lidar_port():
    """The Ethernet port the lidar is on, found as the livox scripts find it."""
    found = subprocess.run(['bash', '-c', 'source "$1"; machine_lidar_port', '-', str(MACHINE)],
                           capture_output=True, text=True).stdout.strip()
    return found or 'eno2'


def stay_awake():
    """Keeps the computer from sleeping when idle until rig.py ends: env.sh's livox_stay_awake
    (which says why a laptop lid needs more)."""
    try:
        subprocess.Popen(['systemd-inhibit', '--what=sleep:idle', '--who=Cave mapping',
                          '--why=Waiting for the record button', '--mode=block',
                          'tail', f'--pid={os.getpid()}', '-f', '/dev/null'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)  # Ctrl-C mustn't end it before rig.py has saved
    except OSError:
        pass  # no systemd: nothing to keep awake


def link_up(iface):
    try:
        return 1 if Path(f'/sys/class/net/{iface}/carrier').read_text().strip() == '1' else 0
    except OSError:  # no such port, or it's down (carrier can't be read on a down port)
        return 0 if Path(f'/sys/class/net/{iface}').exists() else -1


def temperature():
    temps = []
    for zone in glob('/sys/class/thermal/thermal_zone*/temp'):
        try:
            t = int(Path(zone).read_text()) / 1000
        except (OSError, ValueError):
            continue
        if 0 < t < 150:  # some zones report placeholders
            temps.append(t)
    return max(temps, default=None)


class Button:
    """Turns a level (True = pressed) into one True per press, once it has been steady."""

    def __init__(self, read):
        self.read = read
        self.level = self.stable = False
        self.since = 0.0

    def poll(self, now):
        level = self.read()
        if level != self.level:
            self.level, self.since = level, now
        elif level != self.stable and now - self.since >= DEBOUNCE:
            self.stable = level
            return level
        return False


class KeyButton:
    """Enter on stdin is the button: for trying the service at a desk."""

    def __init__(self):
        self.presses = 0
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for _ in sys.stdin:
            self.presses += 1

    def poll(self, now):
        if self.presses:
            self.presses -= 1
            return True
        return False


class NoButton:
    def poll(self, now):
        return False


def gpio_reader(spec):
    """A function that reads the button on GPIO line `spec`: True while it's pressed.

    spec is a line name (GPIO4_A5, as FriendlyElec labels the NanoPi's header) or CHIP:OFFSET
    (gpiochip4:5). The button joins the pin to ground; the pin's pull-up holds it high otherwise.
    A Rockchip name the kernel hasn't labelled is found by number: GPIO4_A5 is line 0*8+5 of the
    chip labelled gpio4.
    """
    import gpiod  # python3-libgpiod: version 1 on Ubuntu 24.04, 2 on newer systems

    chip, offset = None, None
    if ':' in spec:
        chip, offset = spec.rsplit(':', 1)
        chip, offset = (f'/dev/gpiochip{chip}' if chip.isdigit() else chip), int(offset)
        if not chip.startswith('/'):
            chip = f'/dev/{chip}'
    rockchip = re.fullmatch(r'GPIO(\d)_([A-D])([0-7])', spec, re.I)
    if rockchip:
        rockchip_chip = f'gpio{rockchip[1]}'
        rockchip_offset = 'ABCD'.index(rockchip[2].upper()) * 8 + int(rockchip[3])

    if hasattr(gpiod, 'request_lines'):  # libgpiod 2
        from gpiod.line import Bias, Direction, Value
        chips = sorted(glob('/dev/gpiochip*'), key=lambda p: int(re.sub(r'\D', '', p) or 0))
        for path in chips if chip is None else ():
            try:
                with gpiod.Chip(path) as c:
                    try:
                        chip, offset = path, c.line_offset_from_id(spec)
                        break
                    except (OSError, ValueError):  # not on this chip
                        pass
                    if rockchip and c.get_info().label == rockchip_chip:
                        chip, offset = path, rockchip_offset
            except OSError as e:
                log(f'Skipping {path}: {e}')
        if chip is None or offset is None:
            raise LookupError(f'no GPIO line {spec} (gpioinfo lists them)')
        request = gpiod.request_lines(chip, consumer='cave-rig', config={
            offset: gpiod.LineSettings(direction=Direction.INPUT, bias=Bias.PULL_UP)})
        return lambda: request.get_value(offset) == Value.INACTIVE

    # libgpiod 1
    if chip is not None:
        line = gpiod.Chip(chip, gpiod.Chip.OPEN_BY_PATH).get_line(offset)
    else:
        line = gpiod.find_line(spec)
        if line is None and rockchip:
            line = gpiod.Chip(rockchip_chip, gpiod.Chip.OPEN_BY_LABEL).get_line(rockchip_offset)
        if line is None:
            raise LookupError(f'no GPIO line {spec} (gpioinfo lists them)')
    line.request(consumer='cave-rig', type=gpiod.LINE_REQ_DIR_IN,
                 flags=gpiod.LINE_REQ_FLAG_BIAS_PULL_UP)
    return lambda: line.get_value() == 0


def make_button(spec):
    if spec == 'none':
        return NoButton()
    if spec == 'key':
        return KeyButton()
    try:
        return Button(gpio_reader(spec))
    except Exception as e:  # noqa: BLE001 - no button must not mean no display
        log(f'No button: {e}. Carrying on without one.')
        return NoButton()


class Link:
    """Writes lines to the display's serial port, reopening it if it goes away."""

    def __init__(self, port, baud):
        self.port, self.baud = port, baud
        self.fd = None
        self.retry = 0.0

    def _open(self):
        fd = os.open(self.port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        attrs = termios.tcgetattr(fd)
        tty.cfmakeraw(attrs)
        attrs[2] |= termios.CLOCAL | termios.CREAD
        attrs[4] = attrs[5] = getattr(termios, f'B{self.baud}')
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        return fd

    def send(self, message):
        line = json.dumps(message, separators=(',', ':')) + '\n'
        if self.port == '-':
            sys.stdout.write(line)
            sys.stdout.flush()
            return
        if self.port == 'none':
            return
        now = time.monotonic()
        if self.fd is None:
            if now < self.retry:
                return
            try:
                self.fd = self._open()
                log(f'Display: {self.port} at {self.baud} baud')
            except OSError as e:
                log(f'Display: can\'t open {self.port}: {e}. Retrying every 10 s.')
                self.retry = now + 10
                return
        try:
            os.write(self.fd, line.encode())
        except BlockingIOError:
            pass  # the UART is backed up: drop this one, the next comes in a second
        except OSError as e:
            log(f'Display: {self.port}: {e}')
            os.close(self.fd)
            self.fd = None


class Recorder:
    """One run of record.sh or slam.sh, in its own process group, its output kept for errors."""

    def __init__(self, cmd, session):
        self.session = session
        self.lines = collections.deque(maxlen=50)
        log('Starting:', ' '.join(cmd))
        self.proc = subprocess.Popen(
            cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            start_new_session=True, text=True, errors='replace', bufsize=1)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        for line in self.proc.stdout:
            line = line.rstrip()
            self.lines.append(line)
            log(f'  | {line}')

    def signal(self, sig):
        try:
            os.killpg(self.proc.pid, sig)
        except ProcessLookupError:
            pass

    def kill(self):
        """Last resort: the launch runs in a session of its own, so killpg misses it."""
        self.signal(signal.SIGKILL)
        subprocess.run(['pkill', '-KILL', '-f', re.escape(str(self.session))], check=False)

    def poll(self):
        return self.proc.poll()


def livox_command(mode, session, lidar_ip=''):
    if mode == 'slam':
        cmd = [str(LIVOX / 'slam.sh'), '-o', str(session), '--record', 'rviz:=false']
    else:
        cmd = [str(LIVOX / 'record.sh'), '-o', str(session)]
    return cmd[:1] + ([lidar_ip] if lidar_ip else []) + cmd[1:]


class Rig:
    """The recording state machine and everything the display shows."""

    def __init__(self, maps, mode='record', command=None, iface=None):
        """iface: the lidar's Ethernet port; None: find it, and look again while it has no link."""
        self.maps = Path(maps)
        self.maps.mkdir(parents=True, exist_ok=True)
        self.mode = mode
        self.command = command or (lambda session: livox_command(mode, session))
        self.find_port = iface is None
        self.iface = iface or lidar_port()
        self.port_found_at = -FIND_PORT
        self.state = 'idle'
        self.msg = ''
        self.recorder = None
        self.session = None
        self.count = 0
        self.pressed_at = -REPEAT
        self.started = self.rec_at = self.stop_at = self.end_at = 0.0
        self.stop_reason = ''
        self.size = 0
        self.grew_at = 0.0
        self.samples = collections.deque()  # (time, size) over the last few seconds
        self.rate = 0.0
        self.last_t = self.last_size = 0  # the last recording's, shown while idle
        self.last_rate = 0.0  # its average
        self.measured_at = -1.0
        self.free = self.total = 0
        self.lidar = -1
        self.temp = None
        self.syncing = None
        self.escalated = 0
        self.measure(0.0)

    def press(self, now):
        if now - self.pressed_at < REPEAT:
            return False
        self.pressed_at = now
        if self.state in ('idle', 'error'):
            self.start(now)
        elif self.state in ('starting', 'rec'):
            self.stop(now)
        else:
            return False  # stopping: it's saving, let it finish
        return True

    def start(self, now):
        self.measure(now)
        self.msg, self.stop_reason = '', ''
        if self.free < MIN_FREE:
            self.state, self.msg = 'error', 'SSD full'
            return
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        session = self.maps / f'livox_{stamp}'
        n = 1
        while session.exists():
            n += 1
            session = self.maps / f'livox_{stamp}_{n}'
        self.session = session
        self.size, self.samples, self.rate = 0, collections.deque(), 0.0
        self.started = self.grew_at = now
        self.rec_at = self.end_at = 0.0
        try:
            self.recorder = Recorder(self.command(session), session)
        except OSError as e:
            log(f'Can\'t start: {e}')
            self.state, self.msg = 'error', 'Can\'t start recorder'
            return
        self.state = 'starting'

    def stop(self, now, why=''):
        if self.recorder is None or self.state == 'stopping':
            return
        log(f'Stopping{": " + why if why else ""}')
        self.stop_reason = why
        self.state, self.stop_at, self.escalated = 'stopping', now, 0
        if self.rec_at:
            self.end_at = now
        self.recorder.signal(signal.SIGINT)  # what Ctrl-C does: record.sh closes the bag

    def update(self, now):
        """Advance the state machine; True if the display should hear about it now."""
        before = (self.state, self.msg)
        if self.recorder is not None:
            code = self.recorder.poll()
            if code is not None:
                self._ended(now, code)
            elif self.state == 'stopping':
                waited = now - self.stop_at
                limit = STOP_TIMEOUT.get(self.mode, 30)
                if waited >= limit + 10 and self.escalated < 2:
                    log('It still hasn\'t stopped: killing it')
                    self.recorder.kill()
                    self.escalated = 2
                elif waited >= limit and self.escalated < 1:
                    log('It hasn\'t stopped: sending SIGTERM')
                    self.recorder.signal(signal.SIGTERM)
                    self.escalated = 1
        if self.syncing is not None and not self.syncing.is_alive():
            self.syncing = None
            self.state = 'error' if self.msg else 'idle'
        if now - self.measured_at >= MEASURE_EVERY:
            self.measure(now)
            self._watch(now)
        return (self.state, self.msg) != before

    def _ended(self, now, code):
        lines = list(self.recorder.lines)
        self.recorder = None
        log(f'Recorder exited with {code}')
        self.measure(now)
        if self.rec_at:
            self.end_at = self.end_at or now
            self.last_t, self.last_size = self.end_at - self.rec_at, self.size
            self.last_rate = self.size / max(self.last_t, 1)
        if self.state == 'stopping':
            self.msg = self.stop_reason  # asked to stop: only our own reason is an error
        elif self.state == 'starting':
            self.msg = reason(lines, f'Couldn\'t start ({code})')
        else:
            self.msg = reason(lines, 'Recording stopped')
        # Flush it to the SSD before anyone pulls the battery; show 'stopping' until then.
        self.state = 'stopping'
        self.syncing = threading.Thread(target=os.sync, daemon=True)
        self.syncing.start()

    def _watch(self, now):
        if self.state == 'starting':
            if self.size >= DATA_BYTES:
                self.state, self.rec_at = 'rec', now
                self.count += 1
            elif now - self.started > START_TIMEOUT:
                self.stop(now, 'No LiDAR data')
        elif self.state == 'rec' and self.free < MIN_FREE:
            self.stop(now, 'SSD full')

    def measure(self, now):
        self.measured_at = now
        try:
            usage = shutil.disk_usage(self.maps)
            self.free, self.total = usage.free, usage.total
        except OSError:
            self.free = self.total = 0
        self.lidar = link_up(self.iface)
        if self.lidar != 1 and self.find_port and now - self.port_found_at >= FIND_PORT:
            self.port_found_at = now  # plugged into another port, a USB adapter say
            self.iface = lidar_port()
            self.lidar = link_up(self.iface)
        self.temp = temperature()
        if self.session is not None and self.state in ('starting', 'rec', 'stopping'):
            size = dir_size(self.session)
            if size > self.size:
                self.grew_at = now
            self.size = size
            self.samples.append((now, size))
            while len(self.samples) > 2 and now - self.samples[0][0] > 5:
                self.samples.popleft()
            (t0, s0), (t1, s1) = self.samples[0], self.samples[-1]
            self.rate = (s1 - s0) / (t1 - t0) if t1 > t0 else 0.0

    def warning(self, now):
        if self.state == 'rec':
            if self.lidar == 0:
                return 'LiDAR unplugged'
            if now - self.grew_at > STALL:
                return 'No LiDAR data'
        if self.free < LOW_FREE:
            return 'SSD almost full'
        if self.temp is not None and self.temp >= HOT:
            return 'Running hot'
        return ''

    def status(self, now):
        size, rate = self.size, 0.0
        if self.state == 'rec':
            t, rate = now - self.rec_at, self.rate
        elif self.state == 'starting':
            t = now - self.started
        elif self.state == 'stopping' and self.rec_at:
            t = (self.end_at or now) - self.rec_at
        else:
            t, size = self.last_t, self.last_size
        per_s = (rate if self.state == 'rec' and rate > 1e5 else self.last_rate) or NOMINAL_RATE
        return {
            'v': 1,
            'state': self.state,
            'mode': self.mode,
            't': int(t),
            'hold': max(0, int(HOLD - (now - self.rec_at) + 0.999)) if self.state == 'rec' else 0,
            'size': int(size / 1e6),
            'rate': int(rate / 1e3),
            'free': int(self.free / 1e6),
            'total': int(self.total / 1e6),
            'left': int(max(self.free - MIN_FREE, 0) / per_s / 60),
            'lidar': self.lidar,
            'temp': None if self.temp is None else round(self.temp, 1),
            'n': self.count,
            'msg': self.msg if self.state == 'error' else '',
            'warn': self.warning(now),
        }


def saved_settings():
    """The settings install.sh saved for this computer (scripts/machine.sh): KEY=value lines."""
    default = Path.home() / '.config' / 'cave-mapping' / 'config'
    settings = {}
    try:
        text = Path(os.environ.get('CAVE_MAPPING_CONFIG', default)).read_text()
    except OSError:
        return settings
    for line in text.splitlines():
        key, sep, value = line.partition('=')
        if sep and re.fullmatch(r'[A-Z_][A-Z0-9_]*', key):
            settings[key] = value
    return settings


def main(argv=None):
    saved = saved_settings()

    def env(key, default):  # the environment, then the saved settings, then the default
        return os.environ.get(key, saved.get(key, default))

    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('--button', default=env('RIG_BUTTON', 'GPIO4_A5'),
                   help='GPIO line name or CHIP:OFFSET; key = Enter; none (default %(default)s)')
    p.add_argument('--serial', default=env('RIG_SERIAL', '/dev/ttyS8'),
                   help='the display\'s serial port; - prints the lines (default %(default)s)')
    p.add_argument('--baud', type=int, default=int(env('RIG_BAUD', '115200')))
    p.add_argument('--mode', choices=('record', 'slam'), default=env('RIG_MODE', 'record'),
                   help='record raw data (record.sh), or build the map too (slam.sh --record)')
    p.add_argument('--maps', default=env('RIG_MAPS', str(Path.home() / 'cave_maps')),
                   help='where sessions go (default %(default)s)')
    p.add_argument('--lidar-ip', default=env('RIG_LIDAR_IP', ''),
                   help='skip looking for the lidar: its IP, 192.168.1.1XX')
    args = p.parse_args(argv)

    iface = env('LIVOX_IFACE', '') or None
    rig = Rig(Path(args.maps).expanduser(), args.mode, iface=iface,
              command=lambda session: livox_command(args.mode, session, args.lidar_ip))
    button = make_button(args.button)
    stay_awake()
    link = Link(args.serial, args.baud)
    log(f'Rig: {args.mode} to {rig.maps}, button {args.button}, display {args.serial}, '
        f'lidar on {rig.iface}')

    quit_ = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sig, lambda *_: quit_.set())

    next_send = 0.0
    quitting_at = None
    while True:
        now = time.monotonic()
        if quit_.is_set() and quitting_at is None:
            quitting_at = now
            rig.stop(now)  # systemd waits (TimeoutStopSec) while it saves
        if quitting_at is not None and rig.recorder is None and rig.syncing is None:
            break
        if button.poll(now) and quitting_at is None and rig.press(now):
            log(f'Button: now {rig.state}')
            next_send = 0
        if rig.update(now):
            next_send = 0
        if now >= next_send:
            link.send(rig.status(now))
            next_send = now + 1
        time.sleep(0.02)
    link.send({'v': 1, 'state': 'off'})
    return 0


if __name__ == '__main__':
    sys.exit(main())
