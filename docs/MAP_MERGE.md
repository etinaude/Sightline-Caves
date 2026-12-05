# Merging scans

`scripts/map_merge.sh` merges several scans of the same place into one map, and opens it in a 3D
explorer in the browser. A scan is typically the `map.pcd` that `slam.sh` saves. If the files
aren't of the same place, or don't overlap enough to be fitted together, it stops with an error
that says which file and why, and writes nothing.

## Use

```bash
scripts/map_merge.sh
```

This opens the interface in the browser. Drop `map.pcd` files, or whole session folders, onto
it. Every session's file is called `map.pcd`, so in a dropped folder the files are labelled by
folder name. Then press **Merge**. The first run sets up `~/livox/venv` (Open3D, about 600 MB,
no root). Ctrl-C in the terminal stops the interface.

The same from a terminal, without the browser:

```bash
scripts/map_merge.sh ~/cave_maps/livox_A/map.pcd ~/cave_maps/livox_B/map.pcd    # merge
scripts/map_merge.sh A.pcd B.pcd -o ~/cave_maps/survey_1 --view   # ...into a folder, then explore it
scripts/map_merge.sh --view ~/cave_maps/livox_A/map.pcd           # just explore one map
```

It exits with status 1 when the files don't fit. `--help` lists the options.

It reads PCD (ASCII, binary or compressed), PLY, XYZ and PTS files. Each merge writes a new
folder, `~/cave_maps/merged_<date>_<time>/` (or the `-o` folder):

| File | What |
|---|---|
| `merged.pcd` | The merged cloud: x y z, intensity, and `source` (which input file each point came from, numbered from 0) |
| `merged.ply` | The same, coloured by height, for MeshLab and other viewers |
| `report.json` | Each file's transform into the merged frame, the fit scores, and the settings |

The merged map is in the frame of the **first file**: that file keeps its origin and heading.
In the interface, drag files in the list to change which one is first. A merged map can itself
be merged with more scans later.

The output is thinned to one point per 2 cm (`--resolution`, or *Settings* in the interface),
because a FAST-LIO map repeats every surface many times. Use 0 to keep every point.

## Exploring

- **Orbit** (default): drag to turn, right-drag to pan, scroll to zoom, and double-click a point
  to orbit around it.
- **Fly through** (F): mouse to look, W A S D to move, E / Q to go up and down, Shift to go
  faster, scroll to change speed, Esc to stop.
- **Colour by:** height, scan (which file each point came from, to see where they join) or
  intensity.
- Point size, depth shading (outlines that show the shape), and R to reset the view. H hides the
  panel.

The explorer shows up to 4 million points; bigger maps are thinned for display only. The
explorer's files are part of the tool, so it works without internet.

## How the fit works

Each SLAM session starts its map wherever the rig was, facing whichever way it faced. FAST-LIO's
frame isn't even levelled. So the files are lined up from their shapes alone:

1. **Describe.** Each map is reduced to one point per *voxel* (5–25 cm, chosen from the maps),
   with surface normals and FPFH shape descriptors.
2. **Propose.** RANSAC over matching descriptors proposes where a map sits on the others. It
   does this for the whole map and for local parts of it, because sessions often share only a
   stretch of passage. It also tries leaving the map where it is, for files that already share
   a frame.
3. **Refine.** Robust point-to-plane ICP refines every proposal. The best is the one with the
   most points lying on the other maps' surfaces, minus those near them but off them.
4. **Check.** The best fit must pass every check below, or the merge stops with an error.

Files are added one at a time: the one with the most points first, then whichever fits best,
each fitted to everything placed so far. So a file that overlaps only the third file can still
join. If nothing more fits, the maps are tried again at half the voxel size before giving up.

| Check | Passes when | Catches |
|---|---|---|
| Overlap | ≥ 5% of the file lies within 1.5 voxels of the others | Files that barely touch |
| Agreement | ≥ 60% of those points are within 0.3 voxels (at least 3 cm) of the others' surfaces | Wrong placements, where surfaces cross rather than coincide |
| Matching points | ≥ 150 | Slivers of overlap |
| Constraint | The matching surfaces pin all 6 degrees of freedom | A flat floor or smooth pipe that could slide |
| Unambiguous | No other placement scores within 85% of the best | Repetitive or symmetric places |
| Coverage | ≥ 45% of the others' points near the file lie on it | A small scan laid on one wall of another place |
| Free space | ≤ 4% of either map lies in space the other saw as empty | Look-alikes such as two different box rooms |

The thresholds are calibrated on synthetic caves and on real Mid-360S maps, and are listed in
`tools/map_merge/merge.py`. *Minimum overlap* and the voxel can be changed in *Settings* or on the
command line; the rest are fixed.

## Results so far

All tested on 2026-12-05:
- **Synthetic caves** (`tools/map_merge/tests`): pieces of a 70 m passage, each moved by a random
  rotation and up to 30 m. Positions were recovered to 0.05° and 1 cm. An overlap of 3 m (10%)
  was found; 1.5 m was not.
- **Refused, as they should be:** a different cave, a piece of the same cave with 6 m missing
  between, two different furnished rooms, and a desk scan against a cave.
- **Real data:** four separate FAST-LIO maps of the bench-test desk merged in 4 s. Agreement was
  91–99% and RMS 1.0–1.7 cm, with the lidar moved about 0.6 m and 12° between sessions.

## Limits and tips

- **Overlap.** Give the sessions a few metres of passage in common, ideally 5 m or more: start a
  new session a little before where the last one ended.
- **Drift.** The merge is rigid: each file is moved as a whole. If a session's map has drifted
  (bent), it lines up where the files overlap and is off further away. Fixing that needs the
  raw bags and a joint SLAM run, which this tool doesn't do.
- **Plain places.** Long smooth tubes, and rooms that look the same in several directions, may
  be refused as ambiguous. Starting the next session where there is some detail (a junction,
  boulders, a pillar) helps.
- **Speed.** Three 30 m passage pieces take about 15 s. Each file is fitted against the growing
  map, so many large files take minutes; the log shows progress.
- **Only this computer** can open the interface: it listens on 127.0.0.1, and the page carries a
  per-run token.

## Tests

```bash
scripts/test_map_merge.sh    # ~3 minutes
```
