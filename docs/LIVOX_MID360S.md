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
| FAST-LIO2 (upstream `ROS2` branch `cc3c9e8`), for `run.sh --slam` | `~/livox/ws` |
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

## 2. ROS 2 + RViz

```bash
scripts/livox/run.sh                  # finds the lidar on 192.168.1.100-199
scripts/livox/run.sh 192.168.1.1XX    # or give its IP
```

Each run gets a session folder, `~/cave_maps/livox_<date>_<time>/`, used only if something is
saved. Options, in any order:

| Option | Meaning |
|---|---|
| `--slam` | Also run FAST-LIO2 and build a map (section 3) |
| `--record` | Record `/livox/lidar` and `/livox/imu` to an MCAP bag in `<session>/bag/` |
| `rviz:=false` | Don't open RViz |
| `xfer_format:=1` | Publish Livox `CustomMsg` instead of `PointCloud2`. FAST-LIO needs it, RViz can't show it. `--slam` sets it |
| `publish_freq:=20.0` | Point cloud rate in Hz (default 10) |

Topics, in frame `livox_frame`:
- `/livox/lidar`: `PointCloud2`, or `CustomMsg` with `xfer_format:=1`.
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

## 3. SLAM: building a map with FAST-LIO2

```bash
scripts/livox/run.sh --slam             # add --record to keep the raw data as well
```

FAST-LIO2 fuses the lidar with the built-in IMU, so it copes with a handheld rig tipping and
turning. Hold the rig still for the first couple of seconds, while FAST-LIO measures gravity and
the IMU biases. Then walk.

RViz opens with FAST-LIO's view, in frame `camera_init` (where the rig started):
- `/cloud_registered`: the latest scan, placed in the map.
- `/Laser_map`: the map so far.
- `/Odometry` and `/path`: where the rig is and where it has been.

**Ctrl-C in the terminal** saves the map to `<session>/map.pcd`, then stops everything.
Closing RViz doesn't stop SLAM. To save a snapshot without stopping:

```bash
ros2 service call /map_save std_srvs/srv/Trigger
```

Without `--slam`, `run.sh` only shows the live scans and builds no map.

The FAST-LIO settings are in `scripts/livox/fast_lio_mid360s.yaml`. They are upstream's Mid-360
settings, with the lidar-IMU offset fixed at the value from the Mid-360S manual. For narrow
passages, smaller `filter_size_surf` and `filter_size_map` (e.g. 0.2 m) keep more detail, at
some cost in CPU.

## Troubleshooting

| Symptom | Check |
|---|---|
| `No Ethernet link on eno2` | Is the lidar powered? Is the cable in `eno2`? For another port, set `LIVOX_IFACE=<name>` |
| `No lidar found` | The lidar takes a few seconds to boot after power-on. Pass its IP from the serial number, or read it in Viewer 2 |
| Lidar found but no points | The `ufw` rule above. Viewer 2 still open. A wrong IP passed to `run.sh` |
| Ctrl-C takes ~2 s | The driver ignores SIGINT, so the launch kills it after 2 s |
| `FAST-LIO isn't built` | `sudo apt install ros-jazzy-pcl-ros`, then `scripts/livox/setup.sh` |
| The SLAM map smears or the path jumps | Start with the rig still. Move more slowly. Featureless spots, such as a long smooth tube, give FAST-LIO little to match |

## Re-installing, or the Pi

Run `scripts/livox/setup.sh` again. It checks out the pinned commits, rebuilds, and skips
Viewer 2 on anything but x86_64, because Livox only ships it for x86_64. On the Pi, set
`LIVOX_IFACE=eth0` (or the right port) for `setup.sh`, `run.sh` and `viewer.sh`.
