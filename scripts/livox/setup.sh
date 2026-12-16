#!/usr/bin/env bash
# Install the Livox Mid-360S software under ~/livox (LIVOX_HOME), without root:
#   - Livox-SDK2, installed to ~/livox/sdk rather than /usr/local
#   - livox_ros_driver2, built for ROS 2 Jazzy in the colcon workspace ~/livox/ws
#   - FAST-LIO2 (for slam.sh and map_bag.sh) in the same workspace, if its apt dependencies are
#     installed, with fast_lio.patch: the map and its path are saved as they grow, and it maps a
#     bag itself, as fast as the computer can
#   - Livox Viewer 2 (x86_64 only) in ~/livox/viewer2
#   - a NetworkManager profile that gives the lidar port 192.168.1.50/24
# Safe to re-run. Steps that need root (apt packages, the firewall rule) are printed instead.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source "$here/env.sh"  # not -u safe, so source before enabling it
set -u

# Versions tested with the Mid-360S (both upstream master on 2026-09-21).
SDK_URL=https://github.com/Livox-SDK/Livox-SDK2.git
SDK_REF=c0796f04c143143899c87a773d9f6b7136453c0b
DRIVER_URL=https://github.com/Livox-SDK/livox_ros_driver2.git
DRIVER_REF=21445540f0d100dc86a7e6df312dd70bbdb4afdf
# FAST-LIO2's ROS 2 branch, 2026-10-25.
FASTLIO_URL=https://github.com/hku-mars/FAST_LIO.git
FASTLIO_REF=cc3c9e8b1469b33b8072764d6db2348ed6dc597f
# What FAST-LIO needs from apt beyond ros-jazzy-desktop.
FASTLIO_DEBS=("ros-$ROS_DISTRO-pcl-ros")
# From https://www.livoxtech.com/mid-360s/downloads
VIEWER_NAME=Viewer2_2.5.9_Linux
VIEWER_URL="https://terra-1-g.djicdn.com/65c028cd298f4669a7f0e40e50ba1131/Mid-360S/Livox%20Viewer%202-%20Ubuntu/$VIEWER_NAME.zip"
VIEWER_SHA256=be5f9240c799b3e1c3498ad8be05d86855a7c73382b4fc76492a9e98d43a33d5

# Compiling FAST-LIO takes up to ~2 GB a job, so a 4 GB board gets two jobs, not one per core.
jobs=$(awk '/MemTotal/ {print int($2 / 2097152)}' /proc/meminfo)
jobs=$((jobs < 1 ? 1 : jobs > $(nproc) ? $(nproc) : jobs))

checkout() {  # url dir ref
  if [ ! -d "$2/.git" ]; then
    git clone --quiet "$1" "$2"
  fi
  if ! git -C "$2" cat-file -e "$3^{commit}" 2>/dev/null; then
    git -C "$2" fetch --quiet origin
  fi
  git -C "$2" checkout --quiet --detach "$3"
  git -C "$2" submodule update --quiet --init --recursive
}

echo "== Livox-SDK2 -> $LIVOX_SDK"
sdk_src="$LIVOX_HOME/Livox-SDK2"
checkout "$SDK_URL" "$sdk_src" "$SDK_REF"
cmake -S "$sdk_src" -B "$sdk_src/build" -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="$LIVOX_SDK" >/dev/null
cmake --build "$sdk_src/build" -j "$jobs" >/dev/null
cmake --install "$sdk_src/build" >/dev/null

echo "== livox_ros_driver2 -> $LIVOX_WS"
driver="$LIVOX_WS/src/livox_ros_driver2"
checkout "$DRIVER_URL" "$driver" "$DRIVER_REF"
# The ROS 2 half of the driver's build.sh, without its `rm -rf` of the workspace.
cp -f "$driver/package_ROS2.xml" "$driver/package.xml"
rm -rf "$driver/launch"
cp -r "$driver/launch_ROS2" "$driver/launch"

echo "== FAST-LIO2 -> $LIVOX_WS"
fastlio="$LIVOX_WS/src/FAST_LIO"
if [ -d "$fastlio/.git" ]; then
  # Undo the last run's sed and patch, so the checkout and the patch below start clean.
  git -C "$fastlio" checkout --quiet -- CMakeLists.txt package.xml src/laserMapping.cpp
