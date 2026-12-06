// What map_merge.sh's server sends (server.py's Job.status() and the files it serves).

export type TaskT = 'merge' | 'trim' | 'walls' | 'save';
export type JobStateT = 'idle' | 'running' | 'done' | 'failed' | 'cancelled';

export type FitT = {
	overlap: number;
	agreement: number;
	rms_m: number;
};

export type ReportFileT = {
	label: string;
	index: number;
	points_used: number;
	fit?: FitT | null;
};

export type ReportT = {
	files: ReportFileT[];
	points: number;
};

// The merge's 'done' event.
export type ResultT = {
	out_dir?: string | null;
	report?: ReportT | null;
	labels?: string[];
	warnings?: string[];
};

export type TrimInfoT = {
	points: number;
	kept: number;
	removed: number;
	alone: number;
	off_surface: number;
	clump_points: number;
	clumps: number;
};

export type WallsInfoT = {
	triangles: number;
	spacing_m: number;
};

// The merged map, then each trim of it.
export type StageT = {
	kind: 'merge' | 'trim';
	info: TrimInfoT | null;
	walls: WallsInfoT[];
};

export type SavedT = {
	dir: string;
	files: string[];
};

export type JobT = {
	id?: string;
	state: JobStateT;
	task?: TaskT | null;
	progress?: number;
	log?: string[];
	log_total?: number;
	error?: string | null;
	result?: ResultT | null;
	view?: boolean;
	saved?: SavedT | null;
	stages?: StageT[];
	files?: { id: string; label: string; size: number }[];
	out_root?: string;
};

// view.json: the points in view.bin are float32 xyz relative to `centre`, then uint8
// intensity, then uint8 source (which input file each point came from).
export type ViewHeaderT = {
	total: number;
	shown: number;
	centre: [number, number, number];
	min: [number, number, number];
	max: [number, number, number];
	labels: string[];
	intensity: boolean;
	spacing: number;
};

// mesh.json: mesh.bin holds float32 vertex xyz (relative to `centre`), uint32 triangle
// corners, then uint8 intensity and source per vertex.
export type MeshHeaderT = {
	vertices: number;
	triangles: number;
	centre: [number, number, number];
};

export type FileStatusT = 'queued' | 'uploading' | 'ready' | 'error' | 'removed';

// A dropped file, in the list.
export type FileItemT = {
	id: string;
	label: string;
	size: number;
	file?: File;
	status: FileStatusT;
	progress: number;
	msg: string;
};

export type AlertT = {
	title: string;
	text: string;
};

export type ColourModeT = 'height' | 'scan' | 'intensity';
export type ShowT = 'points' | 'walls' | 'both';
