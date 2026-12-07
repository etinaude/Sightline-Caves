// The online library: the published scans (Firestore documents scans/{id}, files in Storage).
// Everyone sees the public ones; the owner sees all of them and can change or delete them. Kept
// here rather than in a page, so coming back to the list doesn't wait for it again.
import { account } from '#lib/account.svelte.ts';
import { fbMessage, fileStore, firebase } from '#lib/firebase.ts';
import { tagWords } from '#lib/info.ts';
import type { SortT } from '#lib/library.svelte.ts';
import type { CloudScanT } from '#lib/types/types.ts';

// The fields the owner edits on a published scan.
export type EditT = Partial<Pick<CloudScanT, 'name' | 'cave' | 'notes' | 'labels' | 'public'>>;

const NO_CAVE = 'No cave set';

type TimestampLikeT = { toDate(): Date } | null | undefined;

// A document as the page uses it: its id, and timestamps as Dates.
export function fromDoc(id: string, data: Record<string, unknown>): CloudScanT {
	const date = (t: unknown) => (t as TimestampLikeT)?.toDate?.() ?? null;
	return {
		...(data as Omit<CloudScanT, 'id' | 'createdAt' | 'updatedAt'>),
		id,
		createdAt: date(data.createdAt),
		updatedAt: date(data.updatedAt)
	};
}

class Cloud {
	scans = $state.raw<CloudScanT[]>([]);
	loaded = $state(false);
	error = $state<string | null>(null);
	asOwner = false; // whether the list was read as the owner (with the hidden scans)

	async refresh() {
		try {
			const { db, fs } = await firebase();
			const owner = account.owner;
			const all = fs.collection(db, 'scans');
			// Rules aren't filters: visitors must ask only for public scans, or be refused.
			const q = owner ? all : fs.query(all, fs.where('public', '==', true));
			const snap = await fs.getDocs(q);
			this.scans = snap.docs.map((d) => fromDoc(d.id, d.data()));
			this.asOwner = owner;
			this.error = null;
		} catch (err) {
			this.error = fbMessage(err);
		} finally {
			this.loaded = true;
		}
	}

	async get(id: string): Promise<CloudScanT | null> {
		const { db, fs } = await firebase();
		const snap = await fs.getDoc(fs.doc(db, 'scans', id));
		return snap.exists() ? fromDoc(snap.id, snap.data()) : null;
	}

	// Searched and sorted as the Scans page asks, grouped by cave.
	groups(search: string, sort: SortT): { title: string; scans: CloudScanT[] }[] {
		const words = search.toLowerCase().split(/\s+/).filter(Boolean);
		const time = (s: CloudScanT) =>
			(s.savedAt ? Date.parse(s.savedAt) : s.createdAt?.getTime()) || 0;
		const by: Record<SortT, (a: CloudScanT, b: CloudScanT) => number> = {
			newest: (a, b) => time(b) - time(a),
			oldest: (a, b) => time(a) - time(b),
			name: (a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }),
			size: (a, b) => (b.files.raw?.size ?? 0) - (a.files.raw?.size ?? 0),
			points: (a, b) => b.points - a.points
		};
		const groups = new Map<string, CloudScanT[]>();
		for (const s of this.scans
			.filter((s) => {
				const text = [s.name, s.cave, s.notes, ...s.labels, ...tagWords(s.info?.tags)]
					.join(' ')
					.toLowerCase();
				return words.every((w) => text.includes(w));
			})
			.sort(by[sort])) {
			const title = s.cave || NO_CAVE;
			groups.set(title, [...(groups.get(title) ?? []), s]);
		}
		return [...groups]
			.map(([title, scans]) => ({ title, scans }))
			.sort(
				(a, b) => +(a.title === NO_CAVE) - +(b.title === NO_CAVE) || a.title.localeCompare(b.title)
			);
	}

	// The scan published from a local one (matched by its folder in the library), if any.
	fromSource(folder: string): CloudScanT | undefined {
		return this.scans.find((s) => s.source?.folder === folder);
	}

	async update(id: string, edit: EditT) {
		const { db, fs } = await firebase();
		await fs.updateDoc(fs.doc(db, 'scans', id), { ...edit, updatedAt: fs.serverTimestamp() });
		this.scans = this.scans.map((s) => (s.id === id ? { ...s, ...edit } : s));
	}

	// The document first, so nobody is shown a scan whose files are going; then every file under
	// scans/{id}/ (from every upload, should an earlier one have been left behind).
	async remove(id: string) {
		const { db, fs } = await firebase();
		await fs.deleteDoc(fs.doc(db, 'scans', id));
		this.scans = this.scans.filter((s) => s.id !== id);
		await removeFiles(`scans/${id}`);
	}
}

// Delete every file under a Storage folder, however deep.
export async function removeFiles(folder: string) {
	const { storage, st } = await fileStore();
	const walk = async (ref: ReturnType<typeof st.ref>) => {
		const list = await st.listAll(ref);
		await Promise.all(list.items.map((item) => st.deleteObject(item)));
		for (const sub of list.prefixes) await walk(sub);
	};
	await walk(st.ref(storage, folder));
}

// Delete every upload folder of a scan but the one its document now points at.
export async function removeOtherUploads(scanId: string, keep: string) {
	const { storage, st } = await fileStore();
	const list = await st.listAll(st.ref(storage, `scans/${scanId}`));
	for (const folder of list.prefixes)
		if (folder.fullPath !== keep) await removeFiles(folder.fullPath);
}

export const cloud = new Cloud();

// Fetch a file by its link, gunzipping a .gz one (the view's points and walls are stored gzipped),
// saying how many bytes have come so far.
export async function fetchFile(
	url: string,
	gzipped: boolean,
	onProgress?: (bytes: number) => void
): Promise<ArrayBuffer> {
	let res: Response;
	try {
		res = await fetch(url);
	} catch {
		throw new Error("Can't download the scan's files: are you online?");
	}
	if (!res.ok) throw new Error(`Couldn't download the scan's files (${res.status})`);
	if (!res.body) return res.arrayBuffer();
	let body: ReadableStream<Uint8Array> = res.body;
	if (onProgress) {
		let bytes = 0;
		body = body.pipeThrough(
			new TransformStream<Uint8Array, Uint8Array>({
				transform(chunk, out) {
					onProgress((bytes += chunk.byteLength));
					out.enqueue(chunk);
				}
			})
		);
	}
	// (TypeScript's DOM types don't yet see a DecompressionStream as bytes in, bytes out.)
	if (gzipped)
		body = body.pipeThrough(
			new DecompressionStream('gzip') as unknown as TransformStream<Uint8Array, Uint8Array>
		);
	return new Response(body).arrayBuffer();
}

// "1.2 M points", "48,000 points".
export const pointsText = (n: number) =>
	n >= 1e6 ? `${(n / 1e6).toFixed(1)} M points` : `${n.toLocaleString()} points`;
