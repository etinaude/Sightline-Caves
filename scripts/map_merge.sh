#!/usr/bin/env bash
# The editor: merge scan files (say the map.pcd of several slam.sh sessions) into one map, finish
# it, explore it in 3D, and publish scans to the online library and manage them there.
#
#   scripts/map_merge.sh                        the editor in the browser (drop files, Scans page)
#   scripts/map_merge.sh A.pcd B.pcd [-o DIR]   merge here (default ~/cave_maps/merged_<time>/)
#   scripts/map_merge.sh A.pcd B.pcd --view     ...then explore the result in the browser
#   scripts/map_merge.sh --view MAP.pcd         explore one map
#   scripts/map_merge.sh --setup                set up and build everything, then exit
#   scripts/map_merge.sh --help                 all the options
#
# The maps are lined up by their shapes. Files that don't fit together (different places, or too
# little overlap) are an error, and nothing is written. The first run installs Open3D into
# ~/livox/venv (about 600 MB, no root), and builds the editor's interface (visualiser/web, Svelte)
# with Bun into web/build-editor; it is built again only after its sources change.
#
# MAP_MERGE_EMULATORS=1 builds it against the local Firebase emulators instead of the real online
# library (see map_merge_firebase.sh emulators); without it, the next start builds it back.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
tool="$here/../visualiser"
venv="${MAP_MERGE_VENV:-${LIVOX_HOME:-$HOME/livox}/venv}"

# Use the system Python, not PlatformIO's or conda's (see ros_env.sh).
unset VIRTUAL_ENV CONDA_PREFIX PYTHONPATH PYTHONHOME
stamp="$venv/.map_merge_requirements"
if ! cmp -s "$tool/requirements.txt" "$stamp"; then
  echo "Setting up $venv (only needed once)..."
  [ -x "$venv/bin/python" ] || /usr/bin/python3 -m venv "$venv"
  "$venv/bin/pip" install --quiet --disable-pip-version-check -r "$tool/requirements.txt"
  cp "$tool/requirements.txt" "$stamp"
fi

# Build the editor into web/build-editor if it's missing, or its sources or mode changed since.
build_web() {
  local web="$tool/web" out="$tool/web/build-editor" script=build:editor bun want log
  [ -n "$MAP_MERGE_EMULATORS" ] && [ "$MAP_MERGE_EMULATORS" != 0 ] && script=build:emulators
  # The .env files hold the online library's Firebase config (see web/.env.example), which the
  # build bakes in.
  want=$(cd "$web" && { find src static package.json bun.lock vite.config.ts tsconfig.json -type f -print0
                        find . -maxdepth 1 -name '.env*' -type f -print0; } \
         | sort -z | xargs -0 sha1sum | { cat; echo "$script"; } | sha1sum | cut -d' ' -f1)
  if [ -f "$out/index.html" ] && [ "$(cat "$out/.sources" 2>/dev/null)" = "$want" ]; then
    return 0
  fi
  bun=$(command -v bun || echo "$HOME/.bun/bin/bun")
  if [ ! -x "$bun" ]; then
    echo "The interface is built with Bun, which isn't installed. Install it (no root):" >&2
    echo "  curl -fsSL https://bun.sh/install | bash" >&2
    return 1
  fi
  echo "Building the editor's interface (only needed after it changes)..."
  log=$(mktemp)
  local lock; lock=$(cat "$web/bun.lock" "$web/package.json" | sha1sum | cut -d' ' -f1)
  if [ "$(cat "$web/node_modules/.lock-sha" 2>/dev/null)" != "$lock" ]; then
    (cd "$web" && "$bun" install --frozen-lockfile) >"$log" 2>&1 || { cat "$log" >&2; return 1; }
    echo "$lock" > "$web/node_modules/.lock-sha"
  fi
  # Bun before 1.4 quits during SvelteKit's last build step, so there Node runs Vite.
  local ver; ver=$("$bun" --version)
  local run=("$bun" --bun run "$script")
  if [ "$(printf '1.4.0\n%s\n' "$ver" | sort -V | head -n 1)" != 1.4.0 ]; then
    if ! command -v node >/dev/null; then
      echo "Bun $ver is too old to build the interface (it needs 1.4 or newer): run bun upgrade" >&2
      return 1
    fi
    echo "(Bun $ver is older than 1.4, so Node runs the build; bun upgrade lets Bun do it alone.)"
    run=("$bun" run "$script")
  fi
  if ! (cd "$web" && "${run[@]}") >"$log" 2>&1 || [ ! -f "$out/index.html" ]; then
    cat "$log" >&2
    echo "The interface didn't build (see above)." >&2
    return 1
  fi
  rm -f "$log"
  echo "$want" > "$out/.sources"
}

if [ "${1:-}" = --setup ]; then
  build_web
  echo "The editor is ready: scripts/map_merge.sh"
  exit 0
fi

# The interface is needed unless files are merged in the terminal without --view.
ui=true
shopt -s nocasematch
for a in "$@"; do
  case "$a" in
    -h|--help) ui=false; break ;;
    *.pcd|*.ply|*.xyz|*.xyzn|*.xyzrgb|*.pts) ui=false ;;
  esac
done
shopt -u nocasematch
for a in "$@"; do [ "$a" = --view ] && ui=true; done
if $ui; then build_web; fi

exec "$venv/bin/python" "$tool/main.py" "$@"
