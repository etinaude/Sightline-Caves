#!/usr/bin/env bash
# Start the Livox Mid-360S ROS 2 driver and RViz.
#   scripts/livox/run.sh                      find the lidar on 192.168.1.100-199
#   scripts/livox/run.sh 192.168.1.1XX        use this lidar IP
#   scripts/livox/run.sh [IP] record:=true    also record a bag to ~/cave_maps/
# Other launch arguments (rviz:=false, xfer_format:=1, ...) are listed in mid360s.launch.py.
# Close Livox Viewer 2 first: the lidar talks to one program at a time.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source "$here/env.sh"  # not -u safe, so source before enabling it
livox_source_ws
set -u

livox_net_up

if [[ "${1:-}" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
  lidar_ip="$1"
  shift
else
  if ! found=$(livox_find_lidar); then
    echo "No lidar found. Pass its IP: 192.168.1.1XX, XX = last two digits of its serial number." >&2
    exit 1
  fi
  lidar_ip=$(head -n 1 <<<"$found")
  if [ "$(wc -l <<<"$found")" -gt 1 ]; then
    echo "Several lidars answered ($(tr '\n' ' ' <<<"$found")); using $lidar_ip." >&2
  fi
fi
echo "Lidar: $lidar_ip, this computer: $LIVOX_HOST_IP on $LIVOX_IFACE" >&2

exec ros2 launch "$here/mid360s.launch.py" lidar_ip:="$lidar_ip" host_ip:="$LIVOX_HOST_IP" "$@"