fi
checkout "$FASTLIO_URL" "$fastlio" "$FASTLIO_REF"
# Its CMakeLists forces C++14, but Jazzy's rclcpp headers need C++17.
sed -i 's/c++14/c++17/g; s/CMAKE_CXX_STANDARD 14/CMAKE_CXX_STANDARD 17/' "$fastlio/CMakeLists.txt"
# The map and map.path.csv (where the lidar was, scan by scan) reach the disk as they grow, and
# each map point's curvature field holds its scan's time: the map viewer draws the path and plays
# the map by it. Given bag.path, it maps that bag as fast as it can (map_bag.sh). Also fixes for
# long sessions; the patch says what each change is for.
git -C "$fastlio" apply "$here/fast_lio.patch"
missing_debs=()
for deb in "${FASTLIO_DEBS[@]}"; do
  dpkg -s "$deb" >/dev/null 2>&1 || missing_debs+=("$deb")
done
skip=()
if [ ${#missing_debs[@]} -gt 0 ]; then
  echo "Skipping the FAST-LIO build: it needs ${missing_debs[*]}"
  skip=(--packages-skip fast_lio)
fi

echo "== colcon build"
# The driver's CMake only looks for the SDK in /usr/local, so point it at ours, and bake the SDK
# path into the library's RPATH so nothing needs LD_LIBRARY_PATH at run time.
(cd "$LIVOX_WS" && MAKEFLAGS="-j$jobs" colcon build --base-paths src --executor sequential \
  "${skip[@]}" --cmake-args \
  -DROS_EDITION=ROS2 -DDISTRO_ROS="$ROS_DISTRO" -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF \
  -DCMAKE_LIBRARY_PATH="$LIVOX_SDK/lib" -DCMAKE_INCLUDE_PATH="$LIVOX_SDK/include" \
  -DCMAKE_INSTALL_RPATH="$LIVOX_SDK/lib")

if [ "$(uname -m)" = x86_64 ]; then
  echo "== Livox Viewer 2 -> $LIVOX_HOME/viewer2"
  zip="$LIVOX_HOME/downloads/viewer2/$VIEWER_NAME.zip"
  if [ ! -f "$zip" ]; then
    curl -fL --create-dirs -o "$zip" "$VIEWER_URL"
  fi
  echo "$VIEWER_SHA256  $zip" | sha256sum --check --quiet
  if [ ! -f "$LIVOX_HOME/viewer2/$VIEWER_NAME/LivoxViewer2.sh" ]; then
    mkdir -p "$LIVOX_HOME/viewer2"
    unzip -q "$zip" -d "$LIVOX_HOME/viewer2"
  fi
  chmod +x "$LIVOX_HOME/viewer2/$VIEWER_NAME/LivoxViewer2.sh" \
    "$LIVOX_HOME/viewer2/$VIEWER_NAME/LivoxViewer2/Binaries/Linux/LivoxViewer2"
else
  echo "== Livox Viewer 2 skipped: Livox only ships it for x86_64"
fi

echo "== NetworkManager profile '$LIVOX_NM_CON' on $LIVOX_IFACE"
# Not autoconnect, so whatever profile normally owns the port keeps it until a script asks.
if nmcli -g NAME connection show | grep -qxF "$LIVOX_NM_CON"; then
  echo "already exists"
elif ! nmcli connection add type ethernet con-name "$LIVOX_NM_CON" ifname "$LIVOX_IFACE" \
    ipv4.method manual ipv4.addresses "$LIVOX_HOST_IP/24" ipv4.never-default yes \
    ipv6.method disabled connection.autoconnect no >/dev/null; then
  echo "Could not create it. Give $LIVOX_IFACE the static address $LIVOX_HOST_IP/24 by hand." >&2
fi

echo "== Checks"
livox_source_ws
ros2 pkg prefix livox_ros_driver2
driver_lib="$LIVOX_WS/install/livox_ros_driver2/lib/liblivox_ros_driver2.so"
missing=$(ldd "$driver_lib" | grep 'not found' || true)
if [ -n "$missing" ]; then
  echo "Driver library has unresolved dependencies:" >&2
  echo "$missing" >&2
  exit 1
fi
echo "Driver library links against $(ldd "$driver_lib" | grep -o '/[^ ]*liblivox_lidar_sdk_shared.so')"

if [ ${#missing_debs[@]} -gt 0 ]; then
  cat <<EOF

FAST-LIO (slam.sh) isn't built. Install what it needs, then re-run this script:
  sudo apt install ${missing_debs[*]}
EOF
else
  ros2 pkg prefix fast_lio
fi

if systemctl is-active --quiet ufw; then
  cat <<EOF

ufw is active. If the lidar is found but no points arrive, allow its traffic (needs your password):
  sudo ufw allow in on $LIVOX_IFACE from 192.168.1.0/24 comment 'Livox Mid-360S'
EOF
fi
echo
echo "Done. Next: scripts/livox/viewer.sh (Livox Viewer 2) or the ROS 2 modes: visualise.sh, record.sh, slam.sh."
