#!/usr/bin/env bash
# Merge scan files (say the map.pcd of several slam.sh sessions) into one map, and explore it in 3D.
#
#   scripts/map_merge.sh                        drop-files interface in the browser
#   scripts/map_merge.sh A.pcd B.pcd [-o DIR]   merge here (default ~/cave_maps/merged_<time>/)
#   scripts/map_merge.sh A.pcd B.pcd --view     ...then explore the result in the browser
#   scripts/map_merge.sh --view MAP.pcd         explore one map
#   scripts/map_merge.sh --help                 all the options
#
# The maps are lined up by their shapes. Files that don't fit together (different places, or too
# little overlap) are an error, and nothing is written. The first run installs Open3D into
# ~/livox/venv (about 600 MB, no root).
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tool="$here/../tools/map_merge"
venv="${MAP_MERGE_VENV:-${LIVOX_HOME:-$HOME/livox}/venv}"

# Use the system Python, not PlatformIO's or conda's (see ros_env.sh).
unset VIRTUAL_ENV CONDA_PREFIX PYTHONPATH PYTHONHOME
stamp="$venv/.map_merge_requirements"
if ! cmp -s "$tool/requirements.txt" "$stamp"; then
  echo "Setting up $venv (only needed once)..."
  [ -x "$venv/bin/python" ] || /usr/bin/python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet --disable-pip-version-check -r "$tool/requirements.txt"
  cp "$tool/requirements.txt" "$stamp"
fi
exec "$venv/bin/python" "$tool/main.py" "$@"
