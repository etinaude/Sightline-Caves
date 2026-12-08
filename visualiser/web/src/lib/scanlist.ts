// What the two lists of scans (this computer's and the online library's) share: searching,
// sorting, and grouping by cave.
export type SortT = 'newest' | 'oldest' | 'name' | 'size' | 'points';

export const NO_CAVE = 'No cave set';

// Whether a scan's texts hold every word of the search, ignoring case.
export function searcher(search: string) {
	const words = search.toLowerCase().split(/\s+/).filter(Boolean);
	return (texts: (string | null | undefined)[]) => {
		const text = texts.join(' ').toLowerCase();
		return words.every((w) => text.includes(w));
	};
}

type MeasuresT<T> = Record<'time' | 'size' | 'points', (s: T) => number>;

export function sorter<T extends { name: string }>(
	sort: SortT,
	{ time, size, points }: MeasuresT<T>
) {
	const by: Record<SortT, (a: T, b: T) => number> = {
		newest: (a, b) => time(b) - time(a),
		oldest: (a, b) => time(a) - time(b),
		name: (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }),
		size: (a, b) => size(b) - size(a),
		points: (a, b) => points(b) - points(a)
	};
	return by[sort];
}

// The scans by title, each group in the scans' order; the groups by rank, then title.
export function grouped<T>(scans: T[], title: (s: T) => string, rank: (title: string) => number) {
	const groups = new Map<string, T[]>();
	for (const s of scans) {
		const t = title(s);
		const group = groups.get(t);
		if (group) group.push(s);
		else groups.set(t, [s]);
	}
	return [...groups]
		.map(([title, scans]) => ({ title, scans }))
		.sort((a, b) => rank(a.title) - rank(b.title) || a.title.localeCompare(b.title));
}
