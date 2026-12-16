<div align="center">

# Cave Mapping

**An open-source, ~£1,000 LiDAR rig and toolkit for surveying caves.**<br>
Scan underground, stitch the scans into one map, and share it in 3D on the web.

[![CI](https://github.com/etinaude/cave-mapping/actions/workflows/ci.yml/badge.svg)](https://github.com/etinaude/cave-mapping/actions/workflows/ci.yml)
[![License: GPL v3](https://img.shields.io/badge/license-GPLv3-3fb6a8)](LICENSE)
[![ROS 2 Jazzy](https://img.shields.io/badge/ROS_2-Jazzy-3fb6a8)](https://docs.ros.org/en/jazzy/)
[![Scan library](https://img.shields.io/badge/scans-caves.etinaude.dev-3fb6a8)](https://caves.etinaude.dev)

<img src="docs/assets/hero.gif" alt="A cave passage filling in with lidar points as the rig moves along it, coloured by height" width="100%">

<sub>A synthetic test passage being mapped, drawn the way the viewer draws it: coloured by height, with the ceiling cut away.</sub>

[**Browse the scans**](https://caves.etinaude.dev) · [Install](#-install) · [Hardware](#-hardware) · [Troubleshooting](#-troubleshooting)

</div>

A Livox Mid-360S on a battery-powered rig scans the passage, FAST-LIO2 builds the map in real
time, and a browser-based editor merges, cleans up and publishes the maps.

## 🚀 Install

On Ubuntu 24.04 or a derivative: a PC (KDE neon, …), or the rig's single-board computer (a
NanoPi M5 with FriendlyElec's Ubuntu 24.04, a Raspberry Pi 4 or 5 with Ubuntu Server 24.04, …).
Plug everything in first: the lidar, powered, on Ethernet; the button and display
[on the header](#-record-button--display); and the display's USB, so it can be flashed. Then, as
your normal user:

```bash
curl -fsSL https://raw.githubusercontent.com/etinaude/cave-mapping/main/install.sh | bash
```

It clones the project into `~/cave-mapping` (set `CAVE_MAPPING_DIR` to change), asks for sudo
for apt, and installs ROS 2 Jazzy, Bun, the Livox SDK, driver, FAST-LIO2 and Viewer 2 (x86-64
only) under `~/livox`, and the editor. On a single-board computer it also flashes the display and
starts the [record button and display](#-record-button--display) at boot; `--rig` or `--no-rig`
(`… | bash -s -- --rig`) overrides that. It finds the lidar's Ethernet port and the
board's pins, saves them in `~/.config/cave-mapping/config` (yours to edit), and ends with
anything left to do by hand, such as a reboot to turn a Pi's UART on. From a clone,
`./install.sh` does the same around it. Open a new terminal afterwards; re-run it to update.

- If the system isn't on the SSD (an SD card or eMMC), mount the SSD at `~/cave_maps`: recordings
  go there.

Publishing to an online library of your own needs accounts: see
[Your own online library](#-your-own-online-library).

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
| ESP32-2424S012: ESP32-C3 with a 1.28" round screen                                                                   |         £10 |
| Cable glands                                                                                                         |          £5 |
| Waterproof case (TBC)                                                                                                |         £30 |
| **Total**                                                                                                            | **~£1,000** |

- 🔌 The lidar takes 9–27 V (at 12 V, at least 1.5 A for its 18 W start-up) through Livox's M12
  1-to-3 splitter, sold separately, which also breaks out its Ethernet.
- 🔋 **~6.5 h per NP-F970**: the lidar draws 5.5 W and the NanoPi 1.6 W idle, 3.6 W logging.
  Batteries swap without powering down.
- 💾 **~15 GB per hour** of raw recording, so the 1 TB SSD holds around 65 hours.
- 🖥️ Any Ubuntu 24.04 board with Ethernet can stand in for the NanoPi. The installer knows the
  pins of the NanoPi M5 and the Raspberry Pi 4 and 5.

## 📸 Scan

Power the lidar and plug it into the Ethernet port the installer found (`LIVOX_IFACE` in
`~/.config/cave-mapping/config`; `ip -br link` lists the ports). Without that setting, any wired
port works, a USB adapter too: the scripts use the one with a link. Then:

```bash
scripts/livox/viewer.sh              # check it in Livox Viewer 2; close it before the others
scripts/livox/visualise.sh           # live point cloud in RViz
scripts/livox/slam.sh                # build the map live with FAST-LIO2 into <session>/map.pcd
scripts/livox/record.sh              # or record raw lidar + IMU to <session>/bag...
scripts/livox/map_bag.sh <session>   # ...and map it later, as slam.sh would have
scripts/livox/glim_bag.sh <session>  # ...or with GLIM, loops closed, into <session>_glim
scripts/livox/glim_join.sh <a> <b>   # join GLIM-mapped sessions, in the order scanned
```

- **Hold the rig still until the first scan shows in RViz** (~10 s) while FAST-LIO2 measures
  gravity and the IMU biases, then walk slowly. Do the same when recording.
- **It's saved as it's made**: the map, the scanner's route (`map.path.csv`, which the editor
  replays) and the bag reach the disk every 10 s (`LIVOX_SYNC_SECONDS`), so a power cut loses at
  most the last 10 s. Ctrl-C saves the rest and stops; closing RViz doesn't. On long sessions
  RViz shows only the latest million points.
- **On long trips, record and map at home.** `record.sh` shows how long until the disk is full.
  `map_bag.sh` maps as fast as the computer can (about 25 times real time on a laptop), several
  can run at once, and it opens a bag cut off by a power cut.
- **The scripts keep the computer from sleeping while they run**, but not a laptop with its lid
  shut under KDE: set System Settings → Power Management → "When laptop lid closed" to "Do
  nothing" while scanning.
- **To close loops, map a bag with GLIM.** FAST-LIO2 never corrects the path behind it, so a
  place visited twice can come out twice. `glim_bag.sh` maps the bag with
  [GLIM](https://koide3.github.io/glim/) on the CPU, then fits every place the walk came back to
  onto its first visit and bends the walk to agree. On the 2026-12-11 32 min session the
  courtyard came back 3-7 m off, two copies of it; closed, its revisits agree to 2-7 cm. It only
  reads the bag, and writes `map.pcd` and `map.path.csv` into `<session>_glim`, which the editor
  lists as a scan. `glim_join.sh A B ...` joins sessions mapped this way into one map, closing
  loops across them too: start each session within about 1 m of where the last one ended. Both
  need the editor's Python (`scripts/map_merge.sh --setup`). Install GLIM once (it isn't in
  install.sh, as it needs a third-party package source):
  `curl -s --compressed https://koide3.github.io/ppa/ubuntu2404/KEY.gpg | gpg --dearmor | sudo tee /etc/apt/trusted.gpg.d/koide3_ppa.gpg >/dev/null`,
  then `echo "deb [signed-by=/etc/apt/trusted.gpg.d/koide3_ppa.gpg] https://koide3.github.io/ppa/ubuntu2404 ./" | sudo tee /etc/apt/sources.list.d/koide3_ppa.list`
  and `sudo apt update && sudo apt install ros-jazzy-glim-ros && sudo ldconfig` (GTSAM lands in
  `/usr/local/lib` without the linker being told). Its settings for the Mid-360S
  are in `scripts/livox/glim_mid360s.json`.
- `<session>` is `~/cave_maps/livox_<date>_<time>/`, or `-o DIR`. `slam.sh --record` keeps the
  raw bag too.
- The scripts find the lidar themselves, or take its IP as the first argument. Launch arguments
  such as `rviz:=false` go last (see `scripts/livox/mid360s.launch.py`); `--help` lists the rest.
- `record.sh` records Livox's `CustomMsg`, which keeps each point's time for SLAM but which RViz
  can't show: aim with `visualise.sh` first, or add `xfer_format:=0` for `PointCloud2`.
- FAST-LIO2's settings, tuned for tight passages, are in `scripts/livox/fast_lio_mid360s.yaml`
  (`slam_config:=FILE` to use another).
- Viewer 2 (x86_64 only) also updates the lidar's firmware, from
  [Livox's downloads](https://www.livoxtech.com/mid-360s/downloads).
- ROS topics: `/livox/lidar` and `/livox/imu`; SLAM adds `/cloud_registered`, `/Laser_map`,
  `/Odometry` and `/path`. For Foxglove instead of RViz, run
  `ros2 launch foxglove_bridge foxglove_bridge_launch.xml` and connect to `ws://localhost:8765`.
- `nmcli connection down livox-mid360s` gives the port back to your normal network.

## 🔘 Record button & display

On the rig, a waterproof button starts and stops recording, and a round screen on an ESP32 shows
how it's going. On a single-board computer, the installer runs both as the `cave-rig` service,
started at boot.

<img src="docs/assets/display.png" alt="The display's screens: ready, starting, hold still, recording, saving, error, no signal" width="100%">

- **Press** to record into `~/cave_maps/livox_<date>_<time>/`, and hold the rig still while the
  screen counts down. **Press** again to stop, and wait for _Saving_ to end before pulling the
  battery. Recording stops by itself before the SSD fills up. Map it later with `map_bag.sh`.
- Settings, such as the pins, the UART, and `RIG_MODE=slam` to build the map as it records, are
  in `~/.config/cave-mapping/config`; then `sudo systemctl restart cave-rig`.
  `journalctl -u cave-rig -f` shows what it's doing. Stop the service to use the scripts by hand.

Wiring, by header pin number (3.3 V logic). On other boards, set `RIG_BUTTON` and `RIG_SERIAL`.

| To                        | NanoPi M5 (30-pin)         | Raspberry Pi 4 or 5 (40-pin) |
| ------------------------- | -------------------------- | ---------------------------- |
| The button                | 7 (`GPIO4_A5`) and 9 (GND) | 11 (`GPIO17`) and 9 (GND)    |
| The display's 5 V and GND | 4 and 6                    | 4 and 6                      |
| The display's RX (GPIO20) | 11 (UART8 TX)              | 8 (UART0 TX)                 |

```bash
scripts/rig/flash_display.sh                            # flash the display on USB, from any computer
scripts/rig/rig.py --button key --serial /dev/ttyACM0   # try it at a desk: Enter is the button
scripts/rig/display_check.py --show 5                   # test the display on USB: every screen, 5 s each
```

The installer flashes the display on the rig; the flash script installs
[PlatformIO](https://platformio.org) if it's missing. The display's pins and panel settings are
in `display/include/board.hpp`.

## ✏️ Merge & refine

```bash
scripts/map_merge.sh         # the editor, at http://localhost:8790
```

It opens on the Scans page: the online library, then everything in `~/cave_maps` (This computer);
a published scan that's on this computer opens as that one, to edit. Signed in as the owner
(avatar, top right), each scan has the tabs below, with Publish pinned at the foot of each; signed
out it's view-only, unless no online library is set up. `?` lists the keys.

| Tab                       | What                                                                                                                                                                                                                                                                                                                                                                                                                                                                     |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **New scan** (the + card) | Drop several sessions' `map.pcd` (or their folders) and press _Merge_. They're aligned by shape (a session started where another ended is tried there first); files that aren't the same place, or overlap too little, are refused with the reason. The first file keeps its frame.                                                                                                                                                                                      |
| **View**                  | Orbit or fly through, plan and elevation, measure, cross-sections, markers. Colour by height, intensity, scan or _fit_ (where merged scans disagree; grey means only one saw it). The bar on the right hides above or below a height, or an intensity when coloured by it. The timeline under the view replays it (Space plays).                                                                                                                                         |
| **Info**                  | The cave (it names the scan), a description, the entrance on a map with a photo of it, tags, files to download, and the scan's details (points, size, trims). Changes save by themselves.                                                                                                                                                                                                                                                                                |
| **Edit**                  | Trim stray points, make walls (a mesh), level (click three floor points), then _Save_ to `~/cave_maps/<name>/`. Nothing is overwritten: editing a saved scan saves a new one, with its Info and markers.                                                                                                                                                                                                                                                                 |
| **Publish**               | Upload to the online library, thinned to a point spacing you choose (5 cm keeps the walls' texture; the viewer shows up to 2 M points). Place markers here, with photos taken at them (the camera): they go online with it. Choose a cover photo, shown on its card in the online library in place of the view from above. Make it public or hidden. Publishing it again uploads only what changed (just the Info, say); _Delete from the online library_ takes it down. |

Merging from a terminal (PCD, PLY, XYZ or PTS):

```bash
scripts/map_merge.sh A/map.pcd B/map.pcd -o ~/cave_maps/survey_1 --view   # merge, then explore
scripts/map_merge.sh --view map.pcd                                         # explore one map
scripts/map_merge.sh --help                                                 # overlap, voxel, spacing
```

| File                                                       | What                                                                                       |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| `merged.pcd`, `<name>.pcd`                                 | Points: x y z, intensity, `source` (input file, from 0), and `time` if a route was saved   |
| `*.ply`                                                    | The same, coloured by height                                                               |
| `*.path.csv`                                               | The scanner's route: `time,x,y,z,…`                                                        |
| `<name>_walls.ply`, `<name>_walls.obj`                     | The walls                                                                                  |
| `markers.json`, `markers.csv`, `photos/`                   | Markers (the Publish tab): name, x y z, note, their photos (WebP, at most 1600 px, no GPS) |
| `info.json`, `entrance.webp`, `attachments/`, `cover.webp` | The Info tab, and the Publish tab's cover photo                                            |
| `report.json`                                              | Transforms, fit scores, trims, levelling and settings                                      |

Merges are thinned to one point per 2 cm (`--resolution`). Levelled scans are saved with +z up.

- Give sessions at least 5 m of passage in common: start each a little before the last ended.
- The merge is rigid, so a session that drifted lines up only where it overlaps, and may be
  refused. Sessions mapped with GLIM can be bent together instead: `glim_join.sh`.
- Featureless or look-alike places may be refused as ambiguous.
- The editor only answers on `localhost`. Its caches in `~/.cache/cave-mapping` are safe to
  delete.

## 🎨 Share

Published scans are at **[caves.etinaude.dev](https://caves.etinaude.dev)**: the same viewer, each
cave's Info, and _Download scan_ (bottom left), a zip of every point and a light copy (LAZ), the
walls (PLY), markers and their photos, details and a README. Visitors don't sign in. A cave's
entrance is shown to about 1 km unless its Info makes it exact or hides it, and photos lose their
GPS position. On a phone the map fills the screen and the rest is in the sheet at the bottom: tap or
pull it up. Phones only browse; scans are changed on a computer.

## 🌐 Your own online library

Publishing needs a Firebase project (data, files and sign-in) and, for the website, Cloudflare
Pages. Everything else works without them.

1. In the [Firebase console](https://console.firebase.google.com), create a project and enable
   Storage (the paid Blaze plan: set a budget alert), Firestore in production mode in the same
   location, and Authentication with Google. Replace the project ID `cave-mapping` in
   `visualiser/.firebaserc` and `scripts/map_merge_firebase.sh` with yours.
2. Copy `visualiser/web/.env.example` to `visualiser/web/.env` and fill it in from Project
   settings → Your apps. Put `OWNER_EMAIL=<your Google address>` in `visualiser/.env`. Both are
   gitignored.
3. Install the [Firebase CLI](https://firebase.google.com/docs/cli) and
   [gcloud](https://cloud.google.com/sdk/docs/install), then:

   ```bash
   scripts/map_merge_firebase.sh deploy   # the security rules (stops if Firestore has no database yet)
   scripts/map_merge_firebase.sh cors     # lets browsers fetch the scans' files
   ```

4. Restrict the API key (Google Cloud console → APIs & Services → Credentials → Browser key →
   Websites) to your site, `*.<project>.pages.dev/*` and `localhost/*`, and add the same domains
   to Firebase Authentication → Settings → Authorized domains.
5. In Cloudflare: Workers & Pages → Create → Pages → Connect to Git, pick this repository, and
   set:

   | Setting                         | Value                                                                                                                                                         |
   | ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
   | Production branch               | `main`                                                                                                                                                        |
   | Root directory (_Advanced_)     | `visualiser/web`                                                                                                                                              |
   | Build command                   | `bun install --frozen-lockfile && bun run check && bun run build`                                                                                             |
   | Build output directory          | `build`                                                                                                                                                       |
   | Variables (Production, Preview) | `SKIP_DEPENDENCY_INSTALL=1`, `BUN_VERSION=1.4.5`, the six `VITE_FIREBASE_*` from `.env`, and `VITE_CONTACT_EMAIL` (who `/access` says to ask for edit access) |

   Then set _Build watch paths_ to `visualiser/web/*` and add your domain. Every push to `main`
   publishes the site, and other branches get previews at `<branch>.<project>.pages.dev`. To
   deploy without Git instead:

   ```bash
   cd visualiser/web && bun run build && bunx wrangler pages deploy build --project-name <project>
   ```

   `visualiser/web/functions/` goes with it (Pages looks for it in the root directory, not in
   `build`): it writes each scan's title, description and picture into its page for link
   previews on WhatsApp, Discord, Facebook and the like, reading `VITE_FIREBASE_PROJECT_ID`.
   Scans live at `/scans/<name>`; older `/scans/<id>` links are sent on there.

Only the owner's verified Google address, filled into the rules when they're deployed, can write
or see hidden scans. Anyone else who signs in is signed out again. The Firebase config in the
site isn't a secret: the rules protect the data, and the key restriction protects your quota.

## 🧪 Development

The editor and the website are one Svelte app in `visualiser/web`. `map_merge.sh` rebuilds the
editor whenever its sources change and serves it from `visualiser/` (Python, Open3D); Cloudflare
builds the website.

```bash
cd visualiser/web
bun run watch    # rebuild the editor on each change; run scripts/map_merge.sh and reload the page
bun run dev      # the website at http://localhost:5173, live (needs .env)
bun run check    # type-check
bun run test     # unit tests
bun run format   # Prettier
```

```bash
scripts/test_map_merge.sh                  # the editor's Python tests (slow; pytest arguments pass through)
scripts/test_map_merge.sh -m "not slow"    # the same without the slow merges, as CI runs them
scripts/map_merge_firebase.sh test         # the security rules' tests
scripts/map_merge_firebase.sh emulators    # Firebase on this computer, the website at http://localhost:5050
MAP_MERGE_EMULATORS=1 scripts/map_merge.sh # the editor on the emulators
scripts/build.sh && scripts/test.sh        # the rig's ROS packages in src/
python3 -m unittest discover -s scripts/rig # the button and display service's tests
pio run -e preview -t exec                 # draw every display screen to display/preview.png (needs libsdl2-dev)
```

The emulators need Java 21 and the Firebase CLI; sign in on them by running
`__testSignIn('owner@example.test')` in the browser's console. Build ROS code through `scripts/`:
they make sure the system Python is used.

To contribute, see [CONTRIBUTING](.github/CONTRIBUTING.md); report security problems
[privately](.github/SECURITY.md).

## 🩺 Troubleshooting

| Symptom                                                         | Fix                                                                                                            |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `No Ethernet link on <port>`                                    | Power the lidar and plug it into that port, or set `LIVOX_IFACE` in `~/.config/cave-mapping/config`            |
| `No lidar found`                                                | Wait a few seconds after power-on, or pass its IP: `192.168.1.1XX`, XX being the last two digits of its serial |
| Lidar found but no points, or `bind failed`                     | Close Viewer 2 or the other script. With ufw on: `sudo ufw allow in on eno2 from 192.168.1.0/24`               |
| `FAST-LIO isn't built`                                          | Re-run `./install.sh`                                                                                          |
| The map smears or the path jumps                                | Start with the rig still and move more slowly; start sessions where there's detail (a junction, boulders)      |
| The power was cut mid-scan                                      | The map is there up to its last 10 s. Map a bag with `map_bag.sh <session>`, which repairs it first            |
| ROS build fails without numpy or catkin_pkg                     | A venv or conda env is active (PlatformIO's, say): build through `scripts/`                                    |
| A published scan won't open (_Can't download the scan's files_) | `scripts/map_merge_firebase.sh cors`                                                                           |
| _Sign-in isn't allowed from this address_                       | Add the domain to Firebase Auth's authorized domains; open the editor at `localhost`, not `127.0.0.1`          |
| `vite: command not found` on Cloudflare                         | Remove `NODE_ENV=production` from the Pages variables                                                          |
| The display says _No signal_                                    | `scripts/rig/setup.sh --check`, then `journalctl -u cave-rig`; check the TX pin goes to the display's RX       |
| The button does nothing                                         | `journalctl -u cave-rig` says why; `gpioinfo` lists the line names `RIG_BUTTON` takes                          |
| The display's colours are inverted, or the picture is mirrored  | `PANEL_INVERT` or `PANEL_ROTATION` in `display/include/board.hpp`, then flash it again                         |

## License

[GPL-3.0](LICENSE)
