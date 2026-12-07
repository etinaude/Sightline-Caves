// The Scans page's list: what's saved in the library folder, and how it's searched, filtered and
// sorted. Kept here rather than in the page, so coming back from a scan finds the list as it was
// left (search, filters, scroll), without waiting for the server.
import { apiJson, message } from '#lib/api.ts';
import { tagWords } from '#lib/info.ts';
import type { ScanKindT, ScanT } from '#lib/types/types.ts';

export type SortT = 'newest' | 'oldest' | 'name' | 'size' | 'points';
export type GroupT = { title: string; scans: ScanT[] };

// The kinds the filter offers; a scan still saving is shown with the final scans.
export const KINDS: { kind: ScanKindT; label: string }[] = [
	{ kind: 'final', label: 'Final scans' },
	{ kind: 'merge', label: 'Merges' },
	{ kind: 'session', label: 'Sessions' },
	{ kind: 'cloud', label: 'Other clouds' }
];
const filterKind = (s: ScanT) => (s.kind === 'saving' ? 'final' : s.kind);
const NO_CAVE = 'No cave set';

class Library {
	root = $state('');
	scans = $state.raw<ScanT[]>([]);
	loaded = $state(false);
	error = $state<string | null>(null);
	search = $state('');
	chosen = $state<ScanKindT[] | null>(null); // null: final scans if there are any, else all
	sort = $state<SortT>('newest');
	scrollTop = 0;

	#timer: ReturnType<typeof setTimeout> | undefined;
	#watching = false;

	get kinds(): ScanKindT[] {
		if (this.chosen) return this.chosen;
		return this.scans.some((s) => filterKind(s) === 'final') ? ['final'] : KINDS.map((k) => k.kind);
	}

	count(kind: ScanKindT) {
		return this.scans.filter((s) => filterKind(s) === kind).length;
	}

	toggle(kind: ScanKindT) {
		const now = this.kinds;
		this.chosen = now.includes(kind) ? now.filter((k) => k !== kind) : [...now, kind];
	}

	get shown(): ScanT[] {
		const words = this.search.toLowerCase().split(/\s+/).filter(Boolean);
		const kinds = this.kinds;
		const time = (s: ScanT) => s.modified ?? 0;
		const by: Record<SortT, (a: ScanT, b: ScanT) => number> = {
			newest: (a, b) => time(b) - time(a),
			oldest: (a, b) => time(a) - time(b),
			name: (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }),
			size: (a, b) => b.size - a.size,
			points: (a, b) => (b.points ?? 0) - (a.points ?? 0)
		};
		return this.scans
			.filter((s) => kinds.includes(filterKind(s)))
			.filter((s) => {
				const text = [s.name, s.cave, s.notes, s.folder, ...tagWords(s.tags)]
					.join(' ')
					.toLowerCase();
				return words.every((w) => text.includes(w));
			})
			.sort(by[this.sort]);
	}

	// By cave; scans with none set, by the folder they're in when that isn't the top one.
	get groups(): GroupT[] {
		const groups = new Map<string, ScanT[]>();
		for (const s of this.shown) {
			const parent = s.folder.includes('/') ? s.folder.slice(0, s.folder.lastIndexOf('/')) : '';
			const title = s.cave ?? (parent ? `${parent}/` : NO_CAVE);
			groups.set(title, [...(groups.get(title) ?? []), s]);
		}
		const rank = (t: string) => (t === NO_CAVE ? 2 : t.endsWith('/') ? 1 : 0);
		return [...groups]
			.map(([title, scans]) => ({ title, scans }))
			.sort((a, b) => rank(a.title) - rank(b.title) || a.title.localeCompare(b.title));
	}

	async refresh() {
		try {
			const res = await apiJson<{ root: string; scans: ScanT[] }>('library');
			this.root = res.root;
			this.scans = res.scans;
			this.error = null;
		} catch (err) {
			this.error = message(err);
		} finally {
			this.loaded = true;
		}
	}

	// Look again now and then while the page is open: quickly while thumbnails are being made,
	// slowly otherwise (a scan saved from the Merge page then shows up).
	watch() {
		this.#watching = true;
		// The first look even in a background tab (opened there, the list would stay empty).
		const tick = async (first = false) => {
			if (!this.#watching) return;
			if (first || !document.hidden) await this.refresh();
			if (!this.#watching) return;
			const busy = this.scans.some((s) => s.building === 'queued' || s.building === 'running');
			this.#timer = setTimeout(tick, busy ? 2000 : 10000);
		};
		tick(true);
		return () => {
			this.#watching = false;
			clearTimeout(this.#timer);
		};
	}
}

export const library = new Library();

// The id of a scan just saved, from its folder: its path in the library folder, base64url
// (library.py's make_id). Saved scans are always right in it, under an ASCII name.
export const savedId = (dir: string) =>
	btoa(dir.split('/').pop() ?? '')
		.replaceAll('+', '-')
		.replaceAll('/', '_')
		.replace(/=+$/, '');

export const KIND_LABEL: Record<ScanKindT, string> = {
	final: 'Final scan',
	merge: 'Merge',
	session: 'Session',
	cloud: 'Cloud file',
	saving: 'Saving…'
};

// When a scan was saved: as its report says (local time), or its folder's modified time.
export function when(s: ScanT) {
	if (s.saved) return s.saved.replace('T', ' ').slice(0, 16);
	if (!s.modified) return '';
	const d = new Date(s.modified * 1000);
	const p = (n: number) => String(n).padStart(2, '0');
	return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
