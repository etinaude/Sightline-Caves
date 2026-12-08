// The editor's calls to map_merge.sh's local server. Every call carries the token the server put
// in the page. (The website has no local server: nothing there imports this.)

let token: string | undefined;

export function getToken(): string {
	token ??= document.querySelector<HTMLMetaElement>('meta[name=token]')?.content ?? '';
	return token;
}

export const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

type OptionsT = { method?: string; json?: unknown; blob?: Blob };

export async function api(
	path: string,
	{ method = 'GET', json, blob }: OptionsT = {}
): Promise<Response> {
	const headers: Record<string, string> = { 'X-Token': getToken() };
	let body: string | Blob | undefined;
	if (json !== undefined) {
		headers['Content-Type'] = 'application/json';
		body = JSON.stringify(json);
	} else if (blob) {
		headers['Content-Type'] = blob.type || 'application/octet-stream';
		body = blob;
	}
	let res: Response;
	try {
		res = await fetch(`/api/${path}`, { method, headers, body });
	} catch {
		throw new Error("Can't reach map_merge.sh. Is it still running in its terminal?");
	}
	if (!res.ok) {
		let msg = `${res.status} ${res.statusText}`;
		try {
			msg = (await res.json()).error || msg;
		} catch {
			// not JSON
		}
		throw new Error(msg);
	}
	return res;
}

export const apiJson = async <T>(path: string, options?: OptionsT): Promise<T> =>
	(await api(path, options)).json();

export const apiBuffer = async (path: string): Promise<ArrayBuffer> =>
	(await api(path)).arrayBuffer();

// A link the browser can follow by itself (a download, an image), so the token goes in the query.
export const tokenUrl = (path: string) =>
	`/api/${path}${path.includes('?') ? '&' : '?'}t=${encodeURIComponent(getToken())}`;

export const downloadUrl = (jobId: string, name: string) =>
	tokenUrl(`jobs/${jobId}/download/${name}`);

// Where markers' photos are (tools.svelte.ts PhotoStoreT): a job's, sent there as they're added
// and saved with the scan; or a saved scan's, only shown.
export const jobPhotos = (jobId: string) => ({
	url: (name: string) => tokenUrl(`jobs/${jobId}/photos/${name}`),
	add: async (photo: Blob) =>
		(await apiJson<{ name: string }>(`jobs/${jobId}/photos`, { method: 'POST', blob: photo })).name
});

export const scanPhotos = (scanId: string) => ({
	url: (name: string) => tokenUrl(`library/${scanId}/photos/${name}`)
});

// PUT a file with progress: XMLHttpRequest, because fetch can't report upload progress.
export function upload(path: string, file: File, label: string, onProgress: (f: number) => void) {
	const xhr = new XMLHttpRequest();
	const done = new Promise<void>((resolve, reject) => {
		xhr.open('PUT', `/api/${path}`);
		xhr.setRequestHeader('X-Token', getToken());
		xhr.setRequestHeader('X-Label', encodeURIComponent(label));
		xhr.upload.onprogress = (e) => {
			if (e.lengthComputable) onProgress(e.loaded / e.total);
		};
		xhr.onload = () => {
			if (xhr.status === 200) return resolve();
			let msg = xhr.statusText;
			try {
				msg = JSON.parse(xhr.responseText).error || msg;
			} catch {
				// not JSON
			}
			reject(new Error(msg));
		};
		xhr.onerror = () => reject(new Error('Upload failed: is map_merge.sh still running?'));
		xhr.onabort = () => reject(new Error('Removed'));
		xhr.send(file);
	});
	return { done, abort: () => xhr.abort() };
}
