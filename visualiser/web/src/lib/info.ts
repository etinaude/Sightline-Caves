// A scan's Info tab: about the cave rather than the scan (where the entrance is, a photo of it, a
// description and tags such as wet or tight). The editor keeps it in the scan's folder (info.json
// and the photo, written by server.py); publishing puts it in the scan's document (`info`, and the
// photo as files.entrance). This module is shared by the editor and the website.

export type TagGroupT = 'hazard' | 'access' | 'good';

export type TagT = {
	id: string; // stored in info.json and online: never change one
	label: string;
	tip: string;
	group: TagGroupT;
	icon: string; // SVG path data on a 24 × 24 grid, drawn as 1.8 px lines
};

export const TAG_GROUPS: { id: TagGroupT; label: string }[] = [
	{ id: 'hazard', label: 'Hazards' },
	{ id: 'access', label: 'Access' },
	{ id: 'good', label: 'Good to know' }
];

// The tags, in the order they're shown. Ids are short slugs; a tag that later goes from this list
// stays in the data but isn't shown.
export const TAGS: TagT[] = [
	{
		id: 'wet',
		label: 'Wet',
		tip: 'Water underfoot or a streamway: expect to get wet',
		group: 'hazard',
		icon: 'M3 7q3-3 6 0t6 0 6 0M3 12q3-3 6 0t6 0 6 0M3 17q3-3 6 0t6 0 6 0'
	},
	{
		id: 'sump',
		label: 'Sumps or swims',
		tip: 'Flooded passage: a duck, a swim or a sump to dive',
		group: 'hazard',
		icon: 'M4 20v-8a8 8 0 0 1 16 0v8ZM4 14q2-2 4 0t4 0 4 0 4 0M4 17.5q2-2 4 0t4 0 4 0 4 0'
	},
	{
		id: 'flood',
		label: 'Flood risk',
		tip: 'Floods after rain: check the forecast before going in',
		group: 'hazard',
		icon: 'M7 14a3 3 0 0 1 0-6A5 5 0 0 1 17 9a2.5 2.5 0 0 1 0 5ZM8 17l-1 3M12 17l-1 3M16 17l-1 3'
	},
	{
		id: 'vertical',
		label: 'Vertical',
		tip: 'Pitches that need rope (SRT) or a ladder',
		group: 'hazard',
		icon: 'M5 3h14M12 3v13M8.5 12.5 12 16l3.5-3.5M8 21h8'
	},
	{
		id: 'squeeze',
		label: 'Tight squeezes',
		tip: 'Constrictions that not everyone fits through',
		group: 'hazard',
		icon: 'M4 3v18M20 3v18M7 12h4M9 9.5l2.5 2.5L9 14.5M17 12h-4M15 9.5 12.5 12l2.5 2.5'
	},
	{
		id: 'loose',
		label: 'Loose rock',
		tip: 'Unstable boulders or loose walls and roof',
		group: 'hazard',
		icon: 'M3 21h18M4 21l1.5-4.5 4-1.5 3 2.5.5 3.5M14 3.5l3.5-1L20 5l-1.5 3.5H15ZM16 12l2-.5 1 2-2 1Z'
	},
	{
		id: 'bad-air',
		label: 'Bad air',
		tip: 'Low oxygen or high carbon dioxide in places',
		group: 'hazard',
		icon: 'M3 9h10a3 3 0 1 0-3-3M3 13h15a3 3 0 1 1-3 3M3 17h6M4 3l16 18'
	},
	{
		id: 'private',
		label: 'Private land',
		tip: 'On private property: ask the landowner before going',
		group: 'access',
		icon: 'M5 20V8l1.5-2L8 8v12M11 20V8l1.5-2L14 8v12M17 20V8l1.5-2L20 8v12M3 11h18M3 16h18'
	},
	{
		id: 'gated',
		label: 'Gated',
		tip: 'Locked gate: a key or permit is needed',
		group: 'access',
		icon: 'M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1ZM8 11V8a4 4 0 0 1 8 0v3M12 15v2'
	},
	{
		id: 'bats',
		label: 'Bats',
		tip: 'Bats roost here: closed in some seasons, keep noise and lights down',
		group: 'access',
		icon:
			'M12 10 10.8 7.8l-.5 2.4C8 9.4 4.5 9.2 2 11c1.6 0 2.6.7 3 1.8 1-.6 2.2-.4 3 .4 1-.3 1.9.4 2.3 1.4L12 16.5' +
			'l1.7-1.9c.4-1 1.3-1.7 2.3-1.4.8-.8 2-1 3-.4.4-1.1 1.4-1.8 3-1.8-2.5-1.8-6-1.6-8.3-.8l-.5-2.4Z'
	},
	{
		id: 'remote',
		label: 'Long or remote',
		tip: 'A long walk in, or a long trip underground',
		group: 'access',
		icon: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18ZM12 7v5l3.5 2'
	},
	{
		id: 'starter',
		label: 'Good starter cave',
		tip: 'Easy going: good for a first trip underground',
		group: 'good',
		icon: 'M12 21v-8M8 21h8M12 13C12 9 9.5 6.5 5 6.5c0 4 2.5 6.5 7 6.5ZM12 11c0-3 2-5.5 6.5-5.5 0 3.5-2.5 5.5-6.5 5.5Z'
	},
	{
		id: 'fragile',
		label: 'Fragile formations',
		tip: 'Delicate formations: keep to the path and touch nothing',
		group: 'good',
		icon: 'M3 3h18M6 3l1.5 6L9 3M11 3l1 9 1-9M16 3l1 4.5 1-4.5M3 21h18M10.5 21l1.5-5.5 1.5 5.5M17 21l1-3 1 3'
	}
];

