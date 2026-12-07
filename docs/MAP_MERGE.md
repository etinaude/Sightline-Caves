# The editor: merging, finishing and publishing scans

`scripts/map_merge.sh` is the editor, run on the computer with the scans: it merges several scans
of the same place into one map, finishes it (trims stray points, makes walls, saves a final
scan), opens everything in a 3D explorer in the browser, and publishes scans to the online
library and manages them there. A scan is typically the `map.pcd` that `slam.sh` saves. If the
files aren't of the same place, or don't overlap enough to be fitted together, it stops with an
error that says which file and why, and writes nothing. The public website that shows the
published scans is described in [WEBSITE.md](WEBSITE.md).

## Use

```bash
scripts/map_merge.sh
```

This opens the interface in the browser. Drop `map.pcd` files, or whole session folders, onto
it. Every session's file is called `map.pcd`, so in a dropped folder the files are labelled by
folder name. A session's `map.path.csv` (where the scanner went; see *The scanner's path* below)
goes with its `map.pcd` when it's in the dropped folder or dropped with it: the list shows
"· path". Then press **Merge**. The first run sets up `~/livox/venv` (Open3D, about 600 MB,
no root) and builds the interface with [Bun](https://bun.sh) (see *The interface* below). Ctrl-C
in the terminal stops the interface.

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
| `merged.path.csv` | Where the scanner went, if the scans' paths were saved (below); `merged.pcd` and `merged.ply` then have each point's `time` too |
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
- **Where the scanner went:** with a scan whose path was saved (*The scanner's path* below), a
  line along the scanner's route, faint where walls hide it, and its length in time. On by
  default; the checkbox hides it. Scans without a path don't have the checkbox.
- **Play the scan:** the map unveils as it was recorded, over 15 seconds, the newest points
  brighter; the slider under it goes to any moment, and *Show all* ends it.
  - With a path, it goes by the recording's clock: the scanner (a white dot) walks the line,
    the line grows behind it, and the points appear when it scanned them. The slider reads the
    time into the recording. A merge plays its sessions one after another, in the list's order.
  - Without one, it goes by the order of the points, which is the order they were recorded:
    FAST-LIO saves the map scan after scan, a merge puts its sessions one after another, and
    every step since (thinning, trimming, saving, the viewer's and the website's copies) keeps
    that order. The slider reads the share of the points. Points from other software may be in
    any order.
  - Either way, a walk along a passage fills in along it, while a room appears almost at once
    (the lidar sees all of it from the doorway) and then fills in.

  On the website too.
- **3D, Plan (P) and Elevation (E):** plan looks straight down and elevation from the side, both
  without perspective and with a scale bar. The axes in the corner turn the view to look along
  an axis when clicked.
- **Colour by:** height, scan (which file each point came from, to see where they join),
  intensity, or **Fit**: where the merged scans disagree (below). The website offers height and
  intensity only: scan and fit are about how a merge went, so they're the editor's.
- **Measure** (M): click points along a line; Enter finishes, Backspace takes back a point. Each
  measurement shows its length, and once the map is levelled its level and vertical parts.
- **Point info** (I): the coordinates, height, scan, intensity and fit of the point under the
  cursor (the website leaves out scan and fit). Click the coordinates to copy them.
- **The height bar**, down the right of the view like a 3D-printing slicer's layer slider: the
  map from its lowest point to its highest, in the height colours. Hovering shows the height
  there. Drag the top handle down to hide what's above it (the ceiling, for a plan) and the bottom
  one up to hide what's below; drag between them to slide the slice that's left, or use `[` and
  `]`. Right-click it for *Cut above*, *Cut below*, *Slice here* (50 cm) and *Show all*. The
  handles also take the arrow keys (Home clears). It changes only what's drawn, never the file.
- **Cross-section** (X): a vertical slice across the passage where you click, which `[` and `]`
  slide along, that can be turned and thickened, and *Face on* looks at it as an elevation.
- **Markers** (K): named spots (a squeeze, a sump, a survey station). Click one in the list to go
  there. They're saved with the final scan.
- **Level** (L, or *Level the map* under Edit): click three points on floor you know is level.
  Heights, cuts, plans and elevations then use real up, and the final scan is saved level. A
  scan's own z is the lidar's up when its session started, so it's only roughly vertical.
- The camera, view and colours are kept in the page's address, so a reload comes back to the same
  view. Measurements, markers and the levelling are kept for the browser tab.
- Depth shading (outlines that show the shape), R to reset the view, H to hide the panel, and ?
  for the list of keys. Points are drawn at a size set from the scan's point spacing.

The explorer shows up to 4 million points; bigger maps are thinned for display only. The
explorer's files are part of the tool, so it works without internet.

**Fit** colours each point by how far it lies from the *other* scans' surfaces, in centimetres
on a colour-blind-safe scale (the slider sets the top, 1-10 cm). It's measured along the other
surface's normal, so the 2 cm point spacing doesn't add its own centimetre, and only where another
scan has a point within 25 cm facing the same way. **Grey means not checked** (only one scan saw
it), not fine. Under about 2 cm is lidar noise (the bench maps fit at 1.0-1.7 cm RMS). The table
gives each scan's median and 95th percentile, and *Show the worst spot* goes to the 1 m spot that
disagrees most. Drift inside one session isn't measured: only scans against each other. It takes
about 5 s per million points, as part of the merge and after each trim.

## Finishing: trim, walls, save

After a merge, or after viewing a single file, the **Edit** tab's *Finish the map* works on the
map in steps. So does a scan's Edit tab on the Scans page while signed in (below). **Undo**,
beside the heading, takes back the latest step, and nothing is written until you save.

**The tabs:** signed in, the panel of a map page has four tabs. **View** has every way of
looking at the map (colours, tools, the read-only markers, what's known about the scan and its
files); **Info** its name, cave and notes, and the cave's entrance, photo, description, tags and
files ([below](#the-info-tab));
**Edit** the steps here and the markers to add, rename and delete; **Publish** opens the Publish
page (below). On the New scan page Edit comes first, View opens once there's a map, and Info and
Publish once it's saved. The tab open is kept in the address (`#tab=edit`). Outside Edit,
markers and levelling can't be changed, and a tool taking clicks stops when another tab opens.
Signed out, and on the website for visitors, there are only View and Info (read-only), and Info
only when the cave has some.

**Trim outliers** removes stray points. The removed points stay in view in red until you save,
so you can check them. A tick box hides them. There are three strengths:

| Strength | Removes | Bench maps (2026-12-05) |
|---|---|---|
| Light | Only points with nobody near (no other point within 50 cm), and tiny clumps far from everything | 0–0.03% |
| Normal | Also points sitting just off a surface (dust, mist, ghost points off edges), and floating clumps | 0.15–0.55% |
| Strong | Closer and more of both | 0.6–2% |

The tests are relative to how dense the map is around each point. So a sparse but real surface,
such as a floor far from the lidar, stays. A clump only counts as floating if dense points can't
reach the rest of the map. A thin trail of ghost points doesn't tie it to a wall. Clumps touching
a wall are kept, because they could be rock. On synthetic caves, *Normal* removes 75–85% of dust
in the air, about 60% of edge streaks, and every clump more than 0.75 m clear of the walls. It
loses no wall points. *Strong* removes 90%+, 85%+, and every clump more than 0.3 m clear. Trimming
again trims the trimmed map.

**Make walls** builds solid surfaces over the points: a triangle mesh by screened Poisson
reconstruction. The detail can be coarse (10 cm), normal (5 cm) or fine (3 cm), or the map's own
spacing where that is coarser. Poisson needs to know which side of each surface is open space.
Each point is tested by looking along 24 directions from just in front of it and just behind it:
the open side has walls all round, while out in the rock most directions find nothing. Points
the test can't decide follow their neighbours. The mesh is then cut back to within two spacings
of the points, so gaps the lidar never saw stay open rather than being guessed. The view switches
between **Points**, **Walls** and **Both**, and the colour modes apply to the walls too. Trimming
after making walls clears them, because they no longer match; make them again.

On a synthetic cave the walls faced into the passage 99.9% of the time and sat a median 0.8 cm
from the true wall. A 100 m passage of 2.8 million points takes 8 s to trim (1 GB of memory)
and 46 s to make walls at normal detail (2 GB, 1.1 million triangles). Very large maps are made
coarser, up to 800k points, rather than slower.

**Save final scan** writes the map as it is now into `~/cave_maps/<name>/`. The name defaults to
`final_<date>_<time>`, and an existing folder is never overwritten:

| File | What |
|---|---|
| `<name>.pcd` | The points, as `merged.pcd`: x y z, intensity, source (and time, with a path) |
| `<name>.ply` | The same, coloured by height |
| `<name>.path.csv` | Where the scanner went, if the scans' paths were saved |
| `<name>_walls.ply` | The walls, if made: binary PLY with normals and height colours |
| `<name>_walls.obj` | The same walls as OBJ, which most 3D programs open (Blender, MeshLab, CloudCompare) |
| `markers.json`, `markers.csv` | The markers, if any: name, x y z (in the saved scan's frame), note |
| `report.json` | The scans it came from, the merge report, each trim's counts, the walls' settings, the levelling, the markers, and the cave and notes if given |

When the map was levelled, the saved files are turned (about the map's origin, the first file's
start) so that up is +z; `report.json` keeps the rotation. The cave and notes are set in the
saved scan's Info tab (a scan saved from an edit keeps its own); the Scans page groups scans by
cave. *See it on the Scans page* opens the saved scan there.

The steps also run from a terminal: `visualiser/finish.py trim|walls|save --help`, using
`~/livox/venv/bin/python`.

### The scanner's path

`slam.sh` sessions recorded after `scripts/livox/setup.sh` has applied
`scripts/livox/fast_lio_path.patch` to FAST-LIO save, beside `map.pcd`, a `map.path.csv` file of
where the lidar was at each scan (ten times a second), and keep in `map.pcd` the time each point
was scanned. Earlier sessions, and clouds from other software, have neither, so they show no line
and play in point order. The path, and the points' times, go with the map through each step:

| Step | What happens to the path |
|---|---|
| Merge | Each session's path is moved with its map into the merged frame, and the sessions' times are laid end to end in the list's order (a merge with sessions without a path leaves their points without times). The line isn't drawn between one session's end and the next one's start |
| Trim | The path stays as it is, and the kept points keep their times |
| Save | The path is levelled with the map, into `<name>.path.csv` |
| View, Publish | The view (here and on the website) gets the path thinned to a row per 10 cm walked or 2 s, and for each row how many of the shown points had been scanned by then |

A path file has a header line and a row per scan: `time,x,y,z` (seconds since the session's first
scan, and metres in the cloud's frame), then FAST-LIO's `qx,qy,qz,qw` (its orientation) or the
editor's `segment` (rows of one segment are joined by the line). It goes with the cloud of the same
name: `map.pcd` with `map.path.csv`, `cave.pcd` and `cave.ply` with `cave.path.csv`. The times are
only read from a cloud with a path file: FAST-LIO's map keeps them in its `curvature` field (which
it doesn't use there), and the editor's files in a field named `time`.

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
`visualiser/merge.py`. *Minimum overlap* and the voxel can be changed in *Settings* or on the
command line; the rest are fixed.

## Results so far

All tested on 2026-12-05:
- **Synthetic caves** (`visualiser/tests`): pieces of a 70 m passage, each moved by a random
  rotation and up to 30 m. Positions were recovered to 0.05° and 1 cm. An overlap of 3 m (10%)
  was found; 1.5 m was not.
- **Refused, as they should be:** a different cave, a piece of the same cave with 6 m missing
  between, two different furnished rooms, and a desk scan against a cave.
- **Real data:** four separate FAST-LIO maps of the bench-test desk merged in 4 s. Agreement was
  91–99% and RMS 1.0–1.7 cm, with the lidar moved about 0.6 m and 12° between sessions.

## The Scans page

**Scans**, the page the interface opens on, shows the [online library](#publishing-and-managing-the-online-library) first,
then **On this computer**: everything in `~/cave_maps` (the `-o` folder, if given), grouped by cave, with a picture from above, the date, points, size and extent. It tells the
kinds apart by what's in each folder, not by name: final scans (from Save), merges
(`merged.pcd`), sessions (`map.pcd`, from `slam.sh`), and loose cloud files in other folders.
Final scans show by default when there are any; the buttons show the others. Search looks at
names, caves, notes, folders and Info tags. A folder of folders (one per cave, say) is looked into one level
down.

Opening a scan shows it in the same 3D viewer with every way of looking at it: colours, cuts and
sections, measuring, plan and elevation, and its saved markers. The panel lists its merge's fit
table, trims and walls, and its files to download. Links to a scan keep working across restarts.

**Editing:** signed in as the owner (the avatar, top right), a scan has the tabs above; its
**Edit** tab has the same steps as after a merge (trim, walls, level, undo) and markers to add,
rename and delete. The edit starts the first time Edit is opened and carries on while you look
in View, go to the Publish page, or back to the list (View then says the view shows unsaved
edits). **Save as a new scan** writes the result into the library folder under a new name (the
scan's own, with `_2`, `_3`…, suggested), with the earlier trims carried into its report, and
its Info. **The scan itself is never changed.** Signed out, scans are view-only, and the server
never writes in a scan's folder (so a read-only folder or USB drive works). The one exception is
the Info tab's files, written only when you save info while signed in. Without an online library
(`web/.env` not set up) there is nothing to sign in to, so scans open for editing anyway.

**New scan:** the card with a plus, first under *On this computer* when signed in, opens the
page for dropping files and merging them (above).

The cards show a scan's [Info](#the-info-tab) tags as small icons (their names on hover).

The viewer's files for a scan (the points as the browser loads them, its walls, and the picture)
are made once, the first time it's opened or in the background while the list is shown, and kept
in `~/.cache/cave-mapping/views` (5 GB at most, least recently opened go first). That takes a few
seconds for a typical scan, at low priority and one at a time, waiting while a merge runs.
Changing a scan's files makes them again.

## The Info tab

A scan's **Info** tab says what the scan is and what's known about the cave: its name, cave and
notes, where the entrance is, a photo of it, a description, tags, and files to download. Signed in
it's a form; signed out (and on the website) it shows the same, read-only, and visitors only get
the tab when there's something in it.

- **Details:** the **Name** (left empty, the name it was saved as), the **Cave** (the Scans page
  groups scans by it) and **Notes** about this scan (the trip, who, the kit). They start as the
  scan was saved, and once changed here, this is where they come from.
- **Photo of the entrance:** drop an image on the box or **Choose a photo…**. The browser makes a
  copy at most 1600 px across, as WebP (JPEG where the browser can't write WebP), which also
  leaves out the camera's details, its GPS position included.
- **Tags:** twenty-two, in four groups: *The cave* (through trip, big chambers, crawls, sea cave,
  ice, mine, show cave, archaeology, active dig), *Hazards* (wet, sumps or swims, flood risk,
  vertical, tight squeezes, loose rock, bad air), *Access* (private land, gated, bats, long or
  remote) and *Good to know* (good starter cave, fragile formations). Each has an icon, and says
  more on hover. The Scans page shows them on the cards, and its search finds them.
- **Description:** how to find the entrance, what's inside, who to ask. The notes stay about this
  scan (when, who, how it went); the description is about the cave.
- **Entrance:** click the map to put the entrance there, or drag the pin, or type or paste a
  position into *Latitude, longitude*: decimal degrees (`51.23456, -2.34567`), with N/S/E/W, in
  degrees, minutes and seconds (`51°14'26"N 2°37'43"W`), or a link from OpenStreetMap, Google Maps
  or a `geo:` link. Altitude (m) is optional. **Online** says how much of it the website shows:
  **Exact**, **About 1 km** (the default: rounded to 0.01°, shown as a circle) or **Not online**.
  The map is OpenStreetMap, or OpenTopoMap for contours (top right), credited in its corner. Its
  tiles come from the internet: offline the map says so, and the rest of the tab works.
- **Files:** **Add files…** (or drop them on the section) keeps any files with the scan, as they
  are: a survey, a PDF, a trip report. Each is listed with its size and a link to download it,
  and × removes it. Up to 100, of at most 500 MB each; a name that some system couldn't save is
  made safe (`trip:1.txt` becomes `trip_1.txt`), and one taken already gets a number. Nothing is
  done with them but keeping them and letting people download them.

**Save info** writes it; **Undo changes** goes back to what was saved. What's typed stays while you
look at another tab or page, and closing or reloading the window asks first. A scan saved with **Save as a new scan**
takes its Info with it.

**Where it's kept:** `info.json`, `entrance.webp` (or `.jpg`) and an `attachments` folder for the
files, in the scan's folder:

```json
{ "name": "Big Room", "cave": "Migovec", "notes": "…", "description": "…", "tags": ["wet", "starter"],
  "entrance": { "lat": 51.23456, "lon": -2.34567, "alt": 190 },
  "photo": "entrance.webp", "entrance_online": "approximate" }
```

`name`, `cave` and `notes` are there once changed in the tab; until then they come from
`report.json` (an empty cave or notes means none; an empty name, the name it was saved as). This
is the only time the server writes in a scan's folder, and only these files, when you save info
signed in. They're written whole (to a temporary file, then renamed), and the folder's
modified time is kept, so the list's order doesn't change. A read-only folder says so and nothing
is written. A loose cloud file, which shares its folder with others, keeps its Info beside it
under its own file name instead (`cave.pcd.info.json`, `cave.pcd.entrance.webp`,
`cave.pcd.attachments/`), so each cloud there has its own; a new scan saved from it takes it into
its folder as `info.json` and the rest.

**Online:** publishing takes the Info with it (the Publish page says what goes: the name, cave,
notes, photo, tags, description, files, the entrance and how exactly). For a scan that's already
published, the Info tab says whether the online copy shows the info as saved here, and **Update
online info** sends just that (uploading only the files that changed), without publishing the
scan again. On the website, and on a published scan's page in the editor, Info is read-only, even
for the owner: it's changed on the scan it was published from.

## Publishing and managing the online library

Published scans go to the online library: their details in Firestore and their files in Cloud
Storage (Firebase project `cave-mapping`). The public ones are on the website, which anyone can
browse (see [WEBSITE.md](WEBSITE.md): how it's hosted, set up and kept safe). Changing the
library needs the owner signed in with Google: the avatar in the top right corner, which then
shows the owner's picture, ringed, with *Editing* beside it. Publishing happens here in the
editor; a published scan can be changed here or on the website. The Scans page then also lists
the hidden scans, flagged, with a Public tick on each.

**Publishing:** **Publish…** on a scan under *On this computer*, or its page's **Publish** tab,
opens the Publish page (after saving a new scan, its Publish tab). The page keeps the tabs:
View and Edit go back to the scan. With an edit of the scan in hand, it says whether that edit
is saved (as a new scan, which is the one to publish) or not. It makes two copies of the scan, in
`~/.cache/cave-mapping/publish` (the scan folder isn't touched):

| Copy | What | Format |
|---|---|---|
| Every point | All of the scan's points, for downloading (rarely) | LAZ (compressed LAS: a quarter of the size of `slam.sh`'s `map.pcd`; positions to 0.1 mm; exact intensity as an extra field; which source scan each point came from as `point_source_id`) |
| Small copy | Thinned as the merge thins its output: one real point per cube of the point spacing chosen (any from 0.5 to 100 cm, to the millimetre; 5 cm by default), so every scan shows the same detail whatever its size. At most 2 million points | What the viewer loads (`view.bin.gz`), and a LAZ to download (1 mm steps) |

Why these formats and spacings: [WEBSITE.md, *The data*](WEBSITE.md#the-data).

The page shows the small copy in 3D, so the spacing can be chosen by eye, with how many points
it keeps and the size of everything to upload. **Points shown online** is a slider (0.5 to 20 cm)
and a box to type any spacing to the millimetre (up to 100 cm). As it's slid or typed, the page
says about how many points it would keep (from the counts at 2, 3, 5, 8 and 10 cm and the last
one made); the copies are made when the slider is let go, or on Enter or leaving the box. Every
point's copy doesn't depend on the spacing, so it's made once and shared between them. A scan
published before starts at the spacing it was published at. If the spacing would keep more than
2 million points (what the viewer handles well; about 270 m of passage at 5 cm), the next of
those five that fits is used and the page says so; past 10 cm, the whole centimetre that fits.
Under 10,000 points, it says the scan may look coarse online. Choosing a spacing switches the
view from the walls to the points, which are what it changes.

The page shows the name, cave and what else goes from its Info, with a link to change them
there. Then set the names of the scans it was merged from, choose **Public** or **Hidden**
(public by default), and **Publish**. The files go up first and the scan
is listed only once they are all there; a failed or cancelled upload carries on where it stopped.
Publishing a scan again replaces its online files (or, ticked, publishes a separate copy).

**Managing a published scan:** signed in, its page (here or on the website) has the tabs. View
is what visitors see. On every tab, **Download scan** at the bottom of the panel saves a zip of
everything about the scan: every point and the small copy (LAZ), the walls (PLY), the markers,
its details (JSON), its Info, the files added to it, and a README ([WEBSITE.md, *The download*](WEBSITE.md#the-download)). **Edit** has:

- The names of the scans it was merged from: **Save changes** (what's typed stays while you
  look at another tab). The name, cave and notes are its Info's: changed on the scan it was
  published from, then sent with **Update online info**.
- **Files**, each with its size and a link. *Every point*, *Walls* and the *Picture* can be
  deleted (to save space, or to drop walls that came out badly); the small copy and the viewer's
  points always stay. **Replace the full copy…** (or **Add the full copy…**) uploads another LAZ,
  LAS, PCD or PLY in its place.
- **Picture:** **Use this view** takes the 3D view as it is now (cropped to the list's 16:10
  cards), and **Upload a picture…** takes any image file. Pictures are stored as WebP, at most
  640 × 400, so a long list loads quickly (publishing turns the picture from above into WebP too).

**Publish** has:

- **Who sees it**: **Public** or **Hidden**, and a link to its page on the website (when
  `VITE_SITE_URL` is set in `web/.env`).
- In the editor, the local scan it came from, when it's on this computer: *Open it*, *Publish
  again…*.
- **Delete from the online library**: the scan and all its files (copies on computers stay).

Every change goes online at once. A new file goes to a folder of its own and the old one is then
deleted, so a link never gives a different file. Hidden scans aren't listed or opened on the
website, but a download link someone already has keeps working until that file is deleted.

Google sign-in needs the editor opened at `http://localhost:…`, as `map_merge.sh` does: Firebase
doesn't allow `127.0.0.1`. Anyone but the owner who signs in is signed straight out and shown how
to ask for access. Without `web/.env` everything else works, and the online library is just off.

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
- **Only this computer** can open the interface: it listens on 127.0.0.1 (opened as
  `localhost`), and the page carries a per-run token.

## The interface

The page is a Svelte app in `visualiser/web` (SvelteKit, TypeScript, three.js), built as two apps
from the same pages (`src/lib/mode.ts`):

| Build | Command | Into | What |
|---|---|---|---|
| The editor | `bun run build:editor` | `web/build-editor` | Everything on this page. `server.py` serves it with this run's token in the page |
| The website | `bun run build` | `web/build` | The public library only, on Cloudflare Pages ([WEBSITE.md](WEBSITE.md)) |

The merging and finishing stay in Python; the browser only uploads files, follows the jobs and
draws the map. `map_merge.sh` builds the editor whenever `web/build-editor` is missing or its
sources have changed, so nothing needs doing by hand. That needs Bun
(`curl -fsSL https://bun.sh/install | bash`, no root). The first build downloads the packages once
(about 200 MB in `web/node_modules`); after that it all works offline. Bun 1.4 or newer builds it
on its own; with an older Bun, Node runs the build instead (`bun upgrade` fixes that).

To work on the editor, keep a build running and reload the page after each change; to work on the
website, its dev server reloads by itself:

```bash
cd visualiser/web
bun install
bun run watch        # rebuilds the editor on every change; run map_merge.sh in another terminal
bun run dev          # the website at http://localhost:5173, live (needs web/.env)
bun run check        # type-check the Svelte and TypeScript
bun run test         # unit tests (the viewer's geometry, the download's zip)
bun run format       # Prettier
```

| Where | What |
|---|---|
| `src/routes/+page.svelte` | The Scans page: the online library, and in the editor the scans on this computer |
| `src/routes/scans/[id]/` | A published scan: viewer, the zip download, and in the editor the owner's changes |
| `src/routes/(editor)/` | The editor's own pages (the website answers *No such page* there): `merge/` (New scan), `local/[id]/` (a scan on this computer; editable signed in), `publish/[id]/` (its Publish tab) |
| `src/routes/access/` | Where someone who signed in but can't edit is sent: how to ask for access |
| `src/lib/components/` | Their parts: `Panel` (with the View / Info / Edit / Publish tabs, `lib/tabs.ts`) and `Viewport` (the map pages), `HeightBar`, view controls, `Tools` (measure, cross-section), markers, file list, `Finish` (the Edit tab's steps), `ScanCard`, `ScanAbout`, `ScanEdit` (a published scan's Edit and Publish tabs), `DownloadButton` (a published scan's zip), `Account` (the avatar); for Info, `LocalInfo` (the form), `InfoView` (read-only), `CloudInfo` (a published scan's), `InfoSummary` (on the Publish page), `EntranceMap` (Leaflet) and `Tag` |
| `src/lib/mode.ts` | Which app this build is (editor or website), and whether it uses the emulators |
| `src/lib/session.svelte.ts` | The New scan page's files, its jobs on the server (or a library scan's, when editing one), and their state |
| `src/lib/view.svelte.ts` | How the map is shown: colours, projection, levelling, cuts, the camera in the URL |
| `src/lib/tools.svelte.ts` | The tools that take clicks: measure, markers, level, cross-section |
| `src/lib/library.svelte.ts` | The scans on this computer: search, filters, sort |
| `src/lib/cloud.svelte.ts` | The online library: listing, changing and deleting published scans |
| `src/lib/publish.svelte.ts`, `spacing.ts` | Publishing: making the copies, uploading them, writing the scan's details; the spacing's range and the estimate of the points it keeps |
| `src/lib/info.ts`, `info.svelte.ts` | The Info tab: the tags and their icons, reading positions, the files' names, what goes online (shared with the website); the editor's unsaved info, the photo's copy, the files added, and updating it online |
| `src/lib/download.ts` | A published scan's download: the zip, its README and JSON, made in the browser |
| `src/lib/account.svelte.ts`, `firebase.ts` | Google sign-in and whether it's the owner (remembered for offline use); Firebase, loaded when first needed |
| `src/lib/keys.ts` | The keyboard shortcuts (one table for the keys, the ? list and the tooltips) |
| `src/lib/viewer/` | The three.js viewer: shaders, picking, plan/elevation, eye-dome lighting, axes, images |
| `src/lib/api.ts` | The editor's calls to `server.py` |

On the server, `library.py` lists the scans, `viewdata.py build` makes their view files,
`publish.py prepare` makes the copies to publish, and `info.py` reads and writes the Info tab's
files. The Firebase setup (rules, emulators) is
`visualiser/firebase.json` and `visualiser/firebase/`.

## Tests

```bash
scripts/test_map_merge.sh    # ~7 minutes
```

`test_merge.py` covers merging; `test_finish.py` covers trimming, walls, saving (levelled, with
markers), and the interface's finishing steps through its HTTP API; `test_web.py` covers how the
built interface is served; `test_library.py` covers the Scans page's listing, its view files and
thumbnails, the fit colouring, and that nothing writes in a read-only library folder;
`test_publish.py` covers the copies made to publish (LAZ round trip, the small copy's thinning
by spacing, to the millimetre, and its 2 million cap, every point's copy shared between spacings)
and their HTTP API; `test_info.py` covers the Info tab's files (saving, the name, cave and notes,
the photo, the files added, a read-only folder, loose clouds, and that the folder's time and a
new scan's copy are right). `bun run test` in `web/` runs the viewer's unit tests and the Info
tab's (reading positions, the files' names, what goes online), the spacing's estimate and the
download's, and
`scripts/map_merge_firebase.sh test` the security rules (on the emulators).
