// Publishing a scan from this computer to the online library. The local server prepares its two
// copies (publish.py: every point as LAZ, and a thinned copy for the viewer), then the browser
// uploads them to Storage and writes the scan's document last, so a scan is never listed before
// all its files are there. A failed or cancelled upload can be retried: what was sent is kept.
// The picture is turned into WebP on the way, which is several times smaller than the PNG made.
import { api, apiJson, message } from '#lib/api.ts';
import { disposition, toThumb } from '#lib/files.ts';
import { cloud, removeOtherUploads } from '#lib/cloud.svelte.ts';
import { fbMessage, fileStore, firebase } from '#lib/firebase.ts';
import { toCloud } from '#lib/info.ts';
import { uploadPhoto } from '#lib/info.svelte.ts';
import type {
	CloudFileT,
	CloudScanT,
	ManifestT,
	PublishBuildT,
	PublishPartT,
	ScanDetailT
} from '#lib/types/types.ts';

export type FormT = {
	name: string;
	cave: string;
	notes: string;
	labels: string[];
	public: boolean;
};

export type StageT = 'idle' | 'preparing' | 'ready' | 'uploading' | 'done' | 'failed';

// The small copy's point spacings offered (cm), and the default: as publish.py's.
export const SPACINGS = [2, 3, 5, 8, 10];
export const SPACING = 5;

// Small files first, so most of the work left is the one big file.
const ORDER: PublishPartT[] = ['thumb', 'view', 'mesh', 'small', 'raw'];
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

// The prepared PNG picture as WebP, or null to send the PNG as it is (it can't be converted).
async function webp(png: Blob) {
	try {
		const img = await createImageBitmap(png);
		const canvas = document.createElement('canvas');
		canvas.width = img.width;
		canvas.height = img.height;
		canvas.getContext('2d')!.drawImage(img, 0, 0);
		img.close();
		const pic = await toThumb(canvas);
		return pic.blob.type === 'image/webp' ? pic : null;
	} catch {
		return null;
	}
}

// The parts of a local scan's details a published scan keeps: only what the pages show, as plain
// values (Firestore takes no nested lists, such as each merged file's transform).
function facts(d: ScanDetailT, m: ManifestT) {
	const report = d.report;
	const merge = d.kind === 'final' ? (report?.merge ?? null) : report;
	const walls = report?.walls;
	return {
		savedAt: d.saved,
		levelled: d.levelled,
		// The walls as published: simplified for the browser, so fewer triangles than saved.
		walls: walls
			? { triangles: m.mesh?.triangles ?? walls.triangles, spacing_m: walls.spacing_m }
			: null,
		trims: report?.trims?.length ?? 0,
		markers: d.markers_list
			.slice(0, 2000)
			.map((mk) => ({ name: mk.name, note: mk.note ?? '', p: mk.p.slice(0, 3) })),
		merge: merge?.files
			? {
					points: merge.points ?? 0,
					files: merge.files.map((f) => ({
						label: f.label,
						index: f.index,
						points_used: f.points_used,
						fit: f.fit
							? { overlap: f.fit.overlap, agreement: f.fit.agreement, rms_m: f.fit.rms_m }
							: null
					}))
				}
			: null,
		source: { folder: d.folder, kind: d.kind, key: d.key }
	};
}

class Publisher {
	scanId = $state(''); // the local scan's library id
	// The point spacing asked for (cm), which names the copies on the server: the manifest's is the
	// one used, coarser if this one kept too many points.
	spacing = $state(SPACING);
	stage = $state<StageT>('idle');
	build = $state.raw<PublishBuildT | null>(null);
	sent = $state(0);
	total = $state(0);
	current = $state(''); // the file being uploaded
	error = $state<string | null>(null);
	published = $state<string | null>(null); // the online scan's id, once done

	#run = 0; // which prepare() is current: the scan or spacing may change before it ends
	#task: { cancel(): boolean } | null = null;
	#cancelled = false;
	#target: { docId: string; folder: string } | null = null;
	#uploaded = new Map<PublishPartT | 'entrance', CloudFileT>();

	get manifest(): ManifestT | null {
		return this.build?.manifest ?? null;
	}

	// Make the copies (or find them made) for a scan at a point spacing.
	async prepare(scanId: string, spacing: number) {
		const run = ++this.#run;
		const current = () => run === this.#run;
		if (scanId !== this.scanId || spacing !== this.spacing) this.#forget(); // other files
		this.scanId = scanId;
		this.spacing = spacing;
		this.stage = 'preparing';
		this.error = null;
		this.build = null;
		try {
			let b = await apiJson<PublishBuildT>(`library/${scanId}/publish`, {
				method: 'POST',
				json: { spacing }
			});
			while (current() && (b.state === 'queued' || b.state === 'running')) {
				this.build = b;
				await sleep(500);
				if (current())
					b = await apiJson<PublishBuildT>(`library/${scanId}/publish?spacing=${spacing}`);
			}
			if (!current()) return;
			this.build = b;
			if (b.state === 'done' && b.manifest) this.stage = 'ready';
			else {
				this.stage = 'failed';
				this.error = b.error || (b.state === 'cancelled' ? 'Cancelled' : "Couldn't prepare it");
			}
		} catch (err) {
			if (!current()) return;
			this.stage = 'failed';
			this.error = message(err);
		}
	}

