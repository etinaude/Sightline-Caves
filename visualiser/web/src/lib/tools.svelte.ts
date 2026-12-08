// The tools that take clicks on the map: measuring, markers, levelling from three floor points,
// and placing a cross-section. One at a time; Esc always leaves. Measurements and markers are in
// map coordinates and remembered per map for this browser tab; markers go into the final scan.
// A marker can have photos: kept by name, wherever the map's PhotoStoreT says.
import { smallPhoto } from '#lib/files.ts';
import { load, save, view } from '#lib/view.svelte.ts';
import { split, upFromPoints, vec, type Vec3T } from '#lib/viewer/coords.ts';
import type { PickT } from '#lib/viewer/viewer.ts';

export type ToolT = 'none' | 'measure' | 'marker' | 'level' | 'section';
export type MeasureT = { id: number; points: Vec3T[] };
export type MarkerT = { id: number; name: string; note: string; p: Vec3T; photos: string[] };

// Where a map's marker photos are: a link to each, by its name, and (on a map whose markers can be
// changed) where a new one is sent, which answers with the name it's kept under.
export type PhotoStoreT = { url: (name: string) => string; add?: (photo: Blob) => Promise<string> };

export const MARKER_PHOTOS = 50; // photos on one marker, at most (server.py's)

// A camera, as an SVG path on a 24 px grid (drawn with a stroke): a marker with photos.
export const CAMERA =
	'M3 8.5A2 2 0 0 1 5 6.5h2.5L9 4.5h6l1.5 2H19a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2zM12 16a3.25 3.25 0 1 0 0-6.5 3.25 3.25 0 0 0 0 6.5z';

// Saved markers (a saved scan's, or a published scan's, whose photos are files) as the tools
// keep them.
export const asMarkers = (
	list: { name: string; note?: string; p: Vec3T; photos?: (string | { name: string })[] }[]
): MarkerT[] =>
	list.map((m, i) => ({
		id: i + 1,
		name: m.name,
		note: m.note ?? '',
		p: m.p,
		photos: (m.photos ?? []).map((f) => (typeof f === 'string' ? f : f.name))
	}));

export const HINTS: Record<Exclude<ToolT, 'none'>, string> = {
	measure: 'Click points to measure · Backspace takes back the last · Enter finishes · Esc stops',
	marker: 'Click where the marker goes · Esc stops',
	level: 'Click three points on floor you know is level · Backspace takes one back · Esc stops',
	section: 'Click a point in the passage: the section goes across your view there · Esc stops'
};

class Tools {
	tool = $state<ToolT>('none');
	measures = $state<MeasureT[]>([]);
	drawing = $state(false); // the last measurement is still taking points
	markers = $state<MarkerT[]>([]);
	pending = $state.raw<Vec3T | null>(null); // a marker waiting for its name
	levelPoints = $state.raw<Vec3T[]>([]);
	levelTilt = $state<number | null>(null); // degrees the last levelling turned the map by
	note = $state(''); // a short message over the view
	editable = $state(true); // markers and levelling can be changed: not a saved scan's, nor in View
	photos = $state.raw<PhotoStoreT | null>(null); // where this map's marker photos are
	adding = $state(0); // photos being made small and sent
	photoError = $state<string | null>(null);
	showing = $state.raw<{ id: number; i: number } | null>(null); // the marker photo open

	#scope = '';
	#own = true; // the markers are this map's, kept with it (not a saved scan's, read-only)
	#locked = false; // the View tab of a map being edited: looking only
	#nextId = 1;
	#noteTimer: ReturnType<typeof setTimeout> | undefined;
	#photoRun = 0; // photos still being sent belong to this map while it's the same

	constructor() {
		view.onClick = (hit) => this.#click(hit);
	}

