# Livox Mid-360S bench test

How to get the Mid-360S showing points on the laptop: first in Livox Viewer 2, then in ROS 2,
then building a map with FAST-LIO2.

## What's installed

`scripts/livox/setup.sh` installs everything below without root. It is safe to re-run. The one
apt package it needs, for FAST-LIO, must be installed first:

```bash
sudo apt install ros-jazzy-pcl-ros
```

| What | Where |
|---|---|
| ROS 2 Jazzy (`ros-jazzy-desktop`, from apt) | `/opt/ros/jazzy`. Jazzy is the LTS for Ubuntu 24.04, which neon is built on, and the driver supports it |
| Livox-SDK2 (upstream master `c0796f0`) | `~/livox/sdk` |
| `livox_ros_driver2` 1.2.8 (upstream master `2144554`), built for Jazzy | `~/livox/ws` |
| FAST-LIO2 (upstream `ROS2` branch `cc3c9e8`, with `scripts/livox/fast_lio_path.patch`), for `slam.sh` | `~/livox/ws` |
| Livox Viewer 2 v2.5.9 for Linux | `~/livox/viewer2` |
| Mid-360S manual, firmware 35.01.0113 and its release notes | `~/livox/downloads` |
| NetworkManager profile `livox-mid360s`: `eno2` = `192.168.1.50/24`, no default route, not autoconnect | `nmcli connection show livox-mid360s` |

`ufw` is active on this laptop but let the lidar's data through on the first test. If the lidar
is found but no points arrive, allow the lidar subnet on the lidar port:

```bash
sudo ufw allow in on eno2 from 192.168.1.0/24 comment 'Livox Mid-360S'
```

## Hardware

- **Power:** 9–27 V DC, 12 V recommended. Start-up draws 18 W for about 8 s, so at 12 V the
  supply must give at least 1.5 A. Below 0 °C the lidar heats itself at up to 14 W for up to
  10 minutes.
- **Cable:** the Livox M12 1-to-3 splitter (sold separately) breaks out power wires, function
  wires and an RJ-45. Plug the RJ-45 into `eno2`, or set `LIVOX_IFACE` to another port, e.g.
  a USB-Ethernet adapter (`ip -br link` lists them).
- **Address:** the lidar ships at `192.168.1.1XX`, where XX is the last two digits of the
  serial number on its label. Our unit is at `192.168.1.161` (MAC `f8:40:68:6e:f7:9a`) and
  links at 100 Mb/s.

## 1. Livox Viewer 2 (no ROS)

```bash
scripts/livox/viewer.sh
```

This puts `eno2` on `192.168.1.50` and opens the viewer, which finds the lidar by itself. If the
viewer shows points, the power, cable and network are fine.

The viewer can also update the firmware. The latest file is
`~/livox/downloads/firmware/LIVOX_MID360S_FW_35.01.0113.bin`; its MD5 matches the release notes.

Close the viewer before step 2: the lidar talks to one program at a time.

## 2. ROS 2: three modes

| Script | What it does | Saves |
|---|---|---|
| `scripts/livox/visualise.sh` | Live point cloud in RViz | Nothing |
| `scripts/livox/record.sh` | Records the raw lidar and IMU data, to map from later | `<session>/bag/` |
| `scripts/livox/slam.sh` | Real-time SLAM: FAST-LIO2 builds the map in RViz as you move | `<session>/map.pcd` and `<session>/map.path.csv`, plus `<session>/bag/` with `--record` |

Each script finds the lidar on 192.168.1.100-199, or takes its IP as the first argument.
`<session>` is `~/cave_maps/livox_<date>_<time>/`, or the folder given with `-o DIR`. **Ctrl-C**
stops any of them; `slam.sh` saves the map first. `--help` prints each script's options.

```bash
scripts/livox/visualise.sh
scripts/livox/record.sh -o ~/cave_maps/entrance_test
scripts/livox/slam.sh --record
```

Launch arguments go after the options, e.g. `rviz:=false` or `publish_freq:=20.0`. The full list
is in `scripts/livox/mid360s.launch.py`.

**Recording format.** `record.sh` records the Livox `CustomMsg` format, because it keeps each
point's capture time, which SLAM needs to undo the rig's motion during a scan. RViz and Foxglove
can't display it, so `record.sh` shows progress lines instead of a picture: aim the lidar with
`visualise.sh` first. Add `xfer_format:=0` to record viewable `PointCloud2` instead. A bag grows
by about 4 MB/s, or 15 GB per hour.

