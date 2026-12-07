// Dropped files and folders, and small formatting helpers.

export const EXTENSIONS = ['.pcd', '.ply', '.xyz', '.xyzn', '.xyzrgb', '.pts'];

export const extOf = (name: string) => (name.match(/\.[^./]+$/) || [''])[0].toLowerCase();
export const isCloud = (name: string) => EXTENSIONS.includes(extOf(name));

export const newId = () =>
	crypto.randomUUID ? crypto.randomUUID().slice(0, 13) : Math.random().toString(36).slice(2, 12);

export type FoundT = { file: File; label: string; inFolder?: boolean };

// Files from a drop, including the contents of dropped folders (only point clouds, and for a pair
// like merged.pcd + merged.ply in one folder, only the PCD).
export function filesFromDrop(dt: DataTransfer): Promise<FoundT[]> {
	// Entries must be taken before the first await: the drop data is gone after that.
	const entries = [...dt.items]
		.filter((i) => i.kind === 'file')
		.map((i) => (i.webkitGetAsEntry ? i.webkitGetAsEntry() : null));
	if (!entries.length || entries.some((e) => !e)) {
		return Promise.resolve([...dt.files].map((file) => ({ file, label: file.name })));
	}
	return (async () => {
		const found: FoundT[] = [];
		for (const entry of entries as FileSystemEntry[]) await walk(entry, found, false);
		const stems = new Set(
			found.filter((f) => extOf(f.label) === '.pcd').map((f) => f.label.slice(0, -4))
		);
		return found.filter(
			(f) => !(f.inFolder && extOf(f.label) === '.ply' && stems.has(f.label.slice(0, -4)))
		);
	})();
}

async function walk(entry: FileSystemEntry, found: FoundT[], inFolder: boolean) {
	if (entry.isFile) {
		if (inFolder && !isCloud(entry.name)) return;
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
