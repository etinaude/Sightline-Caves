#!/usr/bin/env bash
# Join sessions mapped by glim_bag.sh into one map, as if scanned in one go: each session is
# placed where the one before it ended (start a session within about 1 m of where the last one
# ended, facing any way), then loops are closed across all of them, so places seen in two
# sessions line up. Saves map.pcd and map.path.csv (one path segment a session) in DIR.
#   scripts/livox/glim_join.sh MAPPED... [-o DIR]
#     MAPPED     in the order scanned: a folder glim_bag.sh mapped into (holding dump/), or the
#                session it mapped (SESSION, whose SESSION_glim it reads)
#     -o DIR     where to save the map (default ~/cave_maps/joined_<time>)
# Only reads the sessions. Needs the editor's Python: scripts/map_merge.sh --setup
set -eo pipefail
source "$(dirname "$0")/env.sh"
set -u

dumps=() out=""
while [ $# -gt 0 ]; do
  case "$1" in
    -h | --help)
      livox_usage
      exit 0
      ;;
    -o | --out) out=$(realpath -m "${2:?$1 needs a folder}") && shift ;;
    -*)
      echo "Unknown option $1 (see $0 --help)" >&2
      exit 1
      ;;
    *)
      d=$(realpath -m "$1")
      if [ -d "$d/dump" ]; then
        dumps+=("$d/dump")
      elif [ -d "${d}_glim/dump" ]; then
        dumps+=("${d}_glim/dump")
      else
        echo "No GLIM map in $1: map it with glim_bag.sh first." >&2
        exit 1
      fi
      ;;
  esac
  shift
done
if [ ${#dumps[@]} -lt 2 ]; then
  echo "Which sessions? Give two or more, in the order scanned (see $0 --help)" >&2
  exit 1
fi
out=${out:-$HOME/cave_maps/joined_$(date +%Y%m%d_%H%M%S)}
if [ -e "$out/map.pcd" ]; then
  echo "$out already holds a map: pick another folder with -o." >&2
  exit 1
fi
venv_python="${MAP_MERGE_VENV:-$LIVOX_HOME/venv}/bin/python"  # map_merge.sh's
if [ ! -x "$venv_python" ]; then
  echo "Joining needs the editor's Python: run scripts/map_merge.sh --setup once." >&2
  exit 1
fi
"$venv_python" "$LIVOX_SCRIPTS/glim.py" export "${dumps[@]}" "$out"
echo "Map: $out/map.pcd" >&2
