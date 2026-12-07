// The editor's side of a scan's Info: the form's unsaved changes (kept per scan while the editor
// is open, so another tab, the Publish page or the list and back loses nothing), saving them
// through the local server into the scan's folder, the photo made small enough, and putting the
// info online for a scan published already, without uploading its points again.
import { api, apiJson } from '#lib/api.ts';
import { cloud } from '#lib/cloud.svelte.ts';
import { saveAs } from '#lib/files.ts';
import { fileStore, firebase } from '#lib/firebase.ts';
import {
	emptyInfo,
	fmtCoords,
	sameCloud,
	sortTags,
	toCloud,
	typeOf,
	type EntranceT,
	type InfoT,
	type ShareT
} from '#lib/info.ts';
import type { CloudFileT, CloudScanT, InfoAnswerT, InfoStateT, ScanT } from '#lib/types/types.ts';

const PHOTO_SIZE = 1600; // pixels, the longer side at most
const IMMUTABLE = 'public, max-age=31536000, immutable';

export type PhotoT = { blob: Blob; url: string; name: string };

// A file in the form: one saved already, or one added (`file`, not yet saved).
export type DraftFileT = { name: string; size: number; file?: File };

// What the form begins from: the Info as saved, and the scan's name, cave and notes as they are.
export type InfoSourceT = InfoStateT & Pick<ScanT, 'name' | 'cave' | 'notes'>;

export type DraftT = {
	name: string;
	cave: string;
	notes: string;
	description: string;
	tags: string[];
	entrance: EntranceT | null;
	share: ShareT;
	photo: PhotoT | null | undefined; // undefined: as saved; null: taken away; or a new one
	files: DraftFileT[];
	coords: string; // the position as typed
	base: InfoSourceT; // what was saved when the draft began
};

const sameEntrance = (a: EntranceT | null, b: EntranceT | null) =>
	a === b || (a !== null && b !== null && a.lat === b.lat && a.lon === b.lon && a.alt === b.alt);

const sameFiles = (a: readonly DraftFileT[], b: readonly DraftFileT[]) =>
	a.length === b.length && a.every((f, i) => !f.file && f.name === b[i].name);

// The details as they'd be saved: trimmed.
const details = (d: DraftT) => ({
	name: d.name.trim(),
	cave: d.cave.trim(),
	notes: d.notes.trim()
});

// Which details were changed: only those are saved, so ones the save gave stay the save's.
function changedDetails(d: DraftT) {
	const now = details(d);
	const was = { name: d.base.name, cave: d.base.cave ?? '', notes: d.base.notes ?? '' };
	return Object.fromEntries(
		(['name', 'cave', 'notes'] as const).filter((k) => now[k] !== was[k]).map((k) => [k, now[k]])
	) as Partial<Record<'name' | 'cave' | 'notes', string>>;
}

// Whether what info.json holds (not the photo or the files) was changed.
function infoChanged(d: DraftT) {
	const s = d.base.info ?? emptyInfo();
	return (
		Object.keys(changedDetails(d)).length > 0 ||
		d.description.trim() !== s.description.trim() ||
		sortTags(d.tags).join() !== sortTags(s.tags).join() ||
		!sameEntrance(d.entrance, s.entrance) ||
		(d.entrance !== null && d.share !== s.entrance_online)
	);
}

export function isDirty(d: DraftT) {
	return d.photo !== undefined || !sameFiles(d.files, d.base.info_files) || infoChanged(d);
}

class Drafts {
	all = $state<Record<string, DraftT>>({});
	#guarding = false;

	// The scan's draft, begun from what's saved if there's none.
	get(id: string, from: InfoSourceT): DraftT {
		if (!this.all[id]) {
			const s = from.info ?? emptyInfo();
			this.all[id] = {
				name: from.name,
				cave: from.cave ?? '',
				notes: from.notes ?? '',
				description: s.description,
				tags: [...s.tags],
				entrance: s.entrance ? { ...s.entrance } : null,
				share: s.entrance_online,
				photo: undefined,
				files: from.info_files.map((f) => ({ name: f.name, size: f.size })),
				coords: s.entrance ? fmtCoords(s.entrance) : '',
				base: from
			};
			this.#guard();
		}
		return this.all[id];
	}