export const TAG_BY_ID = new Map(TAGS.map((t) => [t.id, t]));

// The known tags among ids, in the list's order.
export const knownTags = (ids: readonly string[] | null | undefined) =>
	TAGS.filter((t) => ids?.includes(t.id));

// What a search looks through: the tags' names.
export const tagWords = (ids: readonly string[] | null | undefined) =>
	knownTags(ids).map((t) => t.label);

// Tags as stored: the known ones in the list's order, then any the list doesn't know (yet).
export const sortTags = (ids: readonly string[]) => [
	...TAGS.filter((t) => ids.includes(t.id)).map((t) => t.id),
	...ids.filter((id, i) => !TAG_BY_ID.has(id) && ids.indexOf(id) === i)
];

// ------------------------------------------------------------ the data

// WGS84 degrees, and metres above sea level when known.
export type EntranceT = { lat: number; lon: number; alt: number | null };

// How the entrance goes online: exactly, rounded to about a kilometre, or not at all (it's always
// kept exactly on this computer). About a kilometre unless chosen otherwise: cave locations can
// be sensitive (conservation, landowners), and an exact pin is easy to publish by mistake.
export type ShareT = 'exact' | 'approximate' | 'none';
export const DEFAULT_SHARE: ShareT = 'approximate';

// info.json in a scan's folder, as the server reads it.
export type InfoT = {
	description: string;
	tags: string[];
	entrance: EntranceT | null;
	photo: string | null; // a file in the same folder: entrance.webp (entrance.jpg from some browsers)
	entrance_online: ShareT;
};

// The scan document's `info` online (missing on scans published before it).
export type CloudInfoT = {
	description: string;
	tags: string[];
	entrance: EntranceT | null; // as published: rounded, or null, as the owner chose
	entranceApprox?: boolean; // rounded to about a kilometre
};

export const emptyInfo = (): InfoT => ({
	description: '',
	tags: [],
	entrance: null,
	photo: null,
	entrance_online: DEFAULT_SHARE
});

// Whether there's anything to show.
export function hasInfo(
	info: Pick<CloudInfoT, 'description' | 'tags' | 'entrance'> | null | undefined,
	photo = false
) {
	return Boolean(
		photo || info?.description?.trim() || knownTags(info?.tags).length || info?.entrance
	);
}

// About a kilometre: 0.01° is 1.1 km north to south, and less east to west away from the equator.
export const roughly = (e: EntranceT): EntranceT => ({
	lat: Math.round(e.lat * 100) / 100,
	lon: Math.round(e.lon * 100) / 100,
	alt: null
});

// What the scan's document holds of a scan's info, with the entrance as the owner chose to share it.
export function toCloud(info: InfoT): CloudInfoT {
	const e = info.entrance;
	const share = e ? info.entrance_online : 'none';
	return {
		description: info.description.trim(),
		tags: sortTags(info.tags),
		entrance: !e || share === 'none' ? null : share === 'exact' ? { ...e } : roughly(e),
		entranceApprox: share === 'approximate'
	};
}

// Whether two online infos say the same.
export function sameCloud(a: CloudInfoT | null | undefined, b: CloudInfoT | null | undefined) {
	const norm = (i: CloudInfoT | null | undefined) =>
		JSON.stringify(
			i && hasInfo(i)
				? [
						i.description.trim(),
						sortTags(i.tags),
						i.entrance && [i.entrance.lat, i.entrance.lon, i.entrance.alt ?? null],
						Boolean(i.entrance && i.entranceApprox)
					]
				: null
		);
	return norm(a) === norm(b);
}

// ------------------------------------------------------------ coordinates

export type ParsedT = { lat: number; lon: number } | { error: string };

