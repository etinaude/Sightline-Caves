#!/usr/bin/env bash
# Run the scan merge tests (tools/map_merge/tests) in map_merge.sh's venv. Takes ~3 minutes.
# Extra arguments go to pytest, e.g. -k rooms.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
venv="${MAP_MERGE_VENV:-${LIVOX_HOME:-$HOME/livox}/venv}"
# ROS's PYTHONPATH would load its pytest plugins, which need packages the venv lacks.
unset VIRTUAL_ENV CONDA_PREFIX PYTHONPATH PYTHONHOME
if ! "$venv/bin/python" -c 'import open3d, pytest' 2>/dev/null; then
  "$here/map_merge.sh" --help >/dev/null  # sets up the venv
  "$venv/bin/pip" install --quiet --disable-pip-version-check pytest
fi
exec "$venv/bin/python" -m pytest "$here/../tools/map_merge/tests" -p no:cacheprovider "$@"
