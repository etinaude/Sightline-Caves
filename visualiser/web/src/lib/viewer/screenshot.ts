// Save the view as a PNG for a report: the picture as seen (without the part under the panel),
// the measurements and markers on it, and a footer saying what it is. Plan and elevation views
// get a scale bar; perspective views have no single scale, so they don't.
import type { Vec3T } from './coords';
import type { Viewer } from './viewer';

export type ImageNotesT = {
	title: string; // the scan's name
	what: string; // e.g. "Plan, levelled from 3 floor points"
	lines: { points: Vec3T[]; label: string }[];
	markers: { p: Vec3T; name: string }[];
};

// A tidy length for a scale bar about `px` pixels long: 1, 2 or 5 times a power of ten.
export function niceLength(metresPerPx: number, px: number) {
	const raw = metresPerPx * px;
	const p = Math.pow(10, Math.floor(Math.log10(raw)));
	const m = [5, 2, 1].map((k) => k * p).find((v) => v <= raw) ?? p;
	return { metres: m, px: m / metresPerPx };
}

export function saveImage(viewer: Viewer, notes: ImageNotesT, scale: number) {
	const metresPerPx = viewer.metresPerPixel();
	const shot = viewer.capture(scale);
	const { canvas, pixelRatio: k, left } = shot;
	const g = canvas.getContext('2d')!;
	const at = (p: Vec3T) => {
		const s = viewer.project(p);
		return s && { x: (s.x - left) * k, y: s.y * k };
	};
	const text = (t: string, x: number, y: number, size: number, align: CanvasTextAlign = 'left') => {
		g.font = `600 ${size * k}px system-ui, sans-serif`;
		g.textAlign = align;
		g.lineWidth = 4 * k;
		g.strokeStyle = 'rgba(13,16,20,0.85)';
		g.strokeText(t, x, y);
		g.fillStyle = '#fff';
		g.fillText(t, x, y);
	};

	for (const line of notes.lines) {
		const pts = line.points.map(at);
		if (pts.some((p) => !p)) continue;
		g.beginPath();
		pts.forEach((p, i) => (i ? g.lineTo(p!.x, p!.y) : g.moveTo(p!.x, p!.y)));
		g.lineWidth = 5 * k;
		g.strokeStyle = 'rgba(13,16,20,0.8)';
		g.stroke();
		g.lineWidth = 2 * k;
		g.strokeStyle = '#fff';
		g.stroke();
		const end = pts.at(-1)!;
		text(line.label, end.x + 8 * k, end.y - 8 * k, 13);
	}
	for (const m of notes.markers) {
		const p = at(m.p);
		if (!p) continue;
		g.beginPath();
		g.arc(p.x, p.y, 5 * k, 0, 2 * Math.PI);
		g.fillStyle = '#e8c547';
		g.fill();
		text(m.name, p.x + 9 * k, p.y + 4 * k, 13);
	}

	// Footer: name, what view, date; a scale bar where there is one scale.
	const h = canvas.height;
	text(notes.title, 16 * k, h - 34 * k, 16);
	text(`${notes.what} · ${new Date().toLocaleString()}`, 16 * k, h - 14 * k, 12);
	if (metresPerPx) {
		const bar = niceLength(metresPerPx / k, 160 * k);
		const x = canvas.width - bar.px - 140 * k;
		const y = h - 22 * k;
		g.fillStyle = 'rgba(13,16,20,0.85)';
		g.fillRect(x - 3 * k, y - 3 * k, bar.px + 6 * k, 10 * k);
		g.fillStyle = '#fff';
		g.fillRect(x, y, bar.px, 4 * k);
		text(`${bar.metres} m`, x + bar.px / 2, y - 8 * k, 12, 'center');
	}

	canvas.toBlob((blob) => {
		if (!blob) return;
		const a = document.createElement('a');
		const stamp = new Date().toISOString().slice(0, 16).replace(/[-:]/g, '').replace('T', '-');
		a.download = `${notes.title.replace(/[^\w.-]+/g, '_')}_${stamp}.png`;
		a.href = URL.createObjectURL(blob);
		a.click();
		setTimeout(() => URL.revokeObjectURL(a.href), 1000);
	}, 'image/png');
}
