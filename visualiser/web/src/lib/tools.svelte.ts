// The tools that take clicks on the map: measuring, markers, levelling from three floor points,
// and placing a cross-section. One at a time; Esc always leaves. Measurements and markers are in
// map coordinates and remembered per map for this browser tab; markers go into the final scan.
import { load, save, view } from '#lib/view.svelte.ts';
import { formatLength, split, upFromPoints, vec, type Vec3T } from '#lib/viewer/coords.ts';
import { saveImage } from '#lib/viewer/screenshot.ts';
import type { PickT } from '#lib/viewer/viewer.ts';

export type ToolT = 'none' | 'measure' | 'marker' | 'level' | 'section';
export type MeasureT = { id: number; points: Vec3T[] };
export type MarkerT = { id: number; name: string; note: string; p: Vec3T };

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
	editable = $state(true); // markers and levelling: not on saved scans, which are view-only

	#scope = '';
	#nextId = 1;
	#noteTimer: ReturnType<typeof setTimeout> | undefined;

	constructor() {
		view.onClick = (hit) => this.#click(hit);
	}

	// A new map: its own measurements and markers (a saved scan's markers, read-only).
	setScope(scope: string, editable: boolean, markers: MarkerT[] | null = null) {
		this.use('none');
		this.#scope = scope;
		this.editable = editable;
		const saved = load<{ measures: MeasureT[]; markers?: MarkerT[] }>(scope, 'notes');
		this.measures = saved?.measures ?? [];
		this.markers = markers ?? saved?.markers ?? [];
		this.#nextId =
			Math.max(0, ...this.measures.map((m) => m.id), ...this.markers.map((m) => m.id)) + 1;
		this.levelTilt = null;
	}

	clear() {
		this.use('none');
		this.measures = [];
		this.markers = [];
		this.levelTilt = null;
		this.#store();
	}

	#store() {
		const notes = $state.snapshot({ measures: this.measures, markers: this.markers });
		save(this.#scope, 'notes', this.editable ? notes : { measures: notes.measures });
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
		if (this.pending) this.pending = null;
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

	addMarker(name: string, note = '') {
		if (!this.pending) return;
		const id = this.#nextId++;
		this.markers.push({
			id,
			name: name.trim() || `Marker ${id}`,
			note: note.trim(),
			p: this.pending
		});
		this.pending = null;
		this.#store();
	}

	renameMarker(id: number, name: string) {
		const m = this.markers.find((x) => x.id === id);
		if (m && name.trim()) m.name = name.trim();
		this.#store();
	}

	removeMarker(id: number) {
		this.markers = this.markers.filter((m) => m.id !== id);
		this.#store();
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

	// ------------------------------------------------------------ images

	// The view as a PNG, with the measurements and markers drawn on it.
	saveImage(title: string, scale = 1) {
		if (!view.viewer) return;
		const name = { '3d': '3D view', plan: 'Plan', elevation: 'Elevation (projected)' }[
			view.projection
		];
		saveImage(
			view.viewer,
			{
				title,
				what: `${name}, ${view.frame?.levelled ? 'levelled' : 'not levelled'}`,
				lines: this.measures
					.filter((m) => m.points.length > 1)
					.map((m) => ({ points: m.points, label: formatLength(this.lengths(m)?.total ?? 0) })),
				markers: this.markers.map((m) => ({ p: m.p, name: m.name }))
			},
			scale
		);
	}
}

export const tools = new Tools();
