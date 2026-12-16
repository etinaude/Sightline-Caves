#!/usr/bin/env bash
# Real-time SLAM: FAST-LIO2 builds a map in RViz as you move the Mid-360S.
#   scripts/livox/slam.sh [IP] [-o DIR] [--record] [launch_arg:=value ...]
#     IP         the lidar's IP; without it, look for the lidar on 192.168.1.100-199
#     -o DIR     session folder (default ~/cave_maps/livox_<date>_<time>)
#     --record   also record the raw lidar and IMU data to DIR/bag
# Hold the rig still until the first scan shows in RViz (~10 s). The map is saved to DIR/map.pcd
# as it grows, reaching the disk every 10 s, so a power cut loses at most that much. Ctrl-C saves
# the rest and stops. Launch arguments (slam_config:=..., ...) are in mid360s.launch.py.
set -eo pipefail
source "$(dirname "$0")/env.sh"  # not -u safe, so source before enabling it
livox_stay_awake "Building a map"
livox_source_ws
set -u

livox_parse_args "$@"
if ! ros2 pkg prefix fast_lio >/dev/null 2>&1; then
  echo "FAST-LIO isn't built: run scripts/livox/setup.sh, which says what it needs." >&2
  exit 1
fi
if [ -e "$OUT_DIR/map.pcd" ] || { $LIVOX_RECORD && [ -e "$OUT_DIR/bag" ]; }; then
  echo "$OUT_DIR already holds a map or bag: pick another folder with -o." >&2
  exit 1
fi
livox_connect
if $LIVOX_RECORD; then
  livox_launch_cmd slam:=true record:=true
else
  livox_launch_cmd slam:=true
fi

save_map() {
  if ! ros2 service type /map_save >/dev/null 2>&1; then
    echo "FAST-LIO hasn't started yet: no map to save." >&2
    return 0
  fi
  echo "Saving the rest of the map to $OUT_DIR/map.pcd (Ctrl-C again to skip)..." >&2
  if timeout 120 ros2 service call /map_save std_srvs/srv/Trigger 2>/dev/null |
    grep -q 'success=True'; then
    echo "Map saved." >&2
  else
    echo "The map was not saved." >&2
  fi
}

echo "Session: $OUT_DIR. Hold the rig still until the first scan shows; Ctrl-C saves and stops." >&2
livox_supervise save_map

if [ -f "$OUT_DIR/map.pcd" ]; then
  echo "Map: $OUT_DIR/map.pcd ($(du -h "$OUT_DIR/map.pcd" | cut -f 1))" >&2
fi
if [ -f "$OUT_DIR/bag/metadata.yaml" ]; then
  echo "Bag: $OUT_DIR/bag ($(du -sh "$OUT_DIR/bag" | cut -f 1))" >&2
fi