	// A new map: its own measurements and markers (a saved scan's markers, read-only), and where
	// their photos are.
	setScope(
		scope: string,
		editable: boolean,
		markers: MarkerT[] | null = null,
		photos: PhotoStoreT | null = null
	) {
		this.use('none');
		this.#scope = scope;
		this.#own = editable;
		this.editable = editable && !this.#locked;
		const saved = load<{ measures: MeasureT[]; markers?: MarkerT[] }>(scope, 'notes');
		this.measures = saved?.measures ?? [];
		this.markers = (markers ?? saved?.markers ?? []).map((m) => ({ ...m, photos: m.photos ?? [] }));
		this.#nextId =
			Math.max(0, ...this.measures.map((m) => m.id), ...this.markers.map((m) => m.id)) + 1;
		this.levelTilt = null;
		this.photos = photos;
		this.#photoRun++;
		this.adding = 0;
		this.photoError = null;
		this.showing = null;
	}

	clear() {
		this.use('none');
		this.measures = [];
		this.markers = [];
		this.levelTilt = null;
		this.showing = null;
		this.#store();
	}

	#store() {
		const notes = $state.snapshot({ measures: this.measures, markers: this.markers });
		save(this.#scope, 'notes', this.#own ? notes : { measures: notes.measures });
	}

	// The View tab (on): the markers and levelling stay as they are, whatever the map.
	lock(on: boolean) {
		this.#locked = on;
		this.editable = this.#own && !on;
		if (!this.editable && (this.tool === 'marker' || this.tool === 'level')) this.use('none');
	}

	// Switch to a tool, or (the same one again, or 'none') back to just looking.
	use(tool: ToolT) {
		if (tool !== 'none' && (!view.header || view.flying)) return;
		if ((tool === 'marker' || tool === 'level') && !this.editable) return;
		this.#finishDrawing();
		this.pending = null;
		this.levelPoints = [];
		this.tool = this.tool === tool ? 'none' : tool;
		view.setToolActive(this.tool !== 'none');
	}

	escape() {
		if (this.showing) this.showing = null;
		else if (this.pending) this.pending = null;
		else this.use('none');
	}

	say(text: string) {
		this.note = text;
		clearTimeout(this.#noteTimer);
		this.#noteTimer = setTimeout(() => (this.note = ''), 2500);
	}

	#click(hit: PickT | null) {
		if (this.tool === 'none') return;
		if (!hit) return this.say('No point here');
		if (this.tool === 'measure') this.#measurePoint(hit.map);
		else if (this.tool === 'marker') this.pending = hit.map;
		else if (this.tool === 'level') this.#levelPoint(hit.map);
		else if (this.tool === 'section') {
			view.placeSection(hit.map, view.cuts.section?.thickness ?? 0.2);
			this.use('none');
		}
	}

	// ------------------------------------------------------------ measuring

	#measurePoint(p: Vec3T) {
		const m = this.drawing ? this.measures.at(-1) : null;
		if (!m) {
			this.measures.push({ id: this.#nextId++, points: [p] });
			this.drawing = true;
		} else if (vec(m.points.at(-1)!).distanceTo(vec(p)) > 1e-4) {
			m.points.push(p); // (not a double-click's second click on the same point)
		}
		this.#store();
	}

	// Enter: this measurement is done; the next click starts another.
	finish() {
		this.#finishDrawing();
	}

	#finishDrawing() {
		if (!this.drawing) return;
		this.drawing = false;
		if ((this.measures.at(-1)?.points.length ?? 0) < 2) this.measures.pop();
		this.#store();
	}

	// Backspace: take back the last point.
	back() {
		if (this.tool === 'level') {
			this.levelPoints = this.levelPoints.slice(0, -1);
		} else if (this.tool === 'measure' && this.drawing) {
			const m = this.measures.at(-1)!;
			m.points.pop();
			if (!m.points.length) {
				this.measures.pop();
				this.drawing = false;
			}
			this.#store();
		}
	}

	removeMeasure(id: number) {
		if (this.drawing && this.measures.at(-1)?.id === id) this.drawing = false;
		this.measures = this.measures.filter((m) => m.id !== id);
		this.#store();
	}

	clearMeasures() {
		this.drawing = false;
		this.measures = [];
		this.#store();
	}