	async cancelPrepare() {
		this.#run++;
		await api(`library/${this.scanId}/publish/cancel?spacing=${this.spacing}`, {
			method: 'POST'
		}).catch(() => {});
		this.stage = 'idle';
	}

	// Upload the prepared copies and write the document: a new online scan, or (existing) new
	// files for one published before, whose old files are then deleted.
	async publish(detail: ScanDetailT, form: FormT, existing: CloudScanT | null) {
		const m = this.manifest;
		if (!m) return;
		this.stage = 'uploading';
		this.error = null;
		this.#cancelled = false;
		try {
			const { db, fs } = await firebase();
			const { storage, st } = await fileStore();
			const docId = existing?.id ?? this.#target?.docId ?? fs.doc(fs.collection(db, 'scans')).id;
			if (this.#target?.docId !== docId) {
				this.#target = { docId, folder: `scans/${docId}/${Date.now().toString(36)}` };
				this.#uploaded.clear();
			}
			const { folder } = this.#target;
			const parts = ORDER.filter((p) => m.files[p]);
			const sizes = new Map(parts.map((p) => [p, this.#uploaded.get(p)?.size ?? m.files[p]!.size]));
			const sum = (ps: PublishPartT[]) => ps.reduce((n, p) => n + sizes.get(p)!, 0);
			this.total = sum(parts);
			for (const part of parts) {
				let f = m.files[part]!;
				const before = sum(parts.slice(0, parts.indexOf(part)));
				this.sent = before;
				if (this.#uploaded.has(part)) continue;
				if (this.#cancelled) throw new Error('Cancelled');
				this.current = f.name;
				let blob = await (
					await api(`library/${this.scanId}/publish/${f.name}?spacing=${this.spacing}`)
				).blob();
				const pic = part === 'thumb' ? await webp(blob) : null;
				if (pic) {
					f = { ...f, name: pic.name, size: pic.blob.size, contentType: pic.blob.type };
					blob = pic.blob;
					sizes.set(part, f.size);
					this.total = sum(parts);
				}
				const ref = st.ref(storage, `${folder}/${f.name}`);
				const task = st.uploadBytesResumable(ref, blob, {
					contentType: f.contentType,
					cacheControl: 'public, max-age=31536000, immutable',
					contentDisposition:
						part === 'raw' || part === 'small'
							? disposition(part === 'small' ? `${form.name} (small)` : form.name, f.name)
							: undefined
				});
				this.#task = task;
				await new Promise<void>((resolve, reject) =>
					task.on(
						'state_changed',
						(s) => (this.sent = before + s.bytesTransferred),
						reject,
						resolve
					)
				);
				this.#task = null;
				const url = await st.getDownloadURL(ref);
				this.#uploaded.set(part, { ...f, path: ref.fullPath, url });
			}
			// The Info tab's photo of the entrance goes with them.
			const photo = detail.info_photo && detail.info?.photo;
			if (photo && !this.#uploaded.has('entrance')) {
				this.current = photo;
				this.#uploaded.set('entrance', await uploadPhoto(this.scanId, folder, photo));
			}
			this.sent = this.total;
			this.current = '';
			const files = Object.fromEntries(
				[...ORDER, 'entrance' as const].map((p) => [p, this.#uploaded.get(p) ?? null])
			) as CloudScanT['files'];
			const data = {
				name: form.name.trim(),
				cave: form.cave.trim() || null,
				notes: form.notes.trim() || null,
				labels: form.labels,
				public: form.public,
				...facts(detail, m),
				createdAt: existing?.createdAt ?? fs.serverTimestamp(),
				updatedAt: fs.serverTimestamp(),
				points: m.points,
				smallPoints: m.smallPoints,
				spacing: m.spacing,
				view: m.view,
				mesh: m.mesh,
				files,
				info: detail.info ? toCloud(detail.info) : undefined, // the Info tab's, as saved
				format: 1
			};
			await fs.setDoc(fs.doc(db, 'scans', docId), data);
			this.published = docId;
			this.stage = 'done';
			// Every other upload of this scan goes: the files replaced (never mixed with the new,
			// being in another folder), a full copy replaced on its own, and any upload left half
			// done before.
			await removeOtherUploads(docId, folder).catch(() => {});
			this.#target = null;
			this.#uploaded.clear();
			cloud.refresh();
		} catch (err) {
			this.#task = null;
			this.stage = 'failed';
			this.error = this.#cancelled
				? 'Cancelled: Publish again carries on where it stopped.'
				: fbMessage(err);
		}
	}

	cancelUpload() {
		this.#cancelled = true;
		this.#task?.cancel();
	}

	#forget() {
		this.#target = null;
		this.#uploaded.clear();
		this.published = null;
	}
}

export const publisher = new Publisher();
