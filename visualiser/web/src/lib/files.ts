// Dropped files and folders, and small formatting helpers.

export const EXTENSIONS = ['.pcd', '.ply', '.xyz', '.xyzn', '.xyzrgb', '.pts'];

export const extOf = (name: string) => (name.match(/\.[^./]+$/) || [''])[0].toLowerCase();
export const isCloud = (name: string) => EXTENSIONS.includes(extOf(name));

export const newId = () =>
	crypto.randomUUID ? crypto.randomUUID().slice(0, 13) : Math.random().toString(36).slice(2, 12);

// A cloud's path file (where the scanner went): map.pcd's is map.path.csv.
export const PATH_SUFFIX = '.path.csv';
const isPath = (name: string) => name.toLowerCase().endsWith(PATH_SUFFIX);

export type FoundT = { file: File; label: string; inFolder?: boolean; path?: File };

// Files from a drop, including the contents of dropped folders (only point clouds, and for a pair
// like merged.pcd + merged.ply in one folder, only the PCD). A cloud's path file, dropped with it
// or in its folder, goes with it.
export function filesFromDrop(dt: DataTransfer): Promise<FoundT[]> {
	// Entries must be taken before the first await: the drop data is gone after that.
	const entries = [...dt.items]
		.filter((i) => i.kind === 'file')
		.map((i) => (i.webkitGetAsEntry ? i.webkitGetAsEntry() : null));
	if (!entries.length || entries.some((e) => !e)) {
		return Promise.resolve(withPaths([...dt.files].map((file) => ({ file, label: file.name }))));
	}
	return (async () => {
		const found: FoundT[] = [];
		for (const entry of entries as FileSystemEntry[]) await walk(entry, found, false);
		const stems = new Set(
			found.filter((f) => extOf(f.label) === '.pcd').map((f) => f.label.slice(0, -4))
		);
		return withPaths(
			found.filter(
				(f) => !(f.inFolder && extOf(f.label) === '.ply' && stems.has(f.label.slice(0, -4)))
			)
		);
	})();
}

// Path files given to the cloud of the same name beside them, and left out of the list. One with
// no cloud is skipped in a folder (as other files there are), or else refused like any file that
// isn't a cloud.
export function withPaths(found: FoundT[]): FoundT[] {
	const stem = (label: string) => label.slice(0, label.length - extOf(label).length);
	const clouds = new Map(found.filter((f) => isCloud(f.label)).map((f) => [stem(f.label), f]));
	const out: FoundT[] = [];
	for (const f of found) {
		if (!isPath(f.label)) {
			out.push(f);
			continue;
		}
		const cloud = clouds.get(f.label.slice(0, f.label.length - PATH_SUFFIX.length));
		if (cloud) cloud.path = f.file;
		else if (!f.inFolder) out.push(f);
	}
	return out;
}

async function walk(entry: FileSystemEntry, found: FoundT[], inFolder: boolean) {
	if (entry.isFile) {
		if (inFolder && !isCloud(entry.name) && !isPath(entry.name)) return;
		const file = await new Promise<File>((res, rej) =>
			(entry as FileSystemFileEntry).file(res, rej)
		);
		found.push({ file, label: entry.fullPath.replace(/^\/+/, ''), inFolder });
	} else if (entry.isDirectory) {
		const reader = (entry as FileSystemDirectoryEntry).createReader();
		const children: FileSystemEntry[] = [];
		for (;;) {
			const batch = await new Promise<FileSystemEntry[]>((res, rej) =>
				reader.readEntries(res, rej)
			);
			if (!batch.length) break;
			children.push(...batch);
		}
		children.sort((a, b) => a.name.localeCompare(b.name));
		for (const child of children) await walk(child, found, true);
	}
}

export function fmtSize(n: number) {
	if (n >= 1e9) return `${(n / 1e9).toFixed(1)} GB`;
	if (n >= 1e6) return `${(n / 1e6).toFixed(1)} MB`;
	return `${Math.max(1, Math.round(n / 1e3))} kB`;
}

export function defaultName() {
	const d = new Date();
	const p = (n: number) => String(n).padStart(2, '0');
	return (
		`final_${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}_` +
		`${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`
	);
}

// The name a download is saved under: the scan's name, with the file's extension.
export const disposition = (name: string, file: string) =>
	saveAs(`${name}${file.slice(file.indexOf('.'))}`);

// A download saved under this name: ASCII for old browsers, exact for others.
export function saveAs(full: string) {
	const ascii = full.replace(/[^A-Za-z0-9 ._()-]/g, '_');
	return `attachment; filename="${ascii}"; filename*=UTF-8''${encodeURIComponent(full)}`;
}

const PHOTO_SIZE = 1600; // pixels, the longer side of a photo at most

// A photo (of the entrance, or for a marker) at most PHOTO_SIZE across, as WebP (JPEG in a
// browser that can't make WebP). Drawing it again also leaves out its EXIF, such as where a phone
// took it.
export async function smallPhoto(file: File): Promise<Blob> {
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
	return blob;
}

// A scan's picture for the lists, as WebP (several times smaller than PNG, so a page of scans
// loads quickly), or PNG in a browser that can't make WebP. With its file name.
export function toThumb(canvas: HTMLCanvasElement): Promise<{ blob: Blob; name: string }> {
	return new Promise((resolve, reject) =>
		canvas.toBlob(
			(b) => {
				if (!b) return reject(new Error('Couldn’t make the picture.'));
				resolve({ blob: b, name: b.type === 'image/webp' ? 'thumb.webp' : 'thumb.png' });
			},
			'image/webp',
			0.82
		)
	);
}
