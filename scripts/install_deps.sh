#!/usr/bin/env bash
# Install the system packages every package in src/ declares (needs sudo).
set -eo pipefail
cd "$(dirname "$0")/.."
source scripts/ros_env.sh  # not -u safe, so source before enabling it
set -u

if [ ! -d /etc/ros/rosdep/sources.list.d ]; then
  sudo rosdep init
fi
rosdep update
# KDE neon reports its own OS name, which rosdep doesn't know; it is Ubuntu 24.04 underneath.
rosdep install --from-paths src --ignore-src --rosdistro jazzy --os=ubuntu:noble -y
