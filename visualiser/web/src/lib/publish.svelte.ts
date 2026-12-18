// Publishing a scan from this computer to the online library. The local server prepares its two
// copies (publish.py: every point as LAZ, and a thinned copy for the viewer), then the browser
// uploads them to Storage, with the Info's photos and files and the markers' photos, and writes
// the scan's document last (named and described as its Info says), so a scan is never listed
// before all its files are there. A failed or cancelled upload can be retried: what was sent is
// kept. The picture is turned into WebP on the way, which is several times smaller than the PNG
// made. If asked, the raw recordings it was made from go last, each compressed by the server first
// (publish.py recording), one at a time so the cache never holds them all.
import { api, apiJson, message } from '#lib/api.ts';
import { disposition, saveAs, toThumb } from '#lib/files.ts';
import { cloud, removeUnused } from '#lib/cloud.svelte.ts';
import { fbMessage, fileStore, firebase } from '#lib/firebase.ts';
import { INFO_PHOTOS, toCloud } from '#lib/info.ts';
import { refreshShare } from '#lib/share.ts';
import { SPACING } from '#lib/spacing.ts';
import type {
	CloudFileT,
	CloudRecordingT,
	CloudScanT,
	ManifestT,
	PublishBuildT,
	PublishPartT,
	RecordingBuildT,
	RecordingT,
	ScanDetailT
} from '#lib/types/types.ts';
import {
	IMMUTABLE,
	uploadAttachment,
	uploadFolder,
	uploadMarkerPhoto,
	uploadPhoto,
	uploaded
} from '#lib/upload.ts';

// What the Publish page asks (the name, cave and notes are the Info tab's). recordings: the ids
// of the raw recordings to publish with it, none unless asked.
export type FormT = {
	labels: string[];
	public: boolean;
	recordings: string[];
};

// A recording's zstd size over its own, to say about how much it uploads before it's compressed:
// 0.49 on Mid-360S bags (2026-12-18).
export const PACKED = 0.5;
export const recordingSize = (r: Pick<RecordingT, 'files'>) =>
	r.files.reduce((n, f) => n + f.size, 0);

export type StageT = 'idle' | 'preparing' | 'ready' | 'uploading' | 'done' | 'failed';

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

// How a download is saved: every point and the small copy under the scan's name; the rest is
// only shown.
const downloadAs = (part: PublishPartT, scanName: string, fileName: string) =>
	part === 'raw' || part === 'small'
		? disposition(part === 'small' ? `${scanName} (small)` : scanName, fileName)
		: undefined;

// A file's md5 as Storage has it, for uploads from before documents kept md5s; null if it can't
// be read (gone, say), so it's uploaded again.
async function onlineMd5(f: CloudFileT) {
	const { storage, st } = await fileStore();
	try {
		return (await st.getMetadata(st.ref(storage, f.path))).md5Hash ?? null;
	} catch {
		return null;
	}
}

