# cave-mapping

Design and roadmap: [docs/PLAN.md](docs/PLAN.md). Current stage: **0 — skeleton**.

## Setup (Ubuntu 24.04 + ROS 2 Jazzy)

```bash
./scripts/install_deps.sh   # rosdep install for everything in src/ (uses sudo)
./scripts/build.sh          # colcon build --symlink-install
source install/setup.zsh     # or install/setup.bash in bash
```

Always build and test through `scripts/`: they force the system Python. If CMake picks up
PlatformIO's venv or the conda env instead, the build fails (they lack numpy/catkin_pkg).

## Run

```bash
ros2 launch cave_mapping_bringup rig.launch.py tilted_lidar_tilt_deg:=45
```

Open Foxglove Studio → _Open connection_ → `ws://localhost:8765`, and add a 3D panel to see the rig
model and TF tree. Change `tilted_lidar_tilt_deg` to match the measured mount angle. Measure the
other sensor offsets and record them in
[rig_geometry.yaml](src/cave_mapping_description/config/rig_geometry.yaml).

| Launch argument         | Default     | Meaning                                                                                            |
| ----------------------- | ----------- | -------------------------------------------------------------------------------------------------- |
| `tilted_lidar_tilt_deg` | `45.0`      | Tilt of the 3D-sweep lidar; positive tips the front of its scan plane down                         |
| `use_tilted_lidar`      | `true`      | Include the tilted lidar                                                                           |
| `use_camera`            | `true`      | Include the camera                                                                                 |
| `use_foxglove`          | `true`      | Run `foxglove_bridge`                                                                              |
| `foxglove_address`      | `127.0.0.1` | Bridge interface. The bridge has no authentication, so keep it on localhost or the Pi's wired link |
| `use_sim_time`          | `false`     | Use `/clock` for bag replay                                                                        |

## Livox Mid-360S test

```bash
./scripts/livox/setup.sh    # once: Livox SDK, ROS 2 driver and Viewer 2 under ~/livox (no root)
./scripts/livox/viewer.sh   # Livox Viewer 2
./scripts/livox/visualise.sh   # live point cloud in RViz
./scripts/livox/record.sh      # record lidar + IMU to ~/cave_maps/livox_<time>/bag (or -o DIR)
./scripts/livox/slam.sh        # real-time FAST-LIO2 map in RViz; Ctrl-C saves map.pcd
```

[docs/LIVOX_MID360S.md](docs/LIVOX_MID360S.md) covers wiring, the one-time firewall rule and
troubleshooting.

## Merge scans

```bash
./scripts/map_merge.sh         # drop several map.pcd files (or session folders) in the browser
./scripts/map_merge.sh A.pcd B.pcd --view   # or merge in the terminal, then explore the result
```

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

## Test

```bash
./scripts/test.sh
./scripts/test_map_merge.sh   # the scan merge
```

## Packages

- `cave_mapping_msgs` — button, LED, health and photo-pin interfaces
- `cave_mapping_description` — URDF/TF tree with the tilt as a launch argument
- `cave_mapping_bringup` — top-level launch
