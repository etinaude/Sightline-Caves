# The website: the public scan library

The website lists the published scans and opens each in the 3D viewer, with every way of looking
at it (colours by height or intensity, plan and elevation, the height bar's cuts and slices,
sections, measuring, markers), each cave's Info, and one download of everything about it: a zip
(see [The download](#the-download)). Visitors don't sign in. The owner can, with the avatar in the
top right corner, to see the hidden scans and change or delete published ones there (a scan's
page then has View, Info, Edit and Publish tabs); anyone else who signs in is signed straight out
and sent to `/access`, which says signing in is only for editing and whom to email for access. Scans are
published from the editor (`scripts/map_merge.sh`, see
[MAP_MERGE.md](MAP_MERGE.md#publishing-and-managing-the-online-library)).

```
  on the computer with the scans                        online
 ┌──────────────────────────────────┐        ┌───────────────────────────────────────┐
 │ scripts/livox/*.sh  record, SLAM │        │ Firebase (project cave-mapping)       │
 │ scripts/map_merge.sh  the editor │─owner─▶│   Firestore: each scan's details      │
 │   merge · trim · walls · save    │ signed │   Storage:   each scan's files        │
 │   publish · edit · hide · delete │   in   │   Auth:      the owner's Google login │
 └──────────────────────────────────┘        └──────────────────▲────────────────────┘
                                                                │ reads public scans
                                             ┌──────────────────┴────────────────────┐
                                             │ Cloudflare Pages: the website         │
                                             │ static files, no server of ours       │
                                             └───────────────────────────────────────┘
```

A scan with [Info](MAP_MERGE.md#the-info-tab) has a second tab for visitors, **Info**: the
scan's notes, the cave's entrance on a map, a photo of it, a description, tags (through trip, wet,
tight squeezes, private land, good starter cave…) and files to download (a survey, a trip
report…). It's read-only here, even for the owner: the name, cave, notes and the rest are changed
in the editor's Info tab and sent with *Update online info*. Its entrance is shown only as exactly as the owner chose when saving
it: within about 1 km (the default), exactly, or not at all. The map's tiles come from
OpenStreetMap (or OpenTopoMap, for contours), credited in its corner, and load only when the tab
is opened. They are free for light use under their tile policies; a busy site would need a tile
provider of its own. The Info is written in the editor and goes online with the scan (or on its
own with *Update online info*); online it's read-only, even for the owner.

It is the website build of the same Svelte app as the editor (`visualiser/web`, `bun run build`
into `web/build`): the Scans list and a scan's page, without the editor's pages or the local
server. Its JavaScript reads the public scans' details from Firestore and fetches their files
from Storage itself, so hosting it is just serving files. Sign-in (Firebase Auth) is loaded only
when the avatar is pressed, or at load when that browser was signed in as the owner last time.

## Putting it on Cloudflare Pages (once)

In the Cloudflare dashboard: **Workers & Pages → Create → Pages → Connect to Git**, pick this
repository, and set:

| Setting | Value |
|---|---|
| Production branch | `main` |
| Framework preset | None |
| Root directory (under *Advanced*) | `visualiser/web` |
| Build command | `bun install --frozen-lockfile && bun run check && bun run build` |
| Build output directory | `build` |
| Variables (for Production and Preview) | `SKIP_DEPENDENCY_INSTALL` = `1`, `BUN_VERSION` = `1.4.5`, the six `VITE_FIREBASE_*` from `visualiser/web/.env`, and `VITE_CONTACT_EMAIL`: the address `/access` tells people to email |

Then, under the project's **Settings**:

- **Build watch paths**, include `visualiser/web/*`, so pushes that change only the scanning
  scripts or the docs don't rebuild the site.
- **Custom domains**: add the site's address. With the domain's DNS on Cloudflare it makes the
  record itself; delete any older record for that name first (one left pointing at Firebase
  Hosting gives error 525).

From then on every push to `main` that touches the website rebuilds and publishes it, and a push
to any other branch gets its own preview at `<branch>.<project>.pages.dev`. Previews read the
real library; signing in works only on the addresses in Auth's authorized domains (step 5
below), so the owner edits from the real site. If the build fails (a type error, say), the site
stays as it was.

`SKIP_DEPENDENCY_INSTALL` stops Pages installing the packages its own way, so the build command's
`bun install` uses the lockfile. If a build says `vite: command not found`, the dev packages
weren't installed: check that `NODE_ENV` isn't set to `production` in the variables.

- **Caching.** `web/static/_headers` tells Pages to let browsers keep the hashed files under
  `/_app/immutable/` for good.
- **Page addresses.** There is no `404.html`, so Pages answers every address that isn't a file
  with `index.html`, and the app shows the right page (or its own *No such page*).

**From a terminal instead** (no Git connection; needs `bunx wrangler login` once):

```bash
cd visualiser/web && bun run build && bunx wrangler pages deploy build --project-name <project>
```

## The Firebase side (once)

The website and the editor share one Firebase project, `cave-mapping`.

1. In the [Firebase console](https://console.firebase.google.com/project/cave-mapping):
   - Storage. It needs the Blaze plan, so set a budget alert.
   - Firestore, in production mode, in the same location as Storage.
   - Authentication with the Google provider (only the owner gets anything by signing in).
2. `visualiser/web/.env`: the web app's config (Project settings → Your apps), as in
   `web/.env.example`. `visualiser/.env`: `OWNER_EMAIL=`, the owner's Google address. Both are
   kept out of git. The website gets the same six `VITE_FIREBASE_*` values from Cloudflare's
   variables instead.
3. `scripts/map_merge_firebase.sh deploy`: the security rules. It stops if Firestore has no
   database yet, because deploying the rules would otherwise create one in the US, and its
   location can't be changed.
4. `scripts/map_merge_firebase.sh cors` (needs `gcloud` signed in as the owner). This lets
   browsers on any site fetch the scans' files (GET, with their Content-Length, which the
   download's progress uses). Without it a published scan won't open ("Can't download the scan's
   files"), and can't be downloaded, because Storage serves the files without the header browsers
   need.
5. Restrict the API key (Google Cloud console → APIs & Services → Credentials → *Browser key* →
   Websites). Allow:
   - the site's address, e.g. `scans.example.org/*`;
   - `*.<project>.pages.dev/*` for the previews;
   - `localhost/*` for the editor.

   Auth's *Authorized domains* (Firebase console → Authentication → Settings) need `localhost`
   for the editor, and the site's address and `<project>.pages.dev` for signing in on the website.
   Without them, the website's avatar says sign-in isn't allowed from that address.

**Moving off Firebase Hosting:** the site used to be on Firebase Hosting, at
`cave-mapping.web.app`. Once the Cloudflare site works, take the old one down with
`firebase hosting:disable --project cave-mapping`. Then delete the App Hosting backend (Firebase
console → App Hosting) and the repository's `FIREBASE_SERVICE_ACCOUNT_CAVE_MAPPING` and
`VITE_FIREBASE_*` GitHub secrets: nothing uses them now.

## Security

The rules are templates in `visualiser/firebase/`. The owner's address is filled in when they
are deployed, so it never appears in the app.

- Anyone may read a public scan's details. Only the owner, by verified Google address, may write
  anything or read hidden scans.
- Files are read through the download links in a scan's details, so Storage itself is closed to
  everyone but the owner.
- The web config in the site's JavaScript isn't a secret: every Firebase site has one. The rules
  are what protect the data, and restricting the API key (step 5) stops other sites from using
  your quota.
- The editor and the website find out whether the signed-in user is the owner by trying to read
  `meta/owner`, which only the owner may read. Anyone else is signed out again at once: signing
  in gives them nothing the rules would allow anyway.
- Storage takes only the expected file names: `raw.*`, `small.*`, `view.bin.gz`, `mesh.bin.gz`,
  `thumb.png` or `thumb.webp`, and `entrance.webp` or `entrance.jpg`; and, in a `files/` folder,
  the files added to a scan's Info: any name without characters a system can't save, not hidden,
  under 500 MB. A rules change (as when WebP pictures, the Info tab, or its files and spacings to
  the millimetre came in) needs `scripts/map_merge_firebase.sh deploy`.
- A scan's `info` is checked too: only its known fields, a description of up to 5000 characters,
  up to 32 tags, and an entrance with a real latitude, longitude and altitude, or none; and its
  `attachments`, at most 100. Unless the
  owner chose *Exact*, the editor rounds the entrance to 0.01° (about 1 km) and drops the
  altitude before it goes online, so the exact position never leaves the computer; the photo is
  a fresh copy, without the camera's details (GPS included).

## Trying it on the emulators

```bash
scripts/map_merge_firebase.sh emulators                 # Firebase on this computer, and the website
                                                        # on it at http://localhost:5050 (Ctrl-C stops)
MAP_MERGE_EMULATORS=1 scripts/map_merge.sh              # the editor on them, in another terminal
scripts/map_merge_firebase.sh test                      # the security rules' tests
```

The emulators run a demo project, `demo-cave-mapping`, that can't reach the real one, and their
data is gone when they stop. To sign in as the owner there, run
`__testSignIn('owner@example.test')` in the browser's console (on the website, once sign-in has
loaded: press the avatar first); any other address tries the not-the-owner path. Only emulator
builds have it. The
next `map_merge.sh` without `MAP_MERGE_EMULATORS` builds the editor for the real library again.
The emulators need Java 21 and the Firebase CLI (`npm install -g firebase-tools`).

## The data

Each published scan is stored twice. The formats were chosen by measuring them on the real
Mid-360S map (`map.pcd`, 94,692 points) and on a realistic synthetic 5-million-point passage.
Sizes are in bytes per point.

**Every point** (the archive, downloaded rarely): **LAZ**, as `publish.py` writes it.

| Format | Real map | 5 M passage |
|---|---|---|
| The original file (the real map's PCD also holds normals) | 32.0 | 17.0 |
| PCD or PLY, binary, xyz + intensity + source | 16.0 | 17.0 |
| PCD, LZF-compressed | 15.3 | 14.8 |
| xz -9 of the PCD | 12.3 | 11.9 |
| LAS 1.4 (uncompressed) | 34.0 | 34.0 |
| **LAZ** (0.1 mm steps, exact float intensity) | **8.4** | **7.6** |

LAZ is the smallest of them. It is also effectively lossless: positions come back within
0.05 mm, against about 2 cm of lidar noise, and intensity and source exactly. It is the standard
for lidar, opened by CloudCompare, PDAL, QGIS and LAStools, and it carries the scan's name and
labels in its metadata. Dropping the exact float intensity, or using 1 mm steps, would save about
15%; that's not worth it for a file that's rarely fetched.

**The small copy** (what the viewer loads): the viewer's own format, `view.bin.gz`.

| Format | 150 k points |
|---|---|
| `view.bin.gz`: float32 xyz + 1-byte intensity, source and fit, gzipped | 12.0 |
| PLY, gzipped | 13.7 |
| LAZ, cut down to 1 mm and 8-bit intensity | 5.1 |
| `view.bin.gz` with xyz as 16-bit steps over the scan's box | 6.9 |

`view.bin` goes straight into the GPU's buffers, with no parsing and no decoder to download.
LAZ is smaller, but the browser would need a 250 kB WebAssembly decoder and several times longer
to unpack it. PLY and PCD are bigger and have to be parsed. The small copy is also offered as a
download, as LAZ cut down to 1 mm steps: a third of the size of PLY, and it opens in
CloudCompare, QGIS and PDAL (scans published before this are PLY, and still offered as that).

**How thin the small copy is**: it's thinned as the merge thins its output (*Output point
spacing*): one real point, with its intensity, scan and fit, per cube of the spacing chosen on
the Publish page. A spacing shows the same detail on every scan, small or large; a share of the
points, as before, showed a long scan coarser than a short one. Measured on a synthetic 100 m
passage merged at 2 cm (3.6 M points) and on the real map:

| Spacing | 100 m passage | Its `view.bin.gz` | Its small LAZ | Real map (94,692) |
|---|---|---|---|---|
| 2 cm | 3.6 M points | 47 MB | 23 MB | 33,967 points |
| 3 cm | 1.9 M | 25 MB | 12 MB | 22,756 |
| **5 cm** | **737 k** | **9.8 MB** | **4.8 MB** | **13,131** |
| 8 cm | 285 k | 3.8 MB | 1.8 MB | 7,144 |
| 10 cm | 179 k | 2.4 MB | 1.2 MB | 5,059 |

5 cm is the default. Looked at in the viewer, the passage's walls keep their texture (ridges a
few centimetres deep) at 5 cm and lose it by 8 cm; 3 cm is sharper, but two and a half times the
download. The viewer draws a copy's points 1.6 times its spacing across, so a coarser copy looks
blobbier, not emptier: the real map looks as solid at 5 cm as at 2 cm. Under 10,000 points the
Publish page says the scan may look coarse online.

The viewer handles about 2 million points well (about 30 MB in the browser), so the small copy
keeps at most that: at 5 cm that's about 270 m of passage, at 10 cm about 1.1 km. A spacing that
would keep more gives way to the next of 2, 3, 5, 8 and 10 cm that fits, and past 10 cm to the
whole centimetre that fits. Any spacing from 0.5 to 100 cm can be asked for, to the millimetre
(a slider and a box on the Publish page). The scan's document keeps the spacing used, `spacing`,
in centimetres (scans published before it have `percent`, the share of the points kept,
instead).

**The download.** *Download scan*, in the footer of a scan's panel (bottom left, on every tab, for
everyone), saves one zip named after the scan. It holds one folder, with only what the scan has:

| File | What |
|---|---|
| `README.txt` | What each file is, the coordinates (metres; the origin is where the lidar started the first scan; z up, truly so once levelled), the LAZ fields, and how to open them in CloudCompare, PDAL, laspy and LAStools |
| `<name>.laz` | Every point, as Storage has it |
| `<name> (small).laz` | The small copy, as Storage has it |
| `<name> walls.ply` | The walls as published (simplified), turned from the viewer's format into binary PLY, in the points' frame |
| `markers.json`, `markers.csv` | The markers, as a saved scan has them: name, x y z (the points' frame), note |
| `scan.json` | Its details: name, cave, notes, the page's link, labels (a point's `point_source_id` indexes them), point counts, how the small copy was thinned, levelled, the merge's fit table, trims, walls, the number of markers, its bounds and dates |
| `info.json`, `entrance.*` | Its Info (description, tags, the entrance in WGS84 degrees) and the entrance photo, when it has them |
| `files/` | The files added to its Info, as they were uploaded (the README lists them) |
| `picture.webp` | The picture from above |

The website has no server, so the zip is made in the browser from the files in Storage, with
[client-zip](https://github.com/Touffy/client-zip) (3.6 kB, no dependencies): each file is
fetched only when the zip gets to it, and stored as it is, since LAZ and the pictures are
compressed already. It writes Zip64 itself for files over 4 GB, and the size on the button is the
zip's exact size. Chrome and Edge ask where to save it and write it there as it comes, so any size
works; Firefox and Safari build it in memory first, which a very large scan may not fit (it then
says so). A progress bar and *Cancel* take the button's place while it downloads, and leaving the
page asks first. The code is `src/lib/download.ts` and `components/DownloadButton.svelte`.

**The pictures** in the list are WebP, at most 640 × 400: several times smaller than PNG, which
matters with a page of them.

**The Info** is a field of the scan's document, its photo one of its files, and the files
added to it a list beside them (the name, cave and notes are the document's own fields, set from
the Info):

| Where | What |
|---|---|
| `scans/{id}.info` | `description`, `tags` (ids such as `wet`, `squeeze`, `starter`), `entrance` (`lat`, `lon`, `alt`, or null) and `entranceApprox` (true when rounded to about 1 km). Missing on scans published before the Info tab, and when a scan has none |
| `scans/{id}.files.entrance` | The entrance photo, like the other files: `scans/{id}/{upload}/entrance.webp` (or `.jpg`), at most 1600 px across |
| `scans/{id}.attachments` | The files added, each like the other files (`name`, `size`, `contentType`, `path`, `url`), in `scans/{id}/{upload}/files/`: downloaded under their own names, never shown in the page. *Update online info* uploads only the ones that changed, into a new upload folder, so they may be in more than one |

**Next steps:**

- **16-bit positions in `view.bin`.** This would make the viewer's download about 40% smaller,
  still with no parsing. The steps are 0.1–3 mm for a few hundred metres of cave.
- **COPC, for very large systems.** For tens of kilometres and hundreds of millions of points, a
  single map can't load whole. COPC (Cloud Optimized Point Cloud) is still a LAZ file, but its
  points are stored in an octree of chunks, so a viewer fetches only the part and detail in view.
  One file would then be both the archive and what the website streams. It needs a COPC writer
  (PDAL or untwine) and level-of-detail loading in the viewer.
