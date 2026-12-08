#!/usr/bin/env bash
# Map a recorded session: FAST-LIO2 maps its bag (record.sh, or slam.sh --record) as slam.sh would
# have live, and saves map.pcd and map.path.csv beside it.
#   scripts/livox/map_bag.sh SESSION [-o DIR] [--rate R] [--skip S]
#     SESSION    the session folder, or its bag folder
#     -o DIR     where to save the map (default SESSION)
#     --rate R   play the bag R times as fast (default 1); FAST-LIO catches up at the end if it lags
#     --skip S   start S seconds in (default 8), past the driver's start-up burst, as slam.sh does
# A bag cut off by a power cut is reindexed first, so that it opens. The map is saved as it grows,
# so Ctrl-C keeps what's mapped so far. Each run has its own ROS domain: several can run at once,
# and a live lidar doesn't mix in.
set -eo pipefail
source "$(dirname "$0")/env.sh"  # not -u safe, so source before enabling it
livox_source_ws
set -u

session="" out="" rate=1 skip=8
while [ $# -gt 0 ]; do
  case "$1" in
    -h | --help)
      sed -n '2,/^[^#]/{/^#/s/^# \{0,1\}//p}' "$0"
      exit 0
      ;;
    -o | --out) out=$(realpath -m "${2:?$1 needs a folder}") && shift ;;
    --rate) rate=${2:?$1 needs a number} && shift ;;
    --skip) skip=${2:?$1 needs seconds} && shift ;;
    -*)
      echo "Unknown option $1 (see $0 --help)" >&2
      exit 1
      ;;
    *) session=$(realpath -m "$1") ;;
  esac
  shift
done
if [ -z "$session" ]; then
  echo "Which session? (see $0 --help)" >&2
  exit 1
fi
bag="$session/bag"
if [ ! -d "$bag" ]; then
  bag="$session"
  session=$(dirname "$bag")
fi
if ! compgen -G "$bag/*.mcap" >/dev/null; then
  echo "No bag (.mcap) in $bag." >&2
  exit 1
fi
out=${out:-$session}
if [ -e "$out/map.pcd" ]; then
  echo "$out already holds a map: pick another folder with -o." >&2
  exit 1
fi
if ! fastlio=$(ros2 pkg prefix fast_lio 2>/dev/null)/lib/fast_lio/fastlio_mapping; then
  echo "FAST-LIO isn't built: run scripts/livox/setup.sh, which says what it needs." >&2
  exit 1
fi

if [ ! -f "$bag/metadata.yaml" ]; then
  echo "The bag wasn't closed (was the power cut?): rebuilding its index, which reads it all..." >&2
  ros2 bag reindex "$bag" -s mcap
fi
duration=$(ros2 bag info "$bag" | awk '/^Duration:/ {print int($2)}')
duration=${duration:-0}

# The first free domain from 60 that no other map_bag.sh holds, on this computer only.
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
for ROS_DOMAIN_ID in $(seq 60 101); do
  exec {domain_lock}>"${XDG_RUNTIME_DIR:-/tmp}/cave-mapping-ros-domain-$ROS_DOMAIN_ID.lock"
  if flock -n "$domain_lock"; then
    break
  fi
  exec {domain_lock}>&-
done
export ROS_DOMAIN_ID

hms() { printf '%d:%02d:%02d' $(($1 / 3600)) $(($1 / 60 % 60)) $(($1 % 60)); }
points() { head -c 400 "$out/map.pcd" 2>/dev/null | sed -n 's/^POINTS 0*\([0-9]\)/\1/p'; }
mapped() {  # seconds of the bag mapped so far: the path's last time, plus what was skipped
  local t
  t=$(tail -n 1 "$out/map.path.csv" 2>/dev/null | cut -d , -f 1)
  [[ $t =~ ^[0-9]+ ]] && t=${BASH_REMATCH[0]} || t=0
  echo $((t + ${skip%.*}))
}

mkdir -p "$out"
play_pid="" stopping=false
stop_playing() {
  stopping=true
  if [ -n "$play_pid" ]; then
    kill -INT "$play_pid" 2>/dev/null || true
  fi
}
trap stop_playing INT TERM HUP
# In its own session, so that Ctrl-C stops the bag first, then FAST-LIO, which saves the rest.
# stdout is its line per scan. The map reaches the disk every 2 s, which also shows its progress.
setsid "$fastlio" --ros-args --params-file "$LIVOX_SCRIPTS/fast_lio_mid360s.yaml" \
  -p map_file_path:="$out/map.pcd" -p pcd_save.sync_interval:=2.0 >/dev/null &
fastlio_pid=$!
trap 'kill -INT "$fastlio_pid" 2>/dev/null || true' EXIT
for _ in $(seq 30); do
  if $stopping || ! kill -0 "$fastlio_pid" 2>/dev/null ||
    ros2 service list --no-daemon 2>/dev/null | grep -qx /map_save; then
    break
  fi
  sleep 1
done
if ! kill -0 "$fastlio_pid" 2>/dev/null; then
  echo "FAST-LIO stopped as it started: see its messages above." >&2
  exit 1
fi

if ! $stopping; then
  echo "Mapping $bag ($(hms "$duration")) into $out/map.pcd. Ctrl-C stops, keeping what's mapped." >&2
  env --default-signal=INT setsid ros2 bag play "$bag" --rate "$rate" --start-offset "$skip" \
    --topics /livox/lidar /livox/imu --disable-keyboard-controls >/dev/null &
  play_pid=$!
  (
    while sleep 60; do
      echo "Mapped $(hms "$(mapped)") of $(hms "$duration"), $(points) points" >&2
    done
  ) &
  progress=$!
  while kill -0 "$play_pid" 2>/dev/null; do
    wait "$play_pid" || true
  done
  # FAST-LIO may still be working through what it was sent: wait for the map to stop growing.
  last=-1
  while ! $stopping && size=$(stat -c %s "$out/map.path.csv" 2>/dev/null || echo 0) &&
    [ "$size" != "$last" ]; do
    last=$size
    sleep 5
  done
  pkill -INT -P "$progress" 2>/dev/null || true  # its sleep (INT: TERM prints "Terminated")
  kill "$progress" 2>/dev/null || true
fi
kill -INT "$fastlio_pid" 2>/dev/null || true
for _ in $(seq 30); do
  kill -0 "$fastlio_pid" 2>/dev/null || break
  sleep 1
done
kill -KILL "$fastlio_pid" 2>/dev/null || true
trap - INT TERM HUP EXIT

n=$(points)
if [ "${n:-0}" -gt 0 ]; then
  echo "Map: $out/map.pcd ($n points, $(hms "$(mapped)") of the bag)" >&2
else
  echo "No map was made. Was the rig still for the bag's first ${skip%.*} s? (--skip)" >&2
  exit 1
fi
