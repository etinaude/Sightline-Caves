#!/usr/bin/env bash
# Map a recorded session: FAST-LIO2 maps its bag (record.sh, or slam.sh --record) as slam.sh would
# have live, and saves map.pcd and map.path.csv beside it.
#   scripts/livox/map_bag.sh SESSION [-o DIR] [--skip S]
#     SESSION    the session folder, or its bag folder
#     -o DIR     where to save the map (default SESSION)
#     --skip S   start S seconds in (default 8), past the driver's start-up burst, as slam.sh does
# FAST-LIO reads the bag itself (fast_lio.patch) and maps it as fast as the computer can, without
# dropping a scan; several can run at once. A bag cut off by a power cut is reindexed first, so
# that it opens. The map is saved as it grows, so Ctrl-C keeps what's mapped so far.
set -eo pipefail
source "$(dirname "$0")/env.sh"  # not -u safe, so source before enabling it
livox_stay_awake "Mapping a recording"
livox_source_ws
set -u

session="" out="" skip=8
while [ $# -gt 0 ]; do
  case "$1" in
    -h | --help)
      livox_usage
      exit 0
      ;;
    -o | --out) out=$(realpath -m "${2:?$1 needs a folder}") && shift ;;
    --skip) skip=${2:?$1 needs seconds} && shift ;;
    -*)
      echo "Unknown option $1 (see $0 --help)" >&2
      exit 1
      ;;
    *) session=$(realpath -m "$1") ;;
  esac
  shift
done
[[ $skip == *.* ]] || skip+=.0  # FAST-LIO's bag.skip is a double, and ROS reads 8 as an integer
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

# FAST-LIO still publishes what it maps; nobody should hear it, such as a live slam.sh's RViz.
export ROS_AUTOMATIC_DISCOVERY_RANGE=OFF

hms() { printf '%d:%02d:%02d' $(($1 / 3600)) $(($1 / 60 % 60)) $(($1 % 60)); }
points() { head -c 400 "$out/map.pcd" 2>/dev/null | sed -n 's/^POINTS 0*\([0-9]\)/\1/p' || true; }
mapped() {  # seconds of the bag mapped so far: the path's last time, plus what was skipped
  local t
  t=$(tail -n 1 "$out/map.path.csv" 2>/dev/null | cut -d , -f 1)
  [[ $t =~ ^[0-9]+ ]] && t=${BASH_REMATCH[0]} || t=0
  echo $((t + ${skip%.*}))
}

mkdir -p "$out"
echo "Mapping $bag ($(hms "$duration")) into $out/map.pcd. Ctrl-C stops, keeping what's mapped." >&2
# In its own session, so that Ctrl-C reaches it once, from the trap, and it saves the rest.
# stdout is its line per scan. The map reaches the disk every 2 s, which also shows its progress.
setsid "$fastlio" --ros-args --params-file "$LIVOX_SCRIPTS/fast_lio_mid360s.yaml" \
  -p map_file_path:="$out/map.pcd" -p pcd_save.sync_interval:=2.0 \
  -p bag.path:="$bag" -p bag.skip:="$skip" >/dev/null &
fastlio_pid=$!
trap 'kill -INT "$fastlio_pid" 2>/dev/null || true' INT TERM HUP EXIT
(
  while sleep 60; do
    echo "Mapped $(hms "$(mapped)") of $(hms "$duration"), $(points) points" >&2
  done
) &
progress=$!
fastlio_status=0
while kill -0 "$fastlio_pid" 2>/dev/null; do  # wait returns early whenever the trap runs
  wait "$fastlio_pid" && fastlio_status=0 || fastlio_status=$?
done
livox_stop_loop "$progress"
trap - INT TERM HUP EXIT

n=$(points)
if [ "${n:-0}" -gt 0 ]; then
  echo "Map: $out/map.pcd ($n points, $(hms "$(mapped)") of the bag, in $(hms "$SECONDS"))" >&2
elif [ "$fastlio_status" -ne 0 ]; then
  echo "No map was made: see FAST-LIO's message above." >&2
  exit 1
else
  echo "No map was made. Was the rig still for the bag's first ${skip%.*} s? (--skip)" >&2
  exit 1
fi
