// The editor's side of a scan's Info: the form's unsaved changes (kept per scan while the editor
// is open, so another tab, the Publish page or the list and back loses nothing), saving them
// through the local server into the scan's folder, the photo made small enough, and putting the
// info online for a scan published already, without uploading its points again.
import { api, apiJson } from '#lib/api.ts';
import { cloud } from '#lib/cloud.svelte.ts';
import { fileStore, firebase } from '#lib/firebase.ts';
import {
	emptyInfo,
	fmtCoords,
	sameCloud,
	sortTags,
	toCloud,
	type EntranceT,
	type InfoT,
	type ShareT
} from '#lib/info.ts';
import type { CloudFileT, CloudScanT, InfoStateT } from '#lib/types/types.ts';

const PHOTO_SIZE = 1600; // pixels, the longer side at most
const IMMUTABLE = 'public, max-age=31536000, immutable';

export type PhotoT = { blob: Blob; url: string; name: string };

export type DraftT = {
	description: string;
	tags: string[];
	entrance: EntranceT | null;
	share: ShareT;
	photo: PhotoT | null | undefined; // undefined: as saved; null: taken away; or a new one
	coords: string; // the position as typed
	base: InfoT; // what was saved when the draft began
};

const sameEntrance = (a: EntranceT | null, b: EntranceT | null) =>
	a === b || (a !== null && b !== null && a.lat === b.lat && a.lon === b.lon && a.alt === b.alt);

export function isDirty(d: DraftT, saved: InfoT | null) {
	const s = saved ?? emptyInfo();
	return (
		d.photo !== undefined ||
		d.description.trim() !== s.description.trim() ||
		sortTags(d.tags).join() !== sortTags(s.tags).join() ||
		!sameEntrance(d.entrance, s.entrance) ||
		(d.entrance !== null && d.share !== s.entrance_online)
	);
}

class Drafts {
	all = $state<Record<string, DraftT>>({});
	#guarding = false;

	// The scan's draft, begun from what's saved if there's none.
	get(id: string, saved: InfoT | null): DraftT {
		if (!this.all[id]) {
			const s = saved ?? emptyInfo();
			this.all[id] = {
				description: s.description,
				tags: [...s.tags],
				entrance: s.entrance ? { ...s.entrance } : null,
				share: s.entrance_online,
				photo: undefined,
				coords: s.entrance ? fmtCoords(s.entrance) : '',
				base: s
			};
			this.#guard();
		}
		return this.all[id];
	}

	dirty(id: string) {
		const d = this.all[id];
		return Boolean(d && isDirty(d, d.base));
	}

	// Begin again from what's saved (after saving it, or to undo the changes).
	reset(id: string, saved: InfoT | null) {
		const d = this.all[id];
		if (d?.photo) URL.revokeObjectURL(d.photo.url);
		delete this.all[id];
		return this.get(id, saved);
	}

	// Saved into the scan's folder: the photo first, then the rest. The caller then resets the
	// draft from what the server says was saved.
	async save(id: string, d: DraftT): Promise<InfoStateT> {
		if (d.photo === null) await api(`library/${id}/info/photo`, { method: 'DELETE' });
		else if (d.photo) await api(`library/${id}/info/photo`, { method: 'PUT', blob: d.photo.blob });
		const state = await apiJson<InfoStateT>(`library/${id}/info`, {
			method: 'PUT',
			json: {
				description: d.description.trim(),
				tags: sortTags(d.tags),
				entrance: d.entrance,
				entrance_online: d.share
			}
		});
		return state;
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

// Whether the online scan shows what's saved here (the photo compared by its size: it's
// uploaded as it is).
export function onlineMatches(scan: CloudScanT, local: InfoStateT) {
	const info = local.info ?? emptyInfo();
	const photo = info.photo
		? scan.files.entrance?.size === local.info_photo?.size
		: !scan.files.entrance;
	return photo && sameCloud(scan.info, toCloud(info));
}

// Put what's saved here online for a scan published already: its `info`, and the photo when it
// changed (a new file in an upload folder of its own, so a link never gives a different photo;
// the old one is then deleted).
export async function updateOnline(
	scan: CloudScanT,
	scanId: string,
	local: InfoStateT
): Promise<CloudScanT> {
	const { db, fs } = await firebase();
	const info = local.info ?? emptyInfo();
	const old = scan.files.entrance ?? null;
	let file = old;
	if (!info.photo) file = null;
	else if (!old || old.size !== local.info_photo?.size)
		file = await uploadPhoto(scanId, `scans/${scan.id}/${Date.now().toString(36)}`, info.photo);
	const online = toCloud(info);
	await fs.updateDoc(fs.doc(db, 'scans', scan.id), {
		info: online,
		'files.entrance': file,
		updatedAt: fs.serverTimestamp()
	});
	const next: CloudScanT = { ...scan, info: online, files: { ...scan.files, entrance: file } };
	cloud.scans = cloud.scans.map((s) => (s.id === scan.id ? next : s));
	if (old && old.path !== file?.path) {
		const { storage, st } = await fileStore();
		await st.deleteObject(st.ref(storage, old.path)).catch(() => {});
	}
	return next;
}
