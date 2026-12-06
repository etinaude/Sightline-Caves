// Calls to map_merge.sh's local server. Every call carries the token the server put in the page.

let token: string | undefined;

export function getToken(): string {
	token ??= document.querySelector<HTMLMetaElement>('meta[name=token]')?.content ?? '';
	return token;
}

// Served by map_merge.sh (which puts its token in the page), rather than by the website: only
// then are there scans on this computer, merging and publishing.
export const isLocal = () => !['', '__TOKEN__'].includes(getToken());

export const message = (err: unknown) => (err instanceof Error ? err.message : String(err));

type OptionsT = { method?: string; json?: unknown };

export async function api(
	path: string,
	{ method = 'GET', json }: OptionsT = {}
): Promise<Response> {
	const headers: Record<string, string> = { 'X-Token': getToken() };
	let body: string | undefined;
	if (json !== undefined) {
		headers['Content-Type'] = 'application/json';
		body = JSON.stringify(json);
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
