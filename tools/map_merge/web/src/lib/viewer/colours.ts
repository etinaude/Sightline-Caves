// Colours shared by the 3D view and its legend.

type RgbT = [number, number, number];

// The same blue-cyan-green-yellow-red ramp as merged.ply (cloudio.height_colours).
export const RAMP: RgbT[] = [
	[0.19, 0.07, 0.99],
	[0.07, 0.75, 0.93],
	[0.25, 0.85, 0.35],
	[0.98, 0.83, 0.12],
	[0.85, 0.15, 0.1]
];

// One colour per input file, for colouring by scan.
export const PALETTE = [
	'#3fb6a8',
	'#f08a4b',
	'#8e9cf5',
	'#e8c547',
	'#e26d9b',
	'#6fd08c',
	'#5ab4f0',
	'#d95f4f',
	'#b38be0',
	'#c8c8c8'
];

export const HEIGHT_CSS = `linear-gradient(to right, ${RAMP.map(
	(s) => `rgb(${s.map((v) => Math.round(v * 255)).join(',')})`
).join(', ')})`;
export const INTENSITY_CSS = 'linear-gradient(to right, rgb(35,35,43), rgb(255,255,250))';

// 0-255 RGB at t (0-1) along the ramp.
export function ramp(t: number): RgbT {
	t = Math.min(1, Math.max(0, t));
	const x = t * (RAMP.length - 1);
	const i = Math.min(Math.floor(x), RAMP.length - 2);
	const f = x - i;
	return [0, 1, 2].map((j) =>
		Math.round(255 * (RAMP[i][j] * (1 - f) + RAMP[i + 1][j] * f))
	) as RgbT;
}

export const hexRgb = (hex: string): RgbT =>
	[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)) as RgbT;
