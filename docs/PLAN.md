# Cave-Mapping Rig — Plan (rev 2, 2026-09-25)

Handheld, battery-powered cave mapper: Raspberry Pi + WitMotion WT901C IMU + two LDROBOT LD-D800
2D lidars (one horizontal, one tilted, default 45°) + a webcam for photo "pins". No GPS, no WiFi,
too dark for visual SLAM, and cave minerals may upset the magnetometer. The rig is developed and
tested on a laptop through a web UI; in the field its only interface is 3 LEDs and 3 buttons.

## Decisions

| Topic | Decision | Why |
|---|---|---|
| Platform | ROS 2 Jazzy, Ubuntu 24.04 (laptop and Pi) | LTS, all needed packages in apt |
| Carriage | Handheld | The horizontal lidar will tip with every step, so scans must be levelled with the IMU |
| SLAM | **Cartographer** (online 2D on the rig, offline 3D on the laptop) | Levels scans with IMU gravity, compensates motion during a scan, uses only accel + gyro (**the magnetometer is never read**), and has offline + point-cloud export tools. Replaces rf2o + robot_localization + slam_toolbox from rev 1 (rf2o is not in apt for Jazzy) |
| Final map | **Record raw data on the rig, rebuild on the laptop after the trip** | Loop closures move the trajectory. A cloud or pin placed live stays in the wrong place, but an offline rebuild uses the corrected trajectory. Also lower CPU and battery use on the Pi |
| Lidars | Horizontal = SLAM, tilted = 3D sweep | One tilted 2D lidar can't match scan-to-scan on its own |
| Field access | Wired only (USB-Ethernet at the entrance / after the trip) | No radio power draw; underground the rig is buttons + LEDs only |
| UI | Foxglove (3D/2D views) + small custom web panel (buttons, LEDs, pins) | Panel mirrors the physical buttons/LEDs exactly |

## Architecture

```
ON THE RIG (Pi; laptop for testing)                      OFFLINE (laptop, after the trip)
────────────────────────────────────                      ─────────────────────────────────
wt901c_node ──/imu/data──────┐                            session bag (MCAP)
ldlidar (h) ──/scan_horizontal┼─► cartographer 2D ─► TF    │
ldlidar (t) ──/scan_tilted ──┤    (live pose, LED1)        ├─► cartographer_offline_node (3D; 2D fallback)
usb_cam ─────/image_raw ─────┤                             │        └─► session.pbstream (optimised)
                             │   preview_cloud (rolling)   ├─► cartographer_assets_writer ─► cloud.ply/.pcd
HAL backend ◄─/hal/led_state─┤                             └─► pin_resolver ─► pins.json (final poses)
  (gpio|sim) ─/hal/button_event─► session_manager            viewer (web): cloud + pins + photos
                             │    (start/stop bag, storage)
                             └─► capture_node ─► photo + PhotoPin (stamp is the key)
health_aggregator ─► SystemHealth ─► LedState
```