Topics, in frame `livox_frame`:
- `/livox/lidar`: `PointCloud2` in `visualise.sh`, `CustomMsg` in `record.sh` and `slam.sh`.
- `/livox/imu`: the built-in IMU at 200 Hz.

The driver only creates these topics once data arrives.

To check the rates from another terminal:

```bash
source ~/livox/ws/install/setup.zsh
ros2 topic hz /livox/lidar    # ~10 Hz
ros2 topic hz /livox/imu      # ~200 Hz
```

First bench test (2026-12-05): `/livox/lidar` at 9.8 Hz with ~20,000 points per cloud
(200k points/s), and `/livox/imu` at 200 Hz.

To use Foxglove instead of RViz, start `ros2 launch foxglove_bridge foxglove_bridge_launch.xml`
and connect to `ws://localhost:8765`.

After the test, `nmcli connection down livox-mid360s` takes `eno2` off the lidar subnet.

## 3. More on SLAM

FAST-LIO2 fuses the lidar with the built-in IMU, so it copes with a handheld rig tipping and
turning. It starts 8 s after the driver (`slam_delay:=`): when the driver starts, it first sends
a burst of queued data, and FAST-LIO initialised on that burst diverged. **Hold the rig still
until the first scan shows in RViz** (about 10 s), while FAST-LIO measures gravity and the IMU
biases. Then walk.

RViz opens with FAST-LIO's view, in frame `camera_init` (where the rig started):
- `/cloud_registered`: the latest scan, placed in the map.
- `/Laser_map`: the map so far.
- `/Odometry` and `/path`: where the rig is and where it has been.

**Ctrl-C in the terminal** saves the map to `<session>/map.pcd`, then stops everything.
Closing RViz doesn't stop SLAM. To save a snapshot without stopping:

```bash
ros2 service call /map_save std_srvs/srv/Trigger
```

`setup.sh` patches FAST-LIO (`scripts/livox/fast_lio_path.patch`) to save, with the map,
`<session>/map.path.csv`: where the lidar was at each scan (`time,x,y,z,qx,qy,qz,qw`, seconds
since the first scan), and to keep in each point of `map.pcd` the time it was scanned, in the
`curvature` field. The editor draws that path in View and plays the map by it
([MAP_MERGE.md](MAP_MERGE.md#the-scanners-path)). Sessions saved before the patch have no path.
If the service answers `Map saved, but not its path.`, the map is fine and only the path file
couldn't be written.

The FAST-LIO settings are in `scripts/livox/fast_lio_mid360s.yaml`; `slam_config:=FILE` uses
another file. They are upstream's Mid-360 settings with three changes:
- the lidar-IMU offset is fixed at the value from the Mid-360S manual;
- points closer than 0.3 m are dropped (upstream: 0.5 m), which still keeps most of the
  operator's body out;
- the map is kept at 0.2 m resolution (upstream: 0.5 m).

The last two are for tight spaces. With the lidar at rest among objects 0.2–2.8 m away, the
pose drifted 0.98 m in 40 s with upstream's settings and 0.09 m with these.

First SLAM test (2026-12-05, lidar at rest): the pose stayed within 3 cm over 30 s.

To join the maps of several sessions into one, use `scripts/map_merge.sh`
([MAP_MERGE.md](MAP_MERGE.md)).

## Troubleshooting

| Symptom | Check |
|---|---|
| `No Ethernet link on eno2` | Is the lidar powered? Is the cable in `eno2`? For another port, set `LIVOX_IFACE=<name>` |
| `No lidar found` | The lidar takes a few seconds to boot after power-on. Pass its IP from the serial number, or read it in Viewer 2 |
| Lidar found but no points, or `bind failed` | Another script or Viewer 2 still has the lidar. The `ufw` rule above. A wrong IP |
| The scripts stopped working after the laptop slept | Nothing to fix: the next script you start puts `eno2` back on the lidar subnet |
| Ctrl-C takes ~2 s | The driver ignores SIGINT, so the launch kills it after 2 s |
| `FAST-LIO isn't built` | `sudo apt install ros-jazzy-pcl-ros`, then `scripts/livox/setup.sh` |
| The SLAM map smears or the path jumps | Start with the rig still. Move more slowly. Featureless spots, such as a long smooth tube, give FAST-LIO little to match |

## Re-installing, or the Pi

Run `scripts/livox/setup.sh` again. It checks out the pinned commits, re-applies the path patch
to FAST-LIO, rebuilds, and skips
Viewer 2 on anything but x86_64, because Livox only ships it for x86_64. On the Pi, set
`LIVOX_IFACE=eth0` (or the right port) for all the scripts.
