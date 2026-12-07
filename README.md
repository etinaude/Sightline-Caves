<div align="center">

# Cave Mapping

**An open-source, ~£1,000 LiDAR rig and toolkit for surveying caves.**<br>
Scan underground, stitch the scans into one map, and share it in 3D on the web.

[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-3fb6a8)](LICENSE)
[![ROS 2 Jazzy](https://img.shields.io/badge/ROS_2-Jazzy-3fb6a8)](https://docs.ros.org/en/jazzy/)
[![Scan library](https://img.shields.io/badge/scans-caves.etinaude.dev-3fb6a8)](https://caves.etinaude.dev)

<img src="docs/assets/hero.gif" alt="A cave passage filling in with lidar points as the rig moves along it, coloured by height" width="100%">

<sub>A synthetic test passage being mapped, drawn the way the viewer draws it: coloured by height, with the ceiling cut away.</sub>

[**Browse the scans**](https://caves.etinaude.dev) · [Hardware](#-hardware) · [Quick start](#-quick-start) · [Docs](docs/)

</div>

## How it works

A Livox Mid-360S on a portable, battery-powered rig scans the passage. FAST-LIO2 turns the scans into a map in
real time, and a browser-based editor merges and cleans the maps and publishes them online.

|     | Step                                                       | Tool                       | Result                                           |
| --- | ---------------------------------------------------------- | -------------------------- | ------------------------------------------------ |
| 📸  | **Scan**: record lidar + IMU, build the map live           | `scripts/livox/*.sh`       | `~/cave_maps/livox_<time>/map.pcd`               |
| ✏️  | **Merge & refine**: align sessions, trim, make walls, mark | `scripts/map_merge.sh`     | `~/cave_maps/<name>/`                            |
| 🎨  | **Publish**: share it to explore and download              | the editor's _Publish_ tab | [caves.etinaude.dev](https://caves.etinaude.dev) |

## 🔧 Hardware

| Part                                                                                                                 |       ~Cost |
| -------------------------------------------------------------------------------------------------------------------- | ----------: |
| [**Livox Mid-360S**](https://livoxtech.com/mid-360s): 3D LiDAR + IMU                                                 |        £650 |
| [**NanoPi M5**](https://friendlyelec.com/index.php?route=product/product&product_id=309): 8 GB single-board computer |        £100 |
| [**SmallRig VT-05**](https://www.aliexpress.com/item/1005009718570411.html): action tripod with clip                 |         £20 |
| [**SmallRig Dual NP-F**](https://www.aliexpress.com/item/1005009039134404.html): hot-swap battery plate              |         £20 |
| **NP-F970** batteries (Amazon)                                                                                       |         £60 |
| 1 TB SSD (Amazon)                                                                                                    |         £70 |
| [Lens cover](https://www.aliexpress.com/item/1005013069593717.html)                                                  |         £20 |
| [D-tap cable](https://www.aliexpress.com/item/1005006029506887.html)                                                 |         £20 |
| [Waterproof buttons](https://www.aliexpress.com/item/1005009644685488.html)                                          |         £10 |
| ESP32 with mini OLED                                                                                                 |         £10 |
| Cable glands                                                                                                         |          £5 |
| Waterproof case (TBC)                                                                                                |         £30 |
| **Total**                                                                                                            | **~£1,000** |

- 🔋 **~6.5 h per NP-F970**: the lidar draws 5.5 W and the NanoPi 1.6 W idle, 3.6 W logging.
  Batteries swap without powering down.
- 💾 **~15 GB per hour** of raw recording (200,000 points/s, about 4 MB/s), so the 1 TB SSD
  holds around 65 hours.

## 🚀 Quick start

You need **Ubuntu 24.04** (or a derivative), plus:

| Tool                                        | Used for                             | Get it                                                                                                       |
| ------------------------------------------- | ------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| ROS 2 Jazzy + `ros-jazzy-pcl-ros`           | Scanning and SLAM                    | [ROS 2 install guide](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html), then apt (below) |
| Livox SDK2, ROS driver, FAST-LIO2, Viewer 2 | Scanning and SLAM                    | `scripts/livox/setup.sh` builds them in `~/livox`, no root                                                   |
| Python 3 with `venv`                        | The editor                           | apt (below); the editor installs Open3D itself on first run                                                  |
| [Bun](https://bun.sh) 1.4+                  | The editor's and website's interface | `curl -fsSL https://bun.sh/install \| bash`                                                                  |
| A Firebase project                          | Publishing only                      | [docs/WEBSITE.md](docs/WEBSITE.md)                                                                           |

```bash
git clone https://github.com/etinaude/cave-mapping.git && cd cave-mapping

# after adding the ROS 2 apt repository (install guide above):
sudo apt install ros-jazzy-desktop ros-dev-tools ros-jazzy-pcl-ros python3-venv
curl -fsSL https://bun.sh/install | bash

./scripts/livox/setup.sh       # Livox SDK, driver, FAST-LIO2 and Viewer 2 under ~/livox
```

<!-- TODO: merge this into one file to run

## Setup (Ubuntu 24.04 + ROS 2 Jazzy)

```bash
./scripts/install_deps.sh   # rosdep install for everything in src/ (uses sudo)
./scripts/build.sh          # colcon build --symlink-install
source install/setup.zsh     # or install/setup.bash in bash
```

Always build and test through `scripts/`: they force the system Python. If CMake picks up
PlatformIO's venv or the conda env instead, the build fails (they lack numpy/catkin_pkg). -->

## 📸 Scan

Plug the lidar into the computer's Ethernet port, then:

```bash
./scripts/livox/viewer.sh      # check it's alive in Livox Viewer 2
./scripts/livox/visualise.sh   # live point cloud in RViz
./scripts/livox/record.sh      # record lidar + IMU to ~/cave_maps/livox_<time>/bag
./scripts/livox/slam.sh        # build the map live with FAST-LIO2; Ctrl-C saves map.pcd
```

Wiring, network setup and troubleshooting: [docs/LIVOX_MID360S.md](docs/LIVOX_MID360S.md).

## ✏️ Merge & refine

```bash
./scripts/map_merge.sh         # opens the editor at http://localhost:8790
```

- **New scan**: drop the `map.pcd` of several sessions and press _Merge_. They are aligned by
  shape, and files that aren't the same place, or don't overlap enough, are refused.
- **View**: orbit or fly through, with plan and elevation views, measuring, height cuts,
  cross-sections, and colouring by height, intensity, scan or where the scans disagree. _Play
  the scan_ unveils the map in the order it was recorded, and, for sessions recorded since the
  path patch (re-run `setup.sh`), shows the scanner's route as a line growing with it.
- **Info**: the scan's name, cave and notes, the cave's entrance on a map, a photo of it, a
  description, tags such as through trip, wet, tight squeezes or good starter cave, and files to
  download (a survey, a trip report). Editable signed in, read-only otherwise and online. Online,
  the entrance shows to about 1 km unless you choose otherwise.
- **Edit**: trim stray points, build walls (a surface mesh), level, add markers, and save to
  `~/cave_maps/<name>/`.
- **Publish**: upload a scan to the online library, thinned to the point spacing you choose (a
  slider, or typed to the millimetre), then hide, replace or delete it later, and send changes
  to its Info with _Update online info_.

Signed in as the owner (avatar, top right), each scan's panel has View, Info, Edit and Publish
tabs.
Signed out, the editor is view-only.

More in [docs/MAP_MERGE.md](docs/MAP_MERGE.md).

## 🎨 Share

Published scans are at **[caves.etinaude.dev](https://caves.etinaude.dev)**: the same 3D viewer
(coloured by height or intensity), no sign-in, with each cave's Info, and one **Download** button
(bottom left) for a zip of everything: every point and a light copy (LAZ), the walls, markers,
details and a short README.

The site is static, on Cloudflare Pages, and rebuilds on every push to `main`. The scans live
in Firebase. To run it locally:

```bash
cd visualiser/web
cp .env.example .env           # then fill in the Firebase config
bun install && bun run dev     # http://localhost:5173
```

Hosting, security and file formats: [docs/WEBSITE.md](docs/WEBSITE.md).

## 📁 Repository layout

| Path                                      | What                                                                                                             |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| `scripts/livox/`                          | 📸 Lidar driver, recording and SLAM launchers                                                                    |
| `src/`                                    | 📸 ROS 2 packages for the rig: description, messages, bringup                                                    |
| `scripts/map_merge.sh`, `visualiser/*.py` | ✏️ The editor's local server: merging, finishing, publishing (Python, Open3D)                                    |
| `visualiser/web/`                         | ✏️🎨 The browser app (Svelte), built both as the editor and as the website                                       |
| `visualiser/firebase/`                    | 🎨 Online library rules and storage settings (`scripts/map_merge_firebase.sh`)                                   |
| `visualiser/tests/`                       | Editor tests: `scripts/test_map_merge.sh`                                                                        |
| `docs/`                                   | Guides for [scanning](docs/LIVOX_MID360S.md), [the editor](docs/MAP_MERGE.md) and [the website](docs/WEBSITE.md) |

## License

[GPL-3.0](LICENSE)
