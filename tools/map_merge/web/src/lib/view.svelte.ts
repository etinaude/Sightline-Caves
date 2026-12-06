// The 3D view's settings, shown in the panel, and the Viewer that draws them.
import type { ColourModeT, MeshHeaderT, ShowT, ViewHeaderT } from '#lib/types/types.ts';
import { Viewer, defaultSlider } from '#lib/viewer/viewer.ts';

class View {
	viewer: Viewer | null = null;
	unsupported = $state(false); // no WebGL
	header = $state.raw<ViewHeaderT | null>(null);
	zRange = $state.raw<[number, number]>([0, 1]);
	mode = $state<ColourModeT>('height');
	pointSize = $state(40);
	edl = $state(true);
	showing = $state<ShowT>('walls');
	showRemoved = $state(true);
	flying = $state(false);
	#lastLabels = '';
	#leftInset = 0;

	attach(canvas: HTMLCanvasElement, onError: (title: string, text: string) => void) {
		try {
			this.viewer = new Viewer(canvas, { onFly: (on) => (this.flying = on), onError });
			this.viewer.setLeftInset(this.#leftInset);
		} catch {
			this.unsupported = true;
		}
	}

	detach() {
		this.viewer?.dispose();
		this.viewer = null;
	}

	// keepView: the same map after a trim or undo, so the camera, colours and point size stay.
	show(header: ViewHeaderT, buf: ArrayBuffer, keepView: boolean) {
		const viewer = this.viewer;
		if (!viewer) return;
		keepView = keepView && this.header !== null;
		if (!keepView) this.pointSize = defaultSlider(header.spacing);
		const many = header.labels.length > 1;
		let mode = this.mode;
		if ((mode === 'intensity' && !header.intensity) || (mode === 'scan' && !many)) mode = 'height';
		// New files: show which points came from which.
		const labels = header.labels.join('\n');
		if (many && this.#lastLabels !== labels) mode = 'scan';
		this.#lastLabels = labels;
		this.mode = mode;
		viewer.show(header, buf, { keepView, mode, pointSize: this.pointSize });
		this.zRange = viewer.zRange;
		this.header = header;
	}

	setRemoved(buf: ArrayBuffer | null) {
		this.viewer?.setRemoved(buf);
	}

	setMesh(header: MeshHeaderT, buf: ArrayBuffer) {
		this.viewer?.setMesh(header, buf);
	}

	clearMesh() {
		this.viewer?.clearMesh();
	}

	setMode(mode: ColourModeT) {
		this.mode = mode;
		this.viewer?.setMode(mode);
	}

	setPointSize(slider: number) {
		this.pointSize = slider;
		this.viewer?.setPointSize(slider);
	}

	setEdl(on: boolean) {
		this.edl = on;
		this.viewer?.setEdl(on);
	}

	setShow(what: ShowT) {
		this.showing = what;
		this.viewer?.setShow(what);
	}

	setShowRemoved(on: boolean) {
		this.showRemoved = on;
		this.viewer?.setShowRemoved(on);
	}

	setLeftInset(px: number) {
		this.#leftInset = px;
		this.viewer?.setLeftInset(px);
	}

	resetView() {
		this.viewer?.resetView();
	}

	startFlying() {
		this.viewer?.startFlying();
	}
}

export const view = new View();