**Frames:** `map → odom → base_link → {imu_link, horizontal_lidar_link, tilted_lidar_link, camera_link}`.
`base_link` sits at the horizontal lidar's optical centre. Cartographer's `tracking_frame` is
`imu_link` (required for 3D: the IMU must sit at the tracking frame's origin).
Tilt is the `tilted_lidar_tilt_deg` launch argument (positive = front of the scan plane tipped
down, so the tilted lidar sweeps floor ahead, ceiling behind, both walls).

**What gets recorded per session** (`~/cave_maps/<session_id>/`): `bag/` with `/imu/data`,
`/scan_horizontal`, `/scan_tilted`, `/tf_static`, `/hal/button_event`, `/cave_map/photo_pins`;
`photos/*.jpg`; `session.yaml` (rig geometry, tilt, software version). Live `/tf` is **not**
recorded: the offline Cartographer run would conflict with it.

## Packages

| Package | Contents |
|---|---|
| `cave_mapping_msgs` | `ButtonEvent`, `LedState`, `SystemHealth`, `PhotoPin`, `TriggerCapture.srv` — the contract that lets GPIO and web-sim HAL backends swap |
| `cave_mapping_description` | `cave_rig.urdf.xacro` (tilt variable), `rig_geometry.yaml` (measured offsets) |
| `cave_mapping_drivers` | `wt901c_node` (custom; no Jazzy driver in apt) — publishes accel (m/s², gravity included) + gyro at 100–200 Hz, mag only on a diagnostic topic; LD-D800 driver pulled via `.repos` (`ldlidar_stl_ros2`) |
| `cave_mapping_slam` | Cartographer Lua configs (online 2D, offline 3D, offline 2D), launch files, `preview_cloud_node` (tilted scans placed with the live pose, rolling window; preview only) |
| `cave_mapping_session` | `session_manager` (session dirs, rosbag2 record start/stop, storage check), `capture_node` |
| `cave_mapping_hal` | `gpio_backend` (Pi), `sim_backend` (laptop), `health_aggregator` (LED policy in YAML) |
| `cave_mapping_web` | foxglove_bridge + rosbridge launch, static control panel, offline map viewer |
| `cave_mapping_offline` | `rebuild_session` (offline SLAM → cloud export → pin resolution) |
| `cave_mapping_bringup` | `rig.launch.py` + laptop/pi wrappers that differ only in argument defaults; udev rules |

## Buttons and LEDs

| Button | Action |
|---|---|
| CAPTURE (press) | Burst of frames with locked exposure → keep the sharpest → pin it |
| SESSION (press) | Start / stop a mapping session (bag recording) |
| POWER (hold 3 s) | Stop the session, flush the bag, shut the Pi down cleanly (protects the SD card) |

| LED | Off | Solid | Slow blink | Fast blink |
|---|---|---|---|---|
| 1 SLAM | not running | tracking | degraded (slow down / backtrack) | lost |
| 2 Record | not recording | recording | — (3 slow blinks = capture failed) | brief = photo saved |
| 3 System | healthy | battery or storage low | critical | sensor fault / error |

All LED policy lives in one YAML in `health_aggregator`; backends only drive pins or the web dots.

## Risks / things to verify

1. **LD-D800 driver support** — confirm it's in `ldlidar_stl_ros2`'s product list and that the driver
   fills `time_increment` (Cartographer uses it to compensate motion during a scan).
2. **Cartographer 3D with two 2D lidars is unproven on this rig.** Try it in Stage 4; fallback is
   offline 2D (a correct plan view, elevation from the tilted lidar only, flattened on slopes).
   If steep/vertical caves matter, the upgrade path is a 3D lidar (e.g. Livox Mid-360 + FAST-LIO2);
   everything except `cave_mapping_slam` stays the same.
3. **WT901C timing** — set 115200 baud + 200 Hz output; no hardware timestamps, so stamp on
   receipt and measure latency. Cartographer rejects IMU messages whose accel/gyro covariance[0] is -1.
4. **Two identical lidars** share USB VID/PID → udev rules by physical port.
5. **Pi 4 vs 5 CPU headroom** — measure in Stage 7; record-only mode (no live SLAM) as a battery saver.

## Stages

0. **Skeleton** ← *current*: workspace, msgs, URDF with tilt variable + tests, `rig.launch.py`
   with robot model in Foxglove, dependency and build scripts.
1. **IMU**: `wt901c_node`; verify roll/pitch vs spirit level; show mag yaw is disturbed near steel.
2. **Horizontal lidar + online Cartographer 2D** (handheld walk test, with deliberate tipping) +
   `session_manager` recording + offline 2D rebuild smoke test.
3. **HAL sim + health aggregator + web panel**: 3 buttons, 3 LEDs, session control, pin gallery.
4. **Second (tilted) lidar**: preview cloud; offline 3D rebuild + `assets_writer` export; compare 3D vs 2D.
5. **Webcam + capture**: burst/exposure handling, pins resolved against the optimised trajectory.
6. **Offline viewer**: cloud + pins + photos in the browser.
7. **Pi port**: GPIO backend, systemd service, safe shutdown, CPU/battery profiling.
8. **Field rehearsal** in the dark: photo quality, battery runtime, LED visibility with gloves.
