#!/usr/bin/env bash
# Build the workspace. Extra arguments go to `colcon build`.
set -eo pipefail
cd "$(dirname "$0")/.."
source scripts/ros_env.sh  # not -u safe, so source before enabling it
set -u

colcon build --symlink-install "$@"
