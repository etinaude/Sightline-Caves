# cave-mapping

This project is an open source, low cost cave mapping toolkit using the Livox Mid-360S and NanoPi M5 with hot swappable batteries for long journeys.

## Hardware Overview

| Component          | Description             | ~Cost (£) | URL                                                                     |
| ------------------ | ----------------------- | --------- | ----------------------------------------------------------------------- |
| Livox Mid-360S     | 3D LiDAR & IMU          | £700      | https://livoxtech.com/mid-360s                                          |
| NanoPi M5          | 8GB SBC                 | £100      | https://friendlyelec.com/index.php?route=product/product&product_id=309 |
| SmallRig VT-05     | Action Tripod with Clip | £20       | https://www.aliexpress.com/item/1005009718570411.html                   |
| SmallRig Dual NP-F | Hot-swap Battery plate  | £20       | https://www.aliexpress.com/item/1005009039134404.html                   |
|                    | lens Cover              | £20       | https://www.aliexpress.com/item/1005013069593717.html                   |
|                    | D-tap cable             | £20       | https://www.aliexpress.com/item/1005006029506887.html                   |
|                    | Water proof buttons     | £10       | https://www.aliexpress.com/item/1005009644685488.html                   |
| NP-F970            | Batteries               | £80       | Find on amazon                                                          |
|                    | 1TB SSD                 | £100      | Find on amazon                                                          |
|                    | esp32 with mini oled    | £10       |                                                                         |
|                    | cable glands            | £5        |                                                                         |
| ???                | Waterproof case         | £30       |                                                                         |
|                    |                         |           |                                                                         |
|                    | Total Cost              | ~£1,000   |                                                                         |

### Battery Life and data Estimate

| Component     | Power Draw (w) |
| ------------- | -------------- |
| LiDAR         | 5.5            |
| SBC (idle)    | 1.6            |
| SBC (logging) | 3.6            |

~6.5h run time per NP-F970 battery with no idling

Livox Mid-360S outputs about 200,000 points per second. So per hour it generates ~720MB of data.

## Software Overview

There are 3 parts to the Software

1. 📸 **Scanning and Mapping**
2. ✏️ **Merging and Refining**
3. 🎨 **Visualising and Publishing**

### Install Everything

```bash
./scripts/install.sh # linux only, installs ROS 2 Jazzy, PlatformIO, Bun, and all dependencies
```

### 📸 Scanning and Mapping

```bash
./scripts/livox/setup.sh    # once: Livox SDK, ROS 2 driver and Viewer 2 under ~/livox (no root)
./scripts/livox/viewer.sh   # Livox Viewer 2
./scripts/livox/visualise.sh   # live point cloud in RViz
./scripts/livox/record.sh      # record lidar + IMU to ~/cave_maps/livox_<time>/bag (or -o DIR)
./scripts/livox/slam.sh        # real-time FAST-LIO2 map in RViz; Ctrl-C saves map.pcd
```

[docs/LIVOX_MID360S.md](docs/LIVOX_MID360S.md) covers wiring, the one-time firewall rule and
troubleshooting.

<!-- TODO: merge this into one file to run

## Setup (Ubuntu 24.04 + ROS 2 Jazzy)

```bash
./scripts/install_deps.sh   # rosdep install for everything in src/ (uses sudo)
./scripts/build.sh          # colcon build --symlink-install
source install/setup.zsh     # or install/setup.bash in bash
```

Always build and test through `scripts/`: they force the system Python. If CMake picks up
PlatformIO's venv or the conda env instead, the build fails (they lack numpy/catkin_pkg). -->

### ✏️ Merging and Refining

The editor runs on the computer with the scans and opens in the browser:

```bash
./scripts/map_merge.sh       # the editor at http://localhost:8790 (Ctrl-C stops it)
```

- **Scans:** everything in `~/cave_maps`. Signed in (the avatar, top right), a scan's panel has
  View, Edit and Publish tabs; signed out, it's view-only.
- **New scan** (the card with a plus): drop the `map.pcd` of several `slam.sh` sessions (or
  their folders) and press Merge. The maps are lined up by shape; files that aren't of the same
  place, or don't overlap enough, are refused. The result is
  `~/cave_maps/merged_<time>/merged.pcd`.
- **Explore:** orbit or fly through, plan and elevation views, measuring, a slicer-style height
  bar for cutting away above and below, cross-sections, markers, levelling, and colouring by
  height, intensity, scan or where the scans disagree (the website: height and intensity).
- **Edit:** trim stray points, make walls (a surface mesh), level, mark, and save as a scan in
  `~/cave_maps/<name>/` (editing a saved scan saves a new one beside it).
- **Publish and manage** (the owner, signed in with Google): upload a scan to the online library
  as a small copy for the viewer plus every point as LAZ. Afterwards you can rename it, hide it,
  replace or delete its files, set its picture, or delete it.

The first run installs Open3D into `~/livox/venv` (no root) and builds the interface with
[Bun](https://bun.sh). More: [docs/MAP_MERGE.md](docs/MAP_MERGE.md).

### 🎨 Visualising and Publishing

Browse scans at https://caves.etinaude.dev: the published scans in the same 3D viewer, with
downloads of the small copy and of every point (both LAZ). Visitors don't sign in; the owner can,
to change published scans there too.

The website is a static site on Cloudflare Pages, built from `visualiser/web` on every push to
`main` (other branches get previews). The scans themselves are on Firebase: their details in
Firestore and their files in Storage. Setup, security and the choice of file formats:
[docs/WEBSITE.md](docs/WEBSITE.md).

```bash
cd visualiser/web && bun install
bun run dev                  # the website at http://localhost:5173 (needs web/.env, see .env.example)
bun run build                # the website into build/, as Cloudflare builds it
```

### Repository layout

| Path                                                    | What                                                                                                             |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `scripts/livox/`, `src/`                                | 📸 Scanning: the Livox driver, recording and SLAM (ROS 2)                                                        |
| `scripts/map_merge.sh`, `visualiser/*.py`               | ✏️ The editor: its local server and the merging, finishing and publishing (Python, Open3D)                       |
| `visualiser/web/`                                       | ✏️🎨 The browser app (Svelte), built as the editor (`bun run build:editor`) and as the website (`bun run build`) |
| `visualiser/firebase/`, `scripts/map_merge_firebase.sh` | The online library's security rules, emulators and storage settings                                              |
| `docs/`                                                 | `LIVOX_MID360S.md` (scanning), `MAP_MERGE.md` (the editor), `WEBSITE.md` (the website)                           |
