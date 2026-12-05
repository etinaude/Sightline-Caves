#!/usr/bin/env bash
# Live view: the Mid-360S point cloud in RViz. Nothing is saved.
#   scripts/livox/visualise.sh [IP] [launch_arg:=value ...]
#     IP   the lidar's IP; without it, look for the lidar on 192.168.1.100-199
# Launch arguments (rviz:=false, publish_freq:=20.0, ...) are listed in mid360s.launch.py.
# Close Livox Viewer 2 first: the lidar talks to one program at a time.
set -eo pipefail
source "$(dirname "$0")/env.sh"  # not -u safe, so source before enabling it
livox_source_ws
set -u

livox_parse_args "$@"
if $LIVOX_RECORD || $LIVOX_OUT_GIVEN; then
  echo "visualise.sh saves nothing: use record.sh, or slam.sh --record." >&2
  exit 1
fi
livox_connect
livox_launch_cmd
exec "${LIVOX_LAUNCH[@]}"
