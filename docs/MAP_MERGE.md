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
- **3D, Plan (P) and Elevation (E):** plan looks straight down and elevation from the side, both
  without perspective and with a scale bar. The axes in the corner turn the view to look along
  an axis when clicked.
- **Colour by:** height, scan (which file each point came from, to see where they join),
  intensity, or **Fit**: where the merged scans disagree (below).
- **Measure** (M): click points along a line; Enter finishes, Backspace takes back a point. Each
  measurement shows its length, and once the map is levelled its level and vertical parts.
- **Point info** (I): the coordinates, height, scan, intensity and fit of the point under the
  cursor. Click the coordinates to copy them.
- **Cut away:** hide everything above or below a height, *Remove the ceiling* (everything more
  than a metre above the middle of the view), or a **cross-section** (X): a slice across the
  passage where you click, which `[` and `]` slide along, that can be turned and thickened, and
  *Face on* looks at it as an elevation. Chips over the view say what's hidden, and × brings it
  back.
- **Markers** (K): named spots (a squeeze, a sump, a survey station). Click one in the list to go
  there. They're saved with the final scan.
- **Level** (L, or *Level the map* in Finish): click three points on floor you know is level.
  Heights, cuts, plans and elevations then use real up, and the final scan is saved level. A
  scan's own z is the lidar's up when its session started, so it's only roughly vertical.
- **Save image** (S): a PNG of the view, with the measurements, markers and (in plan and
  elevation) a scale bar; *Image ×2* at twice the screen's resolution.
- **Copy link:** the camera, view and colours are kept in the page's address, so a reload or the
  link comes back to the same view (while `map_merge.sh` runs). Measurements, markers and the
  levelling are kept for the browser tab.
- Point size, depth shading (outlines that show the shape), R to reset the view, H to hide the
  panel, and ? for the list of keys.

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

