# cave-mapping

This project is an open source, low cost cave mapping toolkit using the Livox Mid-360S and NanoPi M5 with hot swappable batteries for long journeys.

## Hardware Overview

| Component          | Description              | ~Cost (£) | URL                                                                     |
| ------------------ | ------------------------ | --------- | ----------------------------------------------------------------------- |
| Livox Mid-360S     | 3D LiDAR & IMU           | £700      | https://livoxtech.com/mid-360s                                          |
| NanoPi M5          | 8GB SBC                  | £100      | https://friendlyelec.com/index.php?route=product/product&product_id=309 |
| SmallRig VT-05     | Action Tripod with Clip  | £20       |                                                                         |
| SmallRig Dual NP-F | Hot-swap Battery plate   | £20       |                                                                         |
| NP-F970            | Batteries                | £80       |                                                                         |
|                    | lens Cover               | £20       | ???                                                                     |
|                    | 1TB SSD                  | £100      |                                                                         |
|                    | Water proof buttons      | £10       |                                                                         |
|                    | esp32 with mini oled     | £10       |                                                                         |
|                    | cable glands             | £5        |                                                                         |
| ???                | Waterproof case          | £30       |                                                                         |
|                    |                          |           |                                                                         |
|                    | Total Cost (ex-shipping) | ~£1,000   |                                                                         |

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

Design and roadmap: [docs/PLAN.md](docs/PLAN.md). Current stage: **0 — skeleton**.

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

<!-- TODO tidy up this section -->

It lines the maps up by shape, refuses files that aren't of the same place or don't overlap
enough, writes `~/cave_maps/merged_<time>/merged.pcd`, and opens a 3D explorer: orbit and fly
through, plan and elevation views, measuring, cuts and cross-sections, markers, levelling, and
colouring by where the scans disagree. Its Finish tools then trim stray points, build walls (a
surface mesh), and save the result as a final scan in `~/cave_maps/<name>/`. The Scans page
lists everything in `~/cave_maps` and opens any of it, view-only, and the owner can publish
scans to the online library at https://cave-mapping.web.app (Firebase), where anyone can view
them and download a small copy or every point (GitHub deploys the website: pushes to `main` go
live, other branches get a preview). The interface is a Svelte app built with
[Bun](https://bun.sh) on first use. See [docs/MAP_MERGE.md](docs/MAP_MERGE.md).

### 🎨 Visualising and Publishing

Browse scans at https://caves.etinaude.dev
