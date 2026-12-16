#!/usr/bin/env bash
# The tests.
#   scripts/test.sh [PYTEST_ARGS...]   the editor's Python tests (visualiser/tests), ~6 min;
#                                      -m "not slow" skips the merges and wall meshes, as CI does
#   scripts/test.sh ros [ARGS...]      build and test the rig's ROS packages in src/ (colcon test)
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"

if [ "${1:-}" = ros ]; then
  shift
  cd "$here/.."
  source scripts/ros_env.sh  # not -u safe
  colcon build --symlink-install
  source install/setup.bash
  colcon test "$@"
  exec colcon test-result --verbose
fi

venv="${MAP_MERGE_VENV:-${LIVOX_HOME:-$HOME/livox}/venv}"
# ROS's PYTHONPATH would load its pytest plugins, which need packages the venv lacks.
unset VIRTUAL_ENV CONDA_PREFIX PYTHONPATH PYTHONHOME
if ! "$venv/bin/python" -c 'import open3d, pytest' 2>/dev/null; then
  "$here/edit.sh" --help >/dev/null  # sets up the venv
  "$venv/bin/pip" install --quiet --disable-pip-version-check pytest
fi
exec "$venv/bin/python" -m pytest "$here/../visualiser/tests" -p no:cacheprovider "$@"