const NUM = String.raw`(-?\d+(?:\.\d+)?)`;
// One coordinate: decimal degrees, or degrees with minutes (and seconds) marked ° ' ", with a
// hemisphere letter before or after it.
const PART = String.raw`${NUM}\s*(?:°\s*(?:(\d+(?:\.\d+)?)\s*'\s*(?:(\d+(?:\.\d+)?)\s*"\s*)?)?)?`;
const ONE = new RegExp(String.raw`([NSEW])\s*${PART}|${PART}\s*([NSEW])?`, 'y');
// Positions in links: Google Maps (@lat,lon or ?q=lat,lon), OpenStreetMap (map=zoom/lat/lon or
// mlat=…&mlon=…), Apple Maps (ll=lat,lon) and geo: URIs.
const LINKS = [
	/@(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/,
	/map=\d+(?:\.\d+)?\/(-?\d+(?:\.\d+)?)\/(-?\d+(?:\.\d+)?)/,
	/mlat=(-?\d+(?:\.\d+)?)&mlon=(-?\d+(?:\.\d+)?)/,
	/[?&](?:q|query|ll|daddr|center)=(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)/,
	/^geo:(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)/
];
export const COORDS_HELP = 'Use latitude, longitude in degrees, e.g. 51.23456, -2.34567';

// A position typed or pasted: "51.2345, -2.3456", "51.2345 N 2.3456 W", 51°14'4"N 2°20'44"W, or
// a map link. Latitude first unless the letters say otherwise.
export function parseCoords(text: string): ParsedT {
	let s = text.trim();
	if (!s) return { error: COORDS_HELP };
	if (/^(https?:|geo:)/i.test(s)) {
		try {
			s = decodeURIComponent(s);
		} catch {
			// Not encoded after all.
		}
		for (const re of LINKS) {
			const m = s.match(re);
			if (m) return checked(Number(m[1]), Number(m[2]));
		}
		return { error: 'That link has no position in it. ' + COORDS_HELP };
	}
	s = s
		.toUpperCase()
		.replace(/[º˚]/g, '°')
		.replace(/[′’‘]/g, "'")
		.replace(/[″“”]|''/g, '"');
	const found: { value: number; hemi: string | null }[] = [];
	let at = 0;
	while (at < s.length) {
		const sep = /[\s,;]+/y;
		sep.lastIndex = at;
		if (sep.test(s)) at = sep.lastIndex;
		if (at >= s.length) break;
		ONE.lastIndex = at;
		const m = ONE.exec(s);
		if (!m || ONE.lastIndex === at) return { error: COORDS_HELP };
		at = ONE.lastIndex;
		const lead = m[1] !== undefined;
		const [deg, min, sec] = (lead ? m.slice(2, 5) : m.slice(5, 8)).map((v) =>
			v === undefined ? 0 : Number(v)
		);
		if (min >= 60 || sec >= 60) return { error: 'Minutes and seconds go up to 60. ' + COORDS_HELP };
		const raw = (lead ? m[2] : m[5]) ?? '';
		const size = Math.abs(deg) + min / 60 + sec / 3600;
		const hemi = (lead ? m[1] : m[8]) ?? null;
		const negative = raw.startsWith('-') || hemi === 'S' || hemi === 'W';
		found.push({ value: negative ? -size : size, hemi });
	}
	if (found.length !== 2) return { error: COORDS_HELP };
	const [a, b] = found;
	const isLon = (h: string | null) => h === 'E' || h === 'W';
	const isLat = (h: string | null) => h === 'N' || h === 'S';
	if ((isLon(a.hemi) && !isLon(b.hemi)) || (isLat(b.hemi) && !isLat(a.hemi)))
		return checked(b.value, a.value);
	return checked(a.value, b.value);
}

function checked(lat: number, lon: number): ParsedT {
	if (!Number.isFinite(lat) || !Number.isFinite(lon)) return { error: COORDS_HELP };
	if (Math.abs(lat) > 90) return { error: 'Latitude goes from -90 to 90. ' + COORDS_HELP };
	if (Math.abs(lon) > 180) return { error: 'Longitude goes from -180 to 180. ' + COORDS_HELP };
	return { lat: round(lat, 7), lon: round(lon, 7) };
}

const round = (v: number, places: number) => Math.round(v * 10 ** places) / 10 ** places;

// "51.23456, -2.34567": five places is about a metre (two for a rounded position).
export const fmtCoords = (e: { lat: number; lon: number }, places = 5) =>
	`${e.lat.toFixed(places)}, ${e.lon.toFixed(places)}`;

// A link to the position on OpenStreetMap.
export const osmLink = (e: { lat: number; lon: number }, zoom = 15) =>
	`https://www.openstreetmap.org/?mlat=${e.lat}&mlon=${e.lon}#map=${zoom}/${e.lat}/${e.lon}`;
