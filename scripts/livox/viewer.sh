#!/usr/bin/env bash
# Open Livox Viewer 2 with the lidar port set up. It finds the lidar by itself.
# Close it before the ROS scripts (visualise.sh, record.sh, slam.sh): the lidar talks to one
# program at a time.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source "$here/env.sh"  # not -u safe, so source before enabling it
set -u

viewer=$(ls "$LIVOX_HOME"/viewer2/*/LivoxViewer2.sh 2>/dev/null | sort -V | tail -n 1)
if [ -z "$viewer" ]; then
  echo "Livox Viewer 2 isn't installed: run scripts/livox/setup.sh first." >&2
  exit 1
fi
livox_net_up || echo "Opening the viewer anyway." >&2
exec "$viewer" "$@"