// The parts of a local scan's details a published scan keeps: only what the pages show, as plain
// values (Firestore takes no nested lists, such as each merged file's transform). The markers'
// photos are the files uploaded for them.
function facts(d: ScanDetailT, m: ManifestT, photo: (name: string) => CloudFileT | undefined) {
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
		markers: d.markers_list.slice(0, 2000).map((mk) => {
			const photos = (mk.photos ?? []).map(photo).filter((f): f is CloudFileT => Boolean(f));
			const marker = { name: mk.name, note: mk.note ?? '', p: mk.p.slice(0, 3) };
			return photos.length ? { ...marker, photos } : marker;
		}),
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
	compressing = $state<{ name: string; progress: number } | null>(null); // a raw recording
	error = $state<string | null>(null);
	published = $state<string | null>(null); // the online scan's id, once done
	slug = $state(''); // and its slug, for its address

	#run = 0; // which prepare() is current: the scan or spacing may change before it ends
	#task: { cancel(): boolean } | null = null;
	#compressing: string | null = null; // the recording being compressed, to cancel
	#cancelled = false;
	#target: { docId: string; folder: string } | null = null;
	// By part, an Info photo's key online (INFO_PHOTOS), `file:${name}:${size}`, a marker's
	// `photo:${name}`, or a recording's file's `rec:${id}/${name}`.
	#uploaded = new Map<string, CloudFileT>();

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

	// What of a scan published before can stay online: its copies that are the same as these
	// (by md5), and its Info's photos and files and markers' photos that are the same (by name and
	// size, as updateOnline). Keyed as #uploaded is. Empty for a new scan.
	async kept(
		detail: ScanDetailT,
		m: ManifestT,
		existing: CloudScanT | null
	): Promise<Map<string, CloudFileT>> {
		const kept = new Map<string, CloudFileT>();
		if (!existing) return kept;
		for (const part of ORDER) {
			const now = m.files[part];
			const old = existing.files[part];
			if (!now?.md5 || !old) continue;
			const md5 = old.md5 ?? (part === 'thumb' ? null : await onlineMd5(old));
			if (md5 === now.md5) kept.set(part, old);
		}
		for (const p of INFO_PHOTOS) {
			const old = existing.files[p.online];
			if (old && old.size === detail[p.local]?.size) kept.set(p.online, old);
		}
		const same = (a: { name: string; size: number }) => (o: CloudFileT) =>
			o.name === a.name && o.size === a.size;
		for (const a of detail.info_files) {
			const o = existing.attachments?.find(same(a));
			if (o) kept.set(`file:${a.name}:${a.size}`, o);
		}
		const photos = existing.markers.flatMap((mk) => mk.photos ?? []);
		for (const p of detail.marker_photos ?? []) {
			const o = photos.find(same(p));
			if (o) kept.set(`photo:${p.name}`, o);
		}
		return kept;
	}

	// Upload the prepared copies and write the document: a new online scan, or (existing) one
	// published before, for which only what changed is uploaded; the files it no longer uses are
	// then deleted.
	// local: the raw recordings on this computer, to send those of form.recordings not online yet.
	async publish(
		detail: ScanDetailT,
		form: FormT,
		existing: CloudScanT | null,
		local: RecordingT[] = []
	) {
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
				this.#target = { docId, folder: uploadFolder(docId) };
				this.#uploaded.clear();
			}
			const { folder } = this.#target;
			const kept = await this.kept(detail, m, existing);
			const file = (key: string) => this.#uploaded.get(key) ?? kept.get(key);
			const parts = ORDER.filter((p) => m.files[p] && !kept.has(p));
			const sizes = new Map(parts.map((p) => [p, this.#uploaded.get(p)?.size ?? m.files[p]!.size]));
			const sum = (ps: PublishPartT[]) => ps.reduce((n, p) => n + sizes.get(p)!, 0);
			// The Info's files and the markers' photos.
			const photos = detail.marker_photos ?? [];
			const added = [
				...detail.info_files.filter((a) => !kept.has(`file:${a.name}:${a.size}`)),
				...photos.filter((p) => !kept.has(`photo:${p.name}`))
			].reduce((n, f) => n + f.size, 0);
			// The raw recordings: each one online already stays as it is (a recording never
			// changes); the rest are sent, about PACKED of their size until compressed.
			const online = new Map((existing?.recordings ?? []).map((r) => [r.id, r]));
			const toSend = form.recordings.flatMap((id) => {
				const r = local.find((l) => l.id === id);
				return r && !online.has(id) ? [r] : [];
			});
			const packed = new Map(toSend.map((r) => [r.id, Math.round(recordingSize(r) * PACKED)]));
			const recBytes = () => [...packed.values()].reduce((n, b) => n + b, 0);
			this.total = sum(parts) + added + recBytes();
			for (const part of parts) {
				let f = m.files[part]!;
				const before = sum(parts.slice(0, parts.indexOf(part)));
				this.sent = before;
				if (this.#uploaded.has(part)) continue;
				this.#stopIfCancelled();
				this.current = f.name;
				let blob = await (
					await api(`library/${this.scanId}/publish/${f.name}?spacing=${this.spacing}`)
				).blob();
				const pic = part === 'thumb' ? await webp(blob) : null;
				if (pic) {
					f = { ...f, name: pic.name, size: pic.blob.size, contentType: pic.blob.type };
					blob = pic.blob;
					sizes.set(part, f.size);
					this.total = sum(parts) + added + recBytes();
				}
				const ref = st.ref(storage, `${folder}/${f.name}`);
				const task = st.uploadBytesResumable(ref, blob, {
					contentType: f.contentType,
					cacheControl: IMMUTABLE,
					contentDisposition: downloadAs(part, detail.name, f.name)
				});
				this.#task = task;
				await uploaded(task, (bytes) => (this.sent = before + bytes));
				this.#task = null;
				const url = await st.getDownloadURL(ref);
				this.#uploaded.set(part, { ...f, path: ref.fullPath, url });
			}
			// Copies kept from before download under the scan's name as it is now.
			if (existing && existing.name !== detail.name)
				for (const part of ['raw', 'small'] as const) {
					const k = kept.get(part);
					if (k)
						await st.updateMetadata(st.ref(storage, k.path), {
							contentDisposition: downloadAs(part, detail.name, k.name)
						});
				}
			// The Info's photos go with them.
			for (const p of INFO_PHOTOS) {
				const photo = detail[p.local] && detail.info?.[p.key];
				if (!photo || file(p.online)) continue;
				this.#stopIfCancelled();
				this.current = photo;
				this.#uploaded.set(p.online, await uploadPhoto(this.scanId, p.key, folder, photo));
			}
			// Then the Info's files and the markers' photos: each sent once (a retry skips those sent),
			// its progress counted on from the bytes before it (`at`).
			let before = sum(parts);
			const sendOnce = async (
				key: string,
				size: number,
				label: string,
				send: (at: number) => Promise<CloudFileT>
			) => {
				if (kept.has(key)) return;
				this.sent = before;
				if (!this.#uploaded.has(key)) {
					this.#stopIfCancelled();
					this.current = label;
					this.#uploaded.set(key, await send(before));
				}
				before += size;
			};
			for (const a of detail.info_files)
				await sendOnce(`file:${a.name}:${a.size}`, a.size, a.name, async (at) => {
					const up = await uploadAttachment(
						this.scanId,
						folder,
						a.name,
						(bytes) => (this.sent = at + bytes),
						(task) => (this.#task = task)
					);
					this.#task = null;
					return up;
				});
			for (const p of photos)
				await sendOnce(`photo:${p.name}`, p.size, `photos/${p.name}`, () =>
					uploadMarkerPhoto(this.scanId, folder, p.name)
				);
			const recordings: CloudRecordingT[] = [];
			for (const id of form.recordings) {
				const was = online.get(id);
				const r = toSend.find((l) => l.id === id);
				if (was) recordings.push(was);
				if (!r) continue; // online already, or no longer on this computer
				const made = await this.#compress(r);
				packed.set(
					r.id,
					made.reduce((n, f) => n + f.size, 0)
				);
				this.total = sum(parts) + added + recBytes();
				const files: CloudFileT[] = [];
				for (const f of made) {
					const key = `rec:${r.id}/${f.name}`;
					const at = before;
					this.sent = at;
					if (!this.#uploaded.has(key)) {
						this.#stopIfCancelled();
						this.current = `${r.name}/${f.name}`;
						const up = await this.#sendRecordingFile(r.id, f, folder, (b) => (this.sent = at + b));
						this.#uploaded.set(key, up);
					}
					files.push(this.#uploaded.get(key)!);
					before += f.size;
				}
				recordings.push({ id: r.id, name: r.name, duration_s: r.duration_s, files });
			}
			this.sent = this.total;
			this.current = '';
			const files = {
				...Object.fromEntries(
					[...ORDER, ...INFO_PHOTOS.map((p) => p.online)].map((p) => [p, file(p) ?? null])
				),
				// Still right if its picture is the same; else made again once the list is read.
				card: existing?.files.card ?? null
			} as CloudScanT['files'];
			const attachments = detail.info_files.map((a) => file(`file:${a.name}:${a.size}`)!);
			const data = {
				name: detail.name,
				slug: await cloud.newSlug(existing?.id ?? null, detail.name),
				cave: detail.cave ?? null,
				notes: detail.notes ?? null,
				labels: form.labels,
				public: form.public,
				...facts(detail, m, (name) => file(`photo:${name}`)),
				createdAt: existing?.createdAt ?? fs.serverTimestamp(),
				updatedAt: fs.serverTimestamp(),
				points: m.points,
				smallPoints: m.smallPoints,
				spacing: m.spacing,
				view: m.view,
				mesh: m.mesh,
				files,
				info: detail.info ? toCloud(detail.info) : undefined, // the Info tab's, as saved
				attachments,
				recordings,
				format: 1
			};
			await fs.setDoc(fs.doc(db, 'scans', docId), data);
			this.published = docId;
			this.slug = data.slug;
			this.stage = 'done';
			const used = [
				...Object.values(files),
				...attachments,
				...photos.map((p) => file(`photo:${p.name}`)),
				...recordings.flatMap((r) => r.files)
			];
			// Published already: a file that can't be deleted only takes space.
			await removeUnused(docId, new Set(used.flatMap((f) => (f ? [f.path] : [])))).catch(() => {});
			await refreshShare({ id: docId, name: data.name, cave: data.cave, files });
			this.#target = null;
			this.#uploaded.clear();
			cloud.refresh();
		} catch (err) {
			this.#task = null;
			this.compressing = null;
			this.stage = 'failed';
			this.error = this.#cancelled
				? 'Cancelled: Publish again carries on where it stopped.'
				: fbMessage(err);
		}
	}

	// The online scan was deleted: what was done for it is no more.
	unpublished(docId: string) {
		if (this.#target?.docId === docId) this.#forget();
		if (this.published === docId) {
			this.published = null;
			if (this.stage === 'done') this.stage = this.manifest ? 'ready' : 'idle';
		}
	}

	cancelUpload() {
		this.#cancelled = true;
		this.#task?.cancel();
		const id = this.#compressing;
		if (id) api(`recordings/${id}/cancel`, { method: 'POST' }).catch(() => {});
	}

	// A raw recording compressed by the server (or found compressed): its files to upload.
	async #compress(r: RecordingT) {
		this.#stopIfCancelled();
		this.#compressing = r.id;
		this.compressing = { name: r.name, progress: 0 };
		try {
			let b = await apiJson<RecordingBuildT>(`recordings/${r.id}`, { method: 'POST' });
			while (b.state === 'queued' || b.state === 'running') {
				this.compressing = { name: r.name, progress: b.progress ?? 0 };
				await sleep(500);
				this.#stopIfCancelled();
				b = await apiJson<RecordingBuildT>(`recordings/${r.id}`);
			}
			this.#stopIfCancelled();
			if (b.state !== 'done' || !b.manifest)
				throw new Error(b.error || `Couldn't compress the recording ${r.name}`);
			return b.manifest.files;
		} finally {
			this.#compressing = null;
			this.compressing = null;
		}
	}

	// One of a compressed recording's files, into the upload folder's raw/<id>/.
	async #sendRecordingFile(
		id: string,
		f: { name: string; size: number; contentType: string },
		folder: string,
		sent: (bytes: number) => void
	): Promise<CloudFileT> {
		const blob = await (await api(`recordings/${id}/${f.name}`)).blob();
		const { storage, st } = await fileStore();
		const ref = st.ref(storage, `${folder}/raw/${id}/${f.name}`);
		const task = st.uploadBytesResumable(ref, blob, {
			contentType: f.contentType,
			cacheControl: IMMUTABLE,
			contentDisposition: saveAs(f.name)
		});
		this.#task = task;
		await uploaded(task, sent);
		this.#task = null;
		return { ...f, size: blob.size, path: ref.fullPath, url: await st.getDownloadURL(ref) };
	}

	#stopIfCancelled() {
		if (this.#cancelled) throw new Error('Cancelled');
	}

	#forget() {
		this.#target = null;
		this.#uploaded.clear();
		this.published = null;
	}
}

export const publisher = new Publisher();