	dirty(id: string) {
		const d = this.all[id];
		return Boolean(d && isDirty(d));
	}

	// Begin again from what's saved (after saving it, or to undo the changes).
	reset(id: string, from: InfoSourceT) {
		const d = this.all[id];
		if (d?.photo) URL.revokeObjectURL(d.photo.url);
		delete this.all[id];
		return this.get(id, from);
	}

	// Saved into the scan's folder: files taken away, then those added, the photo, then the rest.
	// The caller then resets the draft from the answer: what the server says is saved.
	// `progress` hears which file is being saved.
	async save(id: string, d: DraftT, progress: (what: string) => void): Promise<InfoAnswerT> {
		const url = (name: string) => `library/${id}/info/files/${encodeURIComponent(name)}`;
		let state: InfoAnswerT | null = null;
		const kept = new Set(d.files.filter((f) => !f.file).map((f) => f.name));
		for (const f of d.base.info_files)
			if (!kept.has(f.name)) state = await apiJson(url(f.name), { method: 'DELETE' });
		for (const f of d.files)
			if (f.file) {
				progress(f.name);
				state = await apiJson(url(f.name), { method: 'PUT', blob: f.file });
			}
		progress('');
		if (d.photo === null) state = await apiJson(`library/${id}/info/photo`, { method: 'DELETE' });
		else if (d.photo)
			state = await apiJson(`library/${id}/info/photo`, { method: 'PUT', blob: d.photo.blob });
		if (infoChanged(d))
			state = await apiJson<InfoAnswerT>(`library/${id}/info`, {
				method: 'PUT',
				json: {
					...changedDetails(d),
					description: d.description.trim(),
					tags: sortTags(d.tags),
					entrance: d.entrance,
					entrance_online: d.share
				}
			});
		return state ?? apiJson<InfoAnswerT>(`library/${id}/info`);
	}

	// A reload or closing the tab would lose unsaved changes: the browser asks first.
	#guard() {
		if (this.#guarding) return;
		this.#guarding = true;
		addEventListener('beforeunload', (e) => {
			if (Object.keys(this.all).some((id) => this.dirty(id))) e.preventDefault();
		});
	}
}

export const drafts = new Drafts();

// A photo chosen for the entrance, at most PHOTO_SIZE across, as WebP (JPEG in a browser that
// can't make WebP). Drawing it again also leaves out its EXIF, such as where a phone took it.
export async function makePhoto(file: File): Promise<PhotoT> {
	let img: ImageBitmap;
	try {
		img = await createImageBitmap(file, { imageOrientation: 'from-image' });
	} catch {
		throw new Error(`${file.name} isn't a picture this browser can read.`);
	}
	const k = Math.min(1, PHOTO_SIZE / Math.max(img.width, img.height));
	const canvas = document.createElement('canvas');
	canvas.width = Math.max(1, Math.round(img.width * k));
	canvas.height = Math.max(1, Math.round(img.height * k));
	const ctx = canvas.getContext('2d')!;
	ctx.imageSmoothingQuality = 'high';
	ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
	img.close();
	const encode = (type: string, quality: number) =>
		new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, type, quality));
	let blob = await encode('image/webp', 0.82);
	if (blob?.type !== 'image/webp') blob = await encode('image/jpeg', 0.85);
	if (!blob) throw new Error('Couldn’t make the photo smaller.');
	const name = blob.type === 'image/webp' ? 'entrance.webp' : 'entrance.jpg';
	return { blob, url: URL.createObjectURL(blob), name };
}

// The local scan's photo, uploaded into one of the online scan's upload folders.
export async function uploadPhoto(scanId: string, folder: string, name: string) {
	const blob = await (await api(`library/${scanId}/info/photo`)).blob();
	const { storage, st } = await fileStore();
	const ref = st.ref(storage, `${folder}/${name}`);
	const contentType = blob.type || (name.endsWith('.webp') ? 'image/webp' : 'image/jpeg');
	await st.uploadBytes(ref, blob, { contentType, cacheControl: IMMUTABLE });
	const file: CloudFileT = {
		name,
		size: blob.size,
		contentType,
		path: ref.fullPath,
		url: await st.getDownloadURL(ref)
	};
	return file;
}

