#!/usr/bin/env bash
# Collect data: record the Mid-360S lidar and IMU to an MCAP bag, mapped later by map_bag.sh.
#   scripts/livox/record.sh [IP] [-o DIR] [launch_arg:=value ...]
#     IP       the lidar's IP; without it, look for the lidar on 192.168.1.100-199
#     -o DIR   session folder (default ~/cave_maps/livox_<date>_<time>); the bag goes in DIR/bag
# It records the Livox CustomMsg format, which keeps each point's time for SLAM, but RViz can't
# show it, so there is no live view: aim the lidar with visualise.sh first. (xfer_format:=0
# records viewable PointCloud2 instead.) Hold the rig still for the first 10 s, as for slam.sh.
# Ctrl-C stops and closes the bag. It reaches the disk every 10 s (LIVOX_SYNC_SECONDS) as it
# grows, so a power cut loses at most that much; map_bag.sh opens a bag cut off like that.
set -eo pipefail
source "$(dirname "$0")/env.sh"  # not -u safe, so source before enabling it
livox_source_ws
set -u

livox_parse_args "$@"
if [ -e "$OUT_DIR/bag" ]; then
  echo "$OUT_DIR/bag already exists: pick another folder with -o." >&2
  exit 1
fi
livox_connect
livox_launch_cmd xfer_format:=1 rviz:=false record:=true

echo "Recording to $OUT_DIR/bag. Hold the rig still for 10 s first; Ctrl-C to stop." >&2
(
  start=$SECONDS
  while sleep 10; do
    bytes=$(du -sb "$OUT_DIR/bag" 2>/dev/null | cut -f 1) || continue
    free=$(df -B1 --output=avail "$OUT_DIR/bag" | tail -n 1 | tr -d ' ')
    t=$((SECONDS - start))
    printf 'Recording: %s, %d:%02d:%02d, the disk is full in ~%d h\n' "$(numfmt --to=iec "$bytes")" \
      $((t / 3600)) $((t / 60 % 60)) $((t % 60)) $((free * t / (bytes + 1) / 3600)) >&2
  done
) &
heartbeat=$!
livox_supervise ""
pkill -INT -P "$heartbeat" 2>/dev/null || true  # its sleep (INT: TERM prints "Terminated")
kill "$heartbeat" 2>/dev/null || true

if [ -f "$OUT_DIR/bag/metadata.yaml" ]; then
  echo "Bag: $OUT_DIR/bag ($(du -sh "$OUT_DIR/bag" | cut -f 1))" >&2
else
  echo "No bag was written." >&2
  exit 1
fi
