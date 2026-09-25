#!/usr/bin/env bash
# Run the workspace tests (build first). Extra arguments go to `colcon test`.
set -eo pipefail
cd "$(dirname "$0")/.."
source scripts/ros_env.sh
source install/setup.bash
set -u

colcon test "$@"
colcon test-result --verbose
