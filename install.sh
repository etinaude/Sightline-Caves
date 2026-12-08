#!/usr/bin/env bash
# Install Cave Mapping and everything it needs on Ubuntu 24.04 or a derivative (KDE neon, ...).
# Safe to re-run; re-running updates it.
#
#   curl -fsSL https://raw.githubusercontent.com/etinaude/cave-mapping/main/install.sh | bash
#   ./install.sh                          from a clone: installs around it, leaves git alone
#   ... | bash -s -- --rig, ./install.sh --rig   on the rig: also the record button and display
#
#   CAVE_MAPPING_DIR=DIR    where to clone (default ~/cave-mapping)
#   CAVE_MAPPING_REPO=URL   what to clone (a fork, say)
#
# Asks for sudo only for apt and rosdep. Installs:
#   - ROS 2 Jazzy (desktop, dev tools, pcl_ros) and build tools, from apt
#   - Bun into ~/.bun, for the editor's and website's interface
#   - the rig's ROS packages in src/ (scripts/install_deps.sh, scripts/build.sh)
#   - the Livox SDK, ROS driver, FAST-LIO2 and Viewer 2 under ~/livox (scripts/livox/setup.sh)
#   - the editor's Python env (~/livox/venv) and interface (scripts/map_merge.sh --setup)
#   - with --rig, the cave-rig service: the record button and status display (scripts/rig/setup.sh)
set -euo pipefail

REPO=${CAVE_MAPPING_REPO:-https://github.com/etinaude/cave-mapping.git}
BUN_VERSION=1.4.5  # as the website's build on Cloudflare Pages
SELF=${BASH_SOURCE[0]:-}  # empty when piped from curl

step() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
die() { printf 'install.sh: %s\n' "$*" >&2; exit 1; }

# Everything runs from here, so a piped bash has read the whole script before it starts.
main() {
  local rig=false arg
  for arg in "$@"; do
    case $arg in
      --rig) rig=true ;;
      *) die "unknown option $arg (--rig is the only one)" ;;
    esac
  done
  [ "$(id -u)" -ne 0 ] || die "run it as your normal user: it asks for sudo when it needs it"
  # shellcheck source=/dev/null
  . /etc/os-release
  [ "${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}" = noble ] ||
    die "needs Ubuntu 24.04 or a derivative of it, not ${PRETTY_NAME:-this system}"

  local dir clone=true
  if [ -f "$SELF" ] && [ -f "$(dirname "$SELF")/scripts/livox/setup.sh" ]; then
    dir=$(cd "$(dirname "$SELF")" && pwd)
    clone=false
  else
    dir=${CAVE_MAPPING_DIR:-$HOME/cave-mapping}
  fi

  step "Build tools (sudo)"
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl git unzip build-essential cmake python3-venv

  if ! grep -rqs "packages.ros.org/ros2" /etc/apt/sources.list /etc/apt/sources.list.d/; then
    step "ROS 2 apt source"
    # As the ROS 2 install guide does it: the ros2-apt-source package keeps the source and key.
    local ver deb
    ver=$(curl -fsSL https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest |
      sed -n 's/.*"tag_name": *"\([^"]*\)".*/\1/p')
    [ -n "$ver" ] || die "couldn't find the latest ros2-apt-source release on GitHub"
    deb=$(mktemp --suffix=.deb)
    curl -fsSL -o "$deb" \
      "https://github.com/ros-infrastructure/ros-apt-source/releases/download/$ver/ros2-apt-source_$ver.noble_all.deb"
    sudo apt-get install -y "$deb"
    rm -f "$deb"
  fi

  step "ROS 2 Jazzy (sudo)"
  sudo apt-get update
  sudo apt-get install -y ros-jazzy-desktop ros-dev-tools ros-jazzy-pcl-ros

  step "Bun"
  export PATH="$HOME/.bun/bin:$PATH"
  local have
  have=$(bun --version 2>/dev/null || echo 0)
  if [ "$(printf '1.4.0\n%s\n' "$have" | sort -V | head -n 1)" = 1.4.0 ]; then
    echo "Bun $have"
  else
    curl -fsSL https://bun.sh/install | bash -s "bun-v$BUN_VERSION"
  fi

  if $clone; then
    step "Cave Mapping -> $dir"
    if [ -d "$dir/.git" ]; then
      git -C "$dir" pull --ff-only || echo "Not updated (local changes?): carrying on with it as it is."
    else
      git clone "$REPO" "$dir"
    fi
  fi
  cd "$dir"

  step "The rig's ROS packages (sudo, for rosdep)"
  scripts/install_deps.sh
  scripts/build.sh

  step "Livox SDK, driver, FAST-LIO2 and Viewer 2 -> ${LIVOX_HOME:-$HOME/livox}"
  scripts/livox/setup.sh

  step "The editor"
  scripts/map_merge.sh --setup

  if $rig; then
    step "The record button and status display (sudo)"
    scripts/rig/setup.sh
  fi

  step "Done"
  cat <<EOF
Cave Mapping is in $dir. Open a new terminal (so bun is on PATH), then:

  cd $dir
  scripts/livox/viewer.sh    # with the lidar plugged in: check it in Livox Viewer 2
  scripts/livox/slam.sh      # scan: the map is saved as it grows
  scripts/map_merge.sh       # the editor: merge, clean up and publish scans
EOF
  if systemctl is-active --quiet ufw 2>/dev/null; then
    cat <<EOF

ufw is on: if the lidar is found but no points arrive, let its traffic in:
  sudo ufw allow in on ${LIVOX_IFACE:-eno2} from 192.168.1.0/24 comment 'Livox Mid-360S'
EOF
  fi
}

main "$@"
