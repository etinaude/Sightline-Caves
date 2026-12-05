#!/usr/bin/env bash
# Start the Livox Mid-360S ROS 2 driver and RViz.
#   scripts/livox/run.sh [IP] [--slam] [--record] [launch_arg:=value ...]
#     IP        the lidar's IP; without it, look for the lidar on 192.168.1.100-199
#     --slam    also run FAST-LIO2 and build a map; Ctrl-C saves it as map.pcd, then stops
#     --record  record /livox/lidar and /livox/imu to an MCAP bag
# The map and bag go to ~/cave_maps/livox_<date>_<time>/. Other launch arguments (rviz:=false,
# xfer_format:=1, ...) are listed in mid360s.launch.py.
# Close Livox Viewer 2 first: the lidar talks to one program at a time.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
source "$here/env.sh"  # not -u safe, so source before enabling it
livox_source_ws
set -u

lidar_ip=""
slam=false
launch_args=()
for a in "$@"; do
  case "$a" in
    --slam) slam=true ;;
    --record) launch_args+=(record:=true) ;;
    -h | --help)
      sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      if [[ $a =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
        lidar_ip="$a"
      else
        launch_args+=("$a")
      fi
      ;;
  esac
done

if $slam && ! ros2 pkg prefix fast_lio >/dev/null 2>&1; then
  echo "FAST-LIO isn't built: run scripts/livox/setup.sh, which says what it needs." >&2
  exit 1
fi

livox_net_up

if [ -z "$lidar_ip" ]; then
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

out_dir="$HOME/cave_maps/livox_$(date +%Y%m%d_%H%M%S)"
launch=(ros2 launch "$here/mid360s.launch.py" lidar_ip:="$lidar_ip" host_ip:="$LIVOX_HOST_IP"
  out_dir:="$out_dir" "${launch_args[@]}")

if ! $slam; then
  exec "${launch[@]}"
fi

# With SLAM, Ctrl-C must save the map before anything stops. So the launch runs in its own
# session, out of reach of the terminal's Ctrl-C, and this script stops it after the save.
# (`env --default-signal` undoes bash ignoring SIGINT in background jobs.)
env --default-signal=INT setsid "${launch[@]}" slam:=true &
launch_pid=$!
stopping=false
stop() {
  $stopping && return
  stopping=true
  echo >&2
  echo "Saving the map to $out_dir/map.pcd (Ctrl-C again to skip)..." >&2
  if timeout 120 ros2 service call /map_save std_srvs/srv/Trigger 2>/dev/null |
    grep -q 'success=True'; then
    echo "Map saved." >&2
  else
    echo "The map was not saved." >&2
  fi
  kill -INT "$launch_pid" 2>/dev/null || true
}
trap stop INT TERM
while kill -0 "$launch_pid" 2>/dev/null; do
  wait "$launch_pid" || true
done
if [ -f "$out_dir/map.pcd" ]; then
  echo "Map: $out_dir/map.pcd ($(du -h "$out_dir/map.pcd" | cut -f 1))" >&2
fi