After a merge, or after viewing a single file, the **Finish** section works on the map in steps.
**Undo** takes back the latest step, and nothing is written until you save.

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
| `<name>.pcd` | The points, as `merged.pcd`: x y z, intensity, source |
| `<name>.ply` | The same, coloured by height |
| `<name>_walls.ply` | The walls, if made: binary PLY with normals and height colours |
| `<name>_walls.obj` | The same walls as OBJ, which most 3D programs open (Blender, MeshLab, CloudCompare) |
| `markers.json`, `markers.csv` | The markers, if any: name, x y z (in the saved scan's frame), note |
| `report.json` | The scans it came from, the merge report, each trim's counts, the walls' settings, the levelling, the markers, and the cave and notes if given |

When the map was levelled, the saved files are turned (about the map's origin, the first file's
start) so that up is +z; `report.json` keeps the rotation. **Cave** and **Notes** are optional;
the Scans page groups scans by cave. *See it on the Scans page* opens the saved scan there.

The steps also run from a terminal: `tools/map_merge/finish.py trim|walls|save --help`, using
`~/livox/venv/bin/python`.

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

## The Scans page

**Scans**, the page the interface opens on, shows the [online library](#the-online-library) first,
then **On this computer**: everything in `~/cave_maps` (the `-o` folder, if given), grouped by cave, with a picture from above, the date, points, size and extent. It tells the
kinds apart by what's in each folder, not by name: final scans (from Save), merges
(`merged.pcd`), sessions (`map.pcd`, from `slam.sh`), and loose cloud files in other folders.
Final scans show by default when there are any; the buttons show the others. Search looks at
names, caves, notes and folders. A folder of folders (one per cave, say) is looked into one level
down.

Opening a scan shows it in the same 3D viewer with every way of looking at it: colours, cuts and
sections, measuring, plan and elevation, images, and its saved markers (read-only). The panel
lists its merge's fit table, trims and walls, and its files to download. **It is view-only:**
there is no merging, trimming, saving, levelling or marker editing, and the server refuses to
write in the scan folders anyway (it works on a read-only folder or USB drive). Links to a scan
keep working across restarts.

The viewer's files for a scan (the points as the browser loads them, its walls, and the picture)
are made once, the first time it's opened or in the background while the list is shown, and kept
in `~/.cache/cave-mapping/views` (5 GB at most, least recently opened go first). That takes a few
seconds for a typical scan, at low priority and one at a time, waiting while a merge runs.
Changing a scan's files makes them again.

## The online library

The published scans are online at https://cave-mapping.web.app, on Firebase: the same Svelte
app, with the scans' files in Cloud Storage and their details in Firestore. Anyone can browse and
view the public ones there; merging, trimming, saving and publishing still happen on the computer
with the scans, through `map_merge.sh`.

**Publishing** (the owner only, signed in with Google): **Publish…** on a scan under *On this
computer* (or on its page, or after *Save final scan*) opens the Publish page. It makes two copies
of the scan, in `~/.cache/cave-mapping/publish` (the scan folder isn't touched):

| Copy | What | Format |
|---|---|---|
| Every point | All of the scan's points, for downloading (rarely) | LAZ (compressed LAS, about a third of the PCD's size; positions to 0.1 mm; exact intensity as an extra field; which source scan each point came from as `point_source_id`) |
| Small copy | 1–10% of the points (3% by default, at least 150,000 and at most 2 million), evenly spread: one real point per few centimetres | What the viewer loads (`view.bin.gz`), and a PLY to download |

The page shows the small copy in 3D, so the percentage can be chosen by eye, with the size of
everything to upload. Then name it, set the cave, notes and the names of the scans it was merged
from, choose **Public** or **Hidden** (public by default), and **Publish**. The files go up
first and the scan is listed only once they are all there; a failed or cancelled upload carries
on where it stopped. Publishing a scan again replaces its online files (or, ticked, publishes a
separate copy).

**On a published scan's page** everyone gets the 3D view with all its tools, the scan's notes,
markers and fit table, and two downloads, each with its size: the **small copy** (PLY) and
**every point** (LAZ, which CloudCompare, PDAL and QGIS open). The owner also gets an **Owner**
section: Public/Hidden, the name, cave, notes and source-scan names, the files (and **Replace
the full copy…** with another LAZ, LAS, PCD or PLY), the local scan it came from (*Publish
again…*), and **Delete**. In the list the owner sees the hidden scans too, flagged, with a
Public tick on each.

Hidden scans aren't listed or opened for anyone else, but a download link someone already has
keeps working until the scan is deleted.

**Setting it up** (once):

1. In the [Firebase console](https://console.firebase.google.com/project/cave-mapping): Storage
   (it needs the Blaze plan; set a budget alert), Firestore (production mode, in the same
   location as Storage) and Authentication with the Google provider.
2. `tools/map_merge/web/.env`: the web app's config (Project settings → Your apps), as in
   `web/.env.example`. `tools/map_merge/.env`: `OWNER_EMAIL=` the owner's Google address. Both
   are kept out of git.
3. `scripts/map_merge_firebase.sh deploy`: the security rules and the website.
4. `scripts/map_merge_firebase.sh cors` (needs `gcloud` signed in as the owner): lets the
   website fetch the scans' files. Without it a published scan won't open ("Can't download the
   scan's files"): Storage serves the files without the header browsers need.
5. Restrict the API key to the site (Google Cloud console → APIs & Services → Credentials →
   *Browser key*: websites `cave-mapping.web.app/*`, `cave-mapping.firebaseapp.com/*`,
   `localhost/*`).

`deploy` stops if Firestore has no database yet (deploying the rules would otherwise create one in
the US, and its location can't be changed).

**Deploying from GitHub.** `.github/workflows/website.yml` checks and builds the website on every
push that changes it. A push to `main` deploys it live; a push to any other branch deploys a
preview of that branch, at its own `cave-mapping--<branch>-….web.app` address (linked in the run's
summary), which lasts 7 days from the branch's last push. Previews use the real library, and
signing in works there: Firebase adds each preview's address to Auth's allowed domains. If the API
key is restricted to websites (step 5), previews work only once their addresses are allowed too.
The rules never deploy from GitHub: they carry the owner's address, which stays off it. Deploy
them from here with `scripts/map_merge_firebase.sh deploy rules`. Setting it up (once):

1. Make the deploy key. Firebase's command for this also rewrites `firebase.json` and adds
   workflow files, so run it in an empty folder outside the repo:

   ```bash
   cd "$(mktemp -d)"
   echo '{"hosting":{"public":"public"}}' > firebase.json
   echo '{"projects":{"default":"cave-mapping"}}' > .firebaserc
   firebase init hosting:github
   ```

   It signs in to GitHub and asks for the repository (this one, as `owner/name`). Answer **No**
   to the build script and **No** to deploying on merge. It creates a service account that can
   deploy the website, and stores its key in the repository as the secret
   `FIREBASE_SERVICE_ACCOUNT_CAVE_MAPPING`. Then delete the folder.
2. Add six repository secrets (GitHub → the repository's Settings → Secrets and variables →
   Actions), one for each line of `tools/map_merge/web/.env`: `VITE_FIREBASE_API_KEY`,
   `…_AUTH_DOMAIN`, `…_PROJECT_ID`, `…_STORAGE_BUCKET`, `…_MESSAGING_SENDER_ID`, `…_APP_ID`. With
   the GitHub CLI: `gh secret set -f tools/map_merge/web/.env`.

Until the deploy key is there, the workflow only builds and checks. Once the key is there, a
missing config secret fails the run rather than deploying a site whose online library is off.
Firebase *App Hosting* isn't used: it serves Node apps, and this site is static files.

The interface must be opened at `http://localhost:…` (as `map_merge.sh` does) for Google sign-in:
Firebase doesn't allow `127.0.0.1`. Without `web/.env` everything else works; the online library
is just off.

**Security.** The rules (templates in `tools/map_merge/firebase/`, the owner's address filled in
when deploying) let anyone read public scans' details, and only the owner (by verified Google
address) write anything or read hidden ones. Files are read through the download links in the
details, so Storage itself is closed to everyone but the owner. The web config in the site's
JavaScript isn't a secret (every Firebase site has one); the rules are what protect the data.

**Trying it without the real project:** `scripts/map_merge_firebase.sh emulators` runs the
Firebase emulators (a demo project that can't touch the real one) with an emulator build of the
app, the website on http://localhost:5050; `map_merge.sh` serves the same build until it next
rebuilds. `scripts/map_merge_firebase.sh test` checks the security rules.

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

The page is a Svelte app in `tools/map_merge/web` (SvelteKit, TypeScript, three.js). It is built
into static files in `web/build`, which `server.py` serves with this run's token in the page. The
merging and finishing stay in Python; the browser only uploads files, follows the jobs and draws
the map.

`map_merge.sh` builds it whenever `web/build` is missing or its sources have changed, so nothing
needs doing by hand. That needs Bun (`curl -fsSL https://bun.sh/install | bash`, no root). The first
build downloads the packages once (about 200 MB in `web/node_modules`); after that it all works
offline. Bun 1.4 or newer builds it on its own; with an older Bun, Node runs the build instead
(`bun upgrade` fixes that).

To work on the interface, keep a build running and reload the page after each change:

```bash
cd tools/map_merge/web
bun install
bun run watch        # rebuilds web/build on every change; run map_merge.sh in another terminal
bun run check        # type-check the Svelte and TypeScript
bun run test         # unit tests (the viewer's geometry)
bun run format       # Prettier
```

| Where | What |
|---|---|
| `src/routes/+page.svelte` | The Scans page: the online library and the scans on this computer |
| `src/routes/scans/[id]/` | A published scan: viewer, downloads, the owner's changes |
| `src/routes/local/[id]/` | A scan on this computer, view-only |
| `src/routes/publish/[id]/` | Publishing a scan on this computer |
| `src/routes/merge/` | The Merge page: the side panel and the 3D view |
| `src/lib/components/` | Their parts: `Panel` and `Viewport` (the map pages), view controls, measure, cuts, markers, file list, Finish, `ScanCard`, `ScanAbout`, `ScanEdit`, `SignIn` |
| `src/lib/session.svelte.ts` | The Merge page's files, its jobs on the server, and their state |
| `src/lib/view.svelte.ts` | How the map is shown: colours, projection, levelling, cuts, the camera in the URL |
| `src/lib/tools.svelte.ts` | The tools that take clicks: measure, markers, level, cross-section |
| `src/lib/library.svelte.ts` | The scans on this computer: search, filters, sort |
| `src/lib/cloud.svelte.ts` | The online library: listing, changing and deleting published scans |
| `src/lib/publish.svelte.ts` | Publishing: making the copies, uploading them, writing the scan's details |
| `src/lib/account.svelte.ts`, `firebase.ts` | Google sign-in and whether it's the owner; Firebase, loaded when first needed |
| `src/lib/keys.ts` | The keyboard shortcuts (one table for the keys, the ? list and the tooltips) |
| `src/lib/viewer/` | The three.js viewer: shaders, picking, plan/elevation, eye-dome lighting, axes, images |
| `src/lib/api.ts` | Calls to `server.py` |

On the server, `library.py` lists the scans, `viewdata.py build` makes their view files, and
`publish.py prepare` makes the copies to publish. The Firebase setup (hosting, rules, emulators)
is `tools/map_merge/firebase.json` and `tools/map_merge/firebase/`.

## Tests

```bash
scripts/test_map_merge.sh    # ~7 minutes
```

`test_merge.py` covers merging; `test_finish.py` covers trimming, walls, saving (levelled, with
markers), and the interface's finishing steps through its HTTP API; `test_web.py` covers how the
built interface is served; `test_library.py` covers the Scans page's listing, its view files and
thumbnails, the fit colouring, and that nothing writes in a read-only library folder;
`test_publish.py` covers the copies made to publish (LAZ round trip, the small copy's size and
spread) and their HTTP API. `bun run test` in `web/` runs the viewer's unit tests, and
`scripts/map_merge_firebase.sh test` the security rules (on the emulators).