	// Total length, and (when levelled) the level and vertical parts of a straight measurement.
	lengths(m: MeasureT) {
		const frame = view.frame;
		if (!frame || m.points.length < 2) return null;
		const parts = m.points.slice(1).map((p, i) => split(m.points[i], p, frame));
		const total = parts.reduce((sum, s) => sum + s.length, 0);
		return { total, parts, levelled: frame.levelled };
	}

	// ------------------------------------------------------------ markers

	// The marker waiting for its name, added; with photos, those go on it as they're sent.
	addMarker(name: string, note = '', photos: File[] = []) {
		if (!this.pending) return;
		const id = this.#nextId++;
		this.markers.push({
			id,
			name: name.trim() || `${photos.length ? 'Photo' : 'Marker'} ${id}`,
			note: note.trim(),
			p: this.pending,
			photos: []
		});
		this.pending = null;
		this.#store();
		if (photos.length) this.addPhotos(id, photos);
	}

	renameMarker(id: number, name: string) {
		const m = this.markers.find((x) => x.id === id);
		if (m && name.trim()) m.name = name.trim();
		this.#store();
	}

	removeMarker(id: number) {
		this.markers = this.markers.filter((m) => m.id !== id);
		if (this.showing?.id === id) this.showing = null;
		this.#store();
	}

	// ------------------------------------------------------------ marker photos

	get canAddPhotos() {
		return this.editable && Boolean(this.photos?.add);
	}

	photoUrl(name: string) {
		return this.photos?.url(name) ?? '';
	}

	// Photos for a marker, each made small, sent, then put on it, in the order chosen.
	async addPhotos(id: number, files: File[]) {
		const add = this.photos?.add;
		if (!add || !this.editable || !files.length) return;
		const run = this.#photoRun;
		this.photoError = null;
		this.adding += files.length;
		for (const [i, file] of files.entries()) {
			try {
				const m = this.markers.find((x) => x.id === id);
				if (!m) throw new Error('its marker was deleted');
				if (m.photos.length >= MARKER_PHOTOS)
					throw new Error(`a marker takes ${MARKER_PHOTOS} photos at most`);
				const name = await add(await smallPhoto(file));
				if (run !== this.#photoRun) return; // another map now
				const now = this.markers.find((x) => x.id === id);
				if (!now) throw new Error('its marker was deleted');
				now.photos.push(name);
				this.#store();
			} catch (err) {
				if (run !== this.#photoRun) return;
				const why = err instanceof Error ? err.message : String(err);
				this.photoError = `Couldn’t add ${file.name}: ${why}`;
				if (!this.markers.some((x) => x.id === id)) {
					this.adding -= files.length - i;
					return;
				}
			}
			this.adding--;
		}
	}

	removePhoto(id: number, name: string) {
		const m = this.markers.find((x) => x.id === id);
		if (!m || !this.editable) return;
		m.photos = m.photos.filter((n) => n !== name);
		this.#store();
		const s = this.showing;
		if (s?.id === id)
			this.showing = m.photos.length ? { id, i: Math.min(s.i, m.photos.length - 1) } : null;
	}

	// Open a marker's photos over the view, at the i-th; step through them; close them.
	showPhotos(id: number, i = 0) {
		const m = this.markers.find((x) => x.id === id);
		if (m?.photos.length) this.showing = { id, i: Math.min(i, m.photos.length - 1) };
	}

	stepPhoto(by: number) {
		const s = this.showing;
		const n = this.markers.find((x) => x.id === s?.id)?.photos.length ?? 0;
		if (s && n) this.showing = { id: s.id, i: (s.i + by + n) % n };
	}

	// ------------------------------------------------------------ levelling

	#levelPoint(p: Vec3T) {
		this.levelPoints = [...this.levelPoints, p];
		if (this.levelPoints.length < 3) return;
		const r = upFromPoints(this.levelPoints, view.frame?.up.toArray() ?? [0, 0, 1]);
		this.levelPoints = [];
		if (!r.up) return this.say(r.error ?? "Can't level from those points");
		this.use('none');
		view.setLevel({ up: r.up, from: 'points' });
		this.levelTilt = r.tilt;
	}

	unlevel() {
		view.setLevel(null);
		this.levelTilt = null;
	}
}

export const tools = new Tools();
