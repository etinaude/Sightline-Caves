#!/usr/bin/env bash
# Map a recorded session with GLIM, a second opinion beside FAST-LIO (map_bag.sh): it tracks with
# the IMU over a window of scans, then glim.py closes its loops (fits each revisit, bends the walk
# to agree). Saves map.pcd and map.path.csv in SESSION_glim, beside the session, so the editor
# lists it as a scan of its own. glim_join.sh joins sessions mapped this way.
#   scripts/livox/glim_bag.sh SESSION [-o DIR] [--skip S]
#     SESSION    the session folder, or its bag folder
#     -o DIR     where to save the map (default SESSION_glim)
#     --skip S   start S seconds in (default 8), past the driver's start-up burst, as map_bag.sh does
# The session's bag is only read. GLIM can't read the lidar's own message type, so a PointCloud2
# copy goes in DIR while it runs (about half the bag's size), then is deleted. GLIM's full result
# stays in DIR/dump: open it with `ros2 run glim_ros offline_viewer DIR/dump`. Needs GLIM:
#   sudo apt install ros-jazzy-glim-ros    (from https://koide3.github.io/ppa, see the README)
# and the editor's Python, with Open3D, for the loops: scripts/map_merge.sh --setup
set -eo pipefail
source "$(dirname "$0")/env.sh"  # not -u safe, so source before enabling it
livox_source_ws
set -u

session="" out="" skip=8
while [ $# -gt 0 ]; do
  case "$1" in
    -h | --help)
      livox_usage
      exit 0
      ;;
    -o | --out) out=$(realpath -m "${2:?$1 needs a folder}") && shift ;;
    --skip) skip=${2:?$1 needs seconds} && shift ;;
    -*)
      echo "Unknown option $1 (see $0 --help)" >&2
      exit 1
      ;;
    *) session=$(realpath -m "$1") ;;
  esac
  shift
done
if [ -z "$session" ]; then
  echo "Which session? (see $0 --help)" >&2
  exit 1
fi
bag="$session/bag"
if [ ! -d "$bag" ]; then
  bag="$session"
  session=$(dirname "$bag")
fi
if [ ! -f "$bag/metadata.yaml" ]; then
  echo "No closed bag in $bag: run map_bag.sh on it first, which repairs one cut off by a power cut." >&2
  exit 1
fi
# Not inside the session: the editor lists a session folder as its one map.pcd.
out=${out:-${session}_glim}
if [ -e "$out/map.pcd" ]; then
  echo "$out already holds a map: pick another folder with -o." >&2
  exit 1
fi
venv_python="${MAP_MERGE_VENV:-$LIVOX_HOME/venv}/bin/python"  # map_merge.sh's
if [ ! -x "$venv_python" ]; then
  echo "Closing loops needs the editor's Python: run scripts/map_merge.sh --setup once." >&2
  exit 1
fi
if ! ros2 pkg prefix glim_ros >/dev/null 2>&1; then
  echo "GLIM isn't installed: see the README's GLIM section." >&2
  exit 1
fi
# GTSAM's package puts it in /usr/local/lib without refreshing the linker's cache.
if ldd "$(ros2 pkg prefix glim_ros)/lib/glim_ros/glim_rosbag" | grep -q 'gtsam.*not found'; then
  echo "GLIM can't find GTSAM: run sudo ldconfig once." >&2
  exit 1
fi

mkdir -p "$out"
converted="$out/pointcloud2"
rm -rf "$converted" "$out/dump"  # left by a run that was stopped
trap 'rm -rf "$converted"' EXIT
echo "Copying $bag with the lidar as PointCloud2..." >&2
python3 "$LIVOX_SCRIPTS/glim.py" convert "$bag" "$converted"
python3 "$LIVOX_SCRIPTS/glim.py" config "$out/config"

echo "Mapping with GLIM (CPU); it saves when the bag ends, so a stopped run saves nothing..." >&2
# It reads the bag as fast as it can map it, dropping nothing. stdin: it reads keys from a
# terminal. start_offset must be written as a double, or GLIM aborts.
ros2 run glim_ros glim_rosbag "$converted" --ros-args -p config_path:="$out/config" \
  -p dump_path:="$out/dump" -p auto_quit:=true -p start_offset:="$(printf %.3f "$skip")" </dev/null

echo "Closing loops..." >&2
"$venv_python" "$LIVOX_SCRIPTS/glim.py" export "$out/dump" "$out"
echo "Map: $out/map.pcd" >&2