// One of the local scan's added files, uploaded into an upload folder's files/, saying how many
// of its bytes have gone. Saved under its own name when downloaded.
export async function uploadAttachment(
	scanId: string,
	folder: string,
	name: string,
	sent: (bytes: number) => void = () => {},
	started: (task: { cancel(): boolean }) => void = () => {}
): Promise<CloudFileT> {
	const blob = await (await api(`library/${scanId}/info/files/${encodeURIComponent(name)}`)).blob();
	const { storage, st } = await fileStore();
	const ref = st.ref(storage, `${folder}/files/${name}`);
	const contentType = typeOf(name);
	const task = st.uploadBytesResumable(ref, blob, {
		contentType,
		cacheControl: IMMUTABLE,
		contentDisposition: saveAs(name)
	});
	started(task);
	await new Promise<void>((resolve, reject) =>
		task.on('state_changed', (s) => sent(s.bytesTransferred), reject, resolve)
	);
	return {
		name,
		size: blob.size,
		contentType,
		path: ref.fullPath,
		url: await st.getDownloadURL(ref)
	};
}

// The online scan's files that are the same as the local ones (by name and size: they're
// uploaded as they are).
const sameAttachment = (a: { name: string; size: number }, b: { name: string; size: number }) =>
	a.name === b.name && a.size === b.size;

// Whether the online scan shows what's saved here (the photo and files compared by name and
// size: they're uploaded as they are).
export function onlineMatches(scan: CloudScanT, local: InfoSourceT) {
	const info = local.info ?? emptyInfo();
	const photo = info.photo
		? scan.files.entrance?.size === local.info_photo?.size
		: !scan.files.entrance;
	const online = scan.attachments ?? [];
	const files =
		online.length === local.info_files.length &&
		local.info_files.every((f) => online.some((o) => sameAttachment(o, f)));
	return (
		photo &&
		files &&
		scan.name === local.name &&
		(scan.cave ?? null) === (local.cave ?? null) &&
		(scan.notes ?? null) === (local.notes ?? null) &&
		sameCloud(scan.info, toCloud(info))
	);
}

// Put what's saved here online for a scan published already: its name, cave, notes, `info`, and
// the photo and files that changed (each new one in an upload folder of its own, so a link never
// gives a different file; the old ones are then deleted).
export async function updateOnline(
	scan: CloudScanT,
	scanId: string,
	local: InfoSourceT
): Promise<CloudScanT> {
	const { db, fs } = await firebase();
	const info = local.info ?? emptyInfo();
	const folder = `scans/${scan.id}/${Date.now().toString(36)}`;
	const old = scan.files.entrance ?? null;
	let photo = old;
	if (!info.photo) photo = null;
	else if (!old || old.size !== local.info_photo?.size)
		photo = await uploadPhoto(scanId, folder, info.photo);
	const before = scan.attachments ?? [];
	const attachments: CloudFileT[] = [];
	for (const f of local.info_files)
		attachments.push(
			before.find((o) => sameAttachment(o, f)) ?? (await uploadAttachment(scanId, folder, f.name))
		);
	const online = toCloud(info);
	const changes = {
		name: local.name,
		cave: local.cave ?? null,
		notes: local.notes ?? null,
		info: online,
		attachments
	};
	await fs.updateDoc(fs.doc(db, 'scans', scan.id), {
		...changes,
		'files.entrance': photo,
		updatedAt: fs.serverTimestamp()
	});
	const next: CloudScanT = { ...scan, ...changes, files: { ...scan.files, entrance: photo } };
	cloud.scans = cloud.scans.map((s) => (s.id === scan.id ? next : s));
	const kept = new Set([photo?.path, ...attachments.map((f) => f.path)]);
	const gone = [old, ...before].filter((f): f is CloudFileT => Boolean(f) && !kept.has(f!.path));
	if (gone.length) {
		const { storage, st } = await fileStore();
		await Promise.all(gone.map((f) => st.deleteObject(st.ref(storage, f.path)).catch(() => {})));
	}
	return next;
}
