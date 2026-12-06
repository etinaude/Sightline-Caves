// The 3D explorer: the merged points, what a trim removed, and the walls, with orbit and fly
// controls and eye-dome lighting. It draws only when something changed.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { PointerLockControls } from 'three/addons/controls/PointerLockControls.js';
import type { ColourModeT, MeshHeaderT, ShowT, ViewHeaderT } from '#lib/types/types.ts';
import { PALETTE, hexRgb, ramp } from './colours';
import { EDL_FRAGMENT, EDL_VERTEX } from './edl';

// Points or wall vertices, with the attributes their colours come from.
type CloudT = {
	pos: Float32Array;
	intensity: Uint8Array;
	source: Uint8Array;
	n: number;
	colours: Uint8Array;
};

type PointsT = THREE.Points<THREE.BufferGeometry, THREE.PointsMaterial>;
type MeshT = THREE.Mesh<THREE.BufferGeometry, THREE.MeshLambertMaterial>;

export type ViewerEventsT = {
	onFly?: (flying: boolean) => void;
	onError?: (title: string, text: string) => void;
};

export type ShowOptionsT = {
	keepView: boolean; // the same map after a trim or undo: the camera and height colours stay
	mode: ColourModeT;
	pointSize: number;
};

// The point-size slider (0-100) runs from 4 mm to 50 cm on a log scale.
export const sliderToSize = (slider: number) => 0.004 * Math.pow(125, slider / 100);
export function defaultSlider(spacing: number | undefined) {
	const size = Math.min(0.5, Math.max(0.004, (spacing || 0.02) * 1.6));
	return Math.round((Math.log(size / 0.004) / Math.log(125)) * 100);
}

export class Viewer {
	zRange: [number, number] = [0, 1];
	flying = false;

	private readonly renderer: THREE.WebGLRenderer;
	private readonly scene = new THREE.Scene();
	private readonly camera = new THREE.PerspectiveCamera(60, 1, 0.03, 1000);
	private readonly orbit: OrbitControls;
	private readonly fly: PointerLockControls;
	private readonly timer = new THREE.Timer();
	private readonly raycaster = new THREE.Raycaster();
	private readonly disc = discTexture(); // round points rather than squares
	private readonly edlMaterial: THREE.ShaderMaterial;
	private readonly quadScene = new THREE.Scene();
	private readonly quadCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
	private readonly listeners: [EventTarget, string, EventListener, AddEventListenerOptions?][] = [];
	private rt: THREE.WebGLRenderTarget | null = null; // made by resize()

	private points: PointsT | null = null;
	private data: CloudT | null = null;
	private removed: PointsT | null = null; // red points: what the latest trim took out
	private mesh: MeshT | null = null; // the walls
	private meshData: CloudT | null = null;

	private mode: ColourModeT = 'height';
	private pointSlider = 40;
	private showing: ShowT = 'walls'; // with walls made: points, walls or both
	private showRemoved = true;
	private edl = true;
	private dirty = true;
	private radius = 10;
	private speed = 2;
	private leftInset = 0;
	private keys = new Set<string>();
	private targetAnim: { from: THREE.Vector3; to: THREE.Vector3; t: number } | null = null;

	constructor(
		private readonly canvas: HTMLCanvasElement,
		private readonly events: ViewerEventsT = {}
	) {
		THREE.ColorManagement.enabled = false; // colours are used exactly as computed
		this.renderer = new THREE.WebGLRenderer({
			canvas,
			antialias: false,
			powerPreference: 'high-performance'
		});
		this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
		this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
		this.scene.background = new THREE.Color(0x0d1014);

		this.orbit = new OrbitControls(this.camera, canvas);
		this.orbit.enableDamping = true;
		this.orbit.dampingFactor = 0.15;
		this.orbit.screenSpacePanning = true;
		this.orbit.addEventListener('change', () => (this.dirty = true));

		this.fly = new PointerLockControls(this.camera, canvas);
		this.fly.addEventListener('change', () => (this.dirty = true));
		this.fly.addEventListener('lock', () => this.flyStarted());
		this.fly.addEventListener('unlock', () => this.flyStopped());

		// The walls are lit from above and by a lamp at the camera, so their shape shows.
		this.scene.add(new THREE.HemisphereLight(0xffffff, 0x3a3f47, 1.2));
		const headlight = new THREE.DirectionalLight(0xffffff, 1.6);
		headlight.position.set(0, 0, 0);
		headlight.target.position.set(0, 0, -1);
		this.camera.add(headlight, headlight.target);
		this.scene.add(this.camera);

		this.edlMaterial = new THREE.ShaderMaterial({
			uniforms: {
				tColor: { value: null },
				tDepth: { value: null },
				uSize: { value: new THREE.Vector2(1, 1) },
				cameraNear: { value: this.camera.near },
				cameraFar: { value: this.camera.far },
				strength: { value: 1.0 }
			},
			vertexShader: EDL_VERTEX,
			fragmentShader: EDL_FRAGMENT,
			depthTest: false,
			depthWrite: false
		});
		this.quadScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.edlMaterial));

		this.listen(window, 'resize', () => this.resize());
		this.listen(canvas, 'dblclick', (e) => this.centreOn(e as MouseEvent));
		this.listen(
			canvas,
			'wheel',
			(e) => {
				if (!this.flying) return;
				e.preventDefault();
				this.speed *= (e as WheelEvent).deltaY < 0 ? 1.25 : 0.8;
			},
			{ passive: false }
		);
		this.listen(window, 'keydown', (e) => {
			if (!this.flying) return;
			this.keys.add((e as KeyboardEvent).code);
			e.preventDefault(); // Space must not press the focused button, and so on
		});
		this.listen(window, 'keyup', (e) => this.keys.delete((e as KeyboardEvent).code));
		this.listen(window, 'blur', () => this.keys.clear());
		this.listen(document, 'pointerlockerror', () =>
			this.events.onError?.(
				"Couldn't start flying",
				'Click "Fly through" to start (the browser needs a click).'
			)
		);
		this.resize();
		this.renderer.setAnimationLoop((time) => this.tick(time));
	}

	private listen(
		target: EventTarget,
		type: string,
		fn: EventListener,
		options?: AddEventListenerOptions
	) {
		target.addEventListener(type, fn, options);
		this.listeners.push([target, type, fn, options]);
	}

	dispose() {
		this.renderer.setAnimationLoop(null);
		for (const [target, type, fn, options] of this.listeners) {
			target.removeEventListener(type, fn, options);
		}
		if (this.flying) this.fly.unlock();
		this.orbit.dispose();
		this.fly.dispose();
		this.setRemoved(null);
		this.clearMesh();
		if (this.points) disposeObject(this.points);
		this.rt?.depthTexture?.dispose();
		this.rt?.dispose();
		this.edlMaterial.dispose();
		this.disc.dispose();
		this.renderer.dispose();
	}

	// Pixels on the left covered by the panel: the picture is centred in the rest.
	setLeftInset(px: number) {
		this.leftInset = px;
		this.resize();
	}

	resize() {
		const w = window.innerWidth;
		const h = window.innerHeight;
		this.renderer.setSize(w, h, false);
		this.camera.aspect = w / h;
		const panel = this.leftInset;
		if (panel > 0 && w > panel * 2) this.camera.setViewOffset(w, h, -panel / 2, 0, w, h);
		else this.camera.clearViewOffset();
		this.camera.updateProjectionMatrix();
		const size = this.renderer.getDrawingBufferSize(new THREE.Vector2());
		// A new target rather than setSize(): its depth texture would keep the old size.
		if (this.rt) {
			this.rt.depthTexture?.dispose();
			this.rt.dispose();
		}
		this.rt = new THREE.WebGLRenderTarget(size.x, size.y);
		this.rt.depthTexture = new THREE.DepthTexture(size.x, size.y);
		this.edlMaterial.uniforms.tColor.value = this.rt.texture;
		this.edlMaterial.uniforms.tDepth.value = this.rt.depthTexture;
		this.edlMaterial.uniforms.uSize.value.copy(size);
		this.dirty = true;
	}

	show(header: ViewHeaderT, buf: ArrayBuffer, options: ShowOptionsT) {
		const n = header.shown;
		const pos = new Float32Array(buf, 0, n * 3);
		const intensity = new Uint8Array(buf, n * 12, n);
		const source = new Uint8Array(buf, n * 13, n);
		const keepView = options.keepView && this.points !== null;
		if (this.points) disposeObject(this.points);
		const geometry = new THREE.BufferGeometry();
		geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3));
		const colours = new Uint8Array(n * 3);
		geometry.setAttribute('color', new THREE.BufferAttribute(colours, 3, true));
		geometry.computeBoundingSphere();
		const material = new THREE.PointsMaterial({
			size: 0.03,
			vertexColors: true,
			sizeAttenuation: true,
			alphaMap: this.disc,
			alphaTest: 0.5
		});
		this.points = new THREE.Points(geometry, material);
		this.points.rotation.x = -Math.PI / 2; // the maps are z-up; three.js is y-up
		this.scene.add(this.points);
		this.data = { pos, intensity, source, n, colours };

		if (!keepView) {
			// Height range for colouring, from up to 200k points.
			const step = Math.max(1, Math.floor(n / 200000));
			const zs: number[] = [];
			for (let i = 0; i < n; i += step) zs.push(pos[i * 3 + 2]);
			zs.sort((a, b) => a - b);
			this.zRange = [zs[Math.floor(zs.length * 0.02)] ?? 0, zs[Math.floor(zs.length * 0.98)] ?? 1];
		}

		const ext = header.max.map((v, i) => v - header.min[i]);
		this.radius = Math.max(0.5, Math.hypot(...ext) / 2);
		this.camera.near = Math.min(0.03, this.radius / 100);
		this.camera.far = Math.max(100, this.radius * 20);
		this.camera.updateProjectionMatrix();
		this.edlMaterial.uniforms.cameraNear.value = this.camera.near;
		this.edlMaterial.uniforms.cameraFar.value = this.camera.far;
		this.speed = Math.min(20, Math.max(0.5, this.radius / 15));

		this.pointSlider = options.pointSize;
		this.applyPointSize();
		this.mode = options.mode;
		this.recolour();
		if (!keepView) this.resetView();
		this.applyShow();
	}

	// What the latest trim removed, drawn in red (float32 xyz relative to the view's centre).
	setRemoved(buf: ArrayBuffer | null) {
		if (this.removed) disposeObject(this.removed);
		this.removed = null;
		if (buf && buf.byteLength >= 12) {
			const geometry = new THREE.BufferGeometry();
			geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(buf), 3));
			const material = new THREE.PointsMaterial({
				color: 0xff4d3d,
				size: 0.05,
				sizeAttenuation: true,
				alphaMap: this.disc,
				alphaTest: 0.5
			});
			this.removed = new THREE.Points(geometry, material);
			this.removed.rotation.x = -Math.PI / 2;
			this.scene.add(this.removed);
			this.applyPointSize();
		}
		this.applyShow();
	}

	setMesh(header: MeshHeaderT, buf: ArrayBuffer) {
		this.clearMesh();
		const v = header.vertices;
		const t = header.triangles;
		const pos = new Float32Array(buf, 0, v * 3);
		const index = new Uint32Array(buf, v * 12, t * 3);
		const intensity = new Uint8Array(buf, v * 12 + t * 12, v);
		const source = new Uint8Array(buf, v * 13 + t * 12, v);
		const geometry = new THREE.BufferGeometry();
		geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3));
		geometry.setIndex(new THREE.BufferAttribute(index, 1));
		geometry.computeVertexNormals();
		const colours = new Uint8Array(v * 3);
		geometry.setAttribute('color', new THREE.BufferAttribute(colours, 3, true));
		geometry.computeBoundingSphere();
		// Pushed back a little, so points on the walls show through in "Both".
		const material = new THREE.MeshLambertMaterial({
			vertexColors: true,
			side: THREE.DoubleSide,
			polygonOffset: true,
			polygonOffsetFactor: 1,
			polygonOffsetUnits: 1
		});
		this.mesh = new THREE.Mesh(geometry, material);
		this.mesh.rotation.x = -Math.PI / 2;
		this.scene.add(this.mesh);
		this.meshData = { pos, intensity, source, n: v, colours };
		this.colourise(this.meshData);
		this.applyShow();
	}

	clearMesh() {
		if (this.mesh) disposeObject(this.mesh);
		this.mesh = null;
		this.meshData = null;
		this.applyShow();
	}

	setShow(what: ShowT) {
		this.showing = what;
		this.applyShow();
	}

	setShowRemoved(on: boolean) {
		this.showRemoved = on;
		this.applyShow();
	}

	private applyShow() {
		const what = this.mesh ? this.showing : 'points';
		if (this.points) this.points.visible = what !== 'walls';
		if (this.mesh) this.mesh.visible = what !== 'points';
		if (this.removed) this.removed.visible = this.showRemoved;
		this.dirty = true;
	}

	setPointSize(slider: number) {
		this.pointSlider = slider;
		this.applyPointSize();
	}

	private applyPointSize() {
		if (!this.points) return;
		this.points.material.size = sliderToSize(this.pointSlider);
		if (this.removed) this.removed.material.size = this.points.material.size * 1.6;
		this.dirty = true;
	}

	setEdl(on: boolean) {
		this.edl = on;
		this.dirty = true;
	}

	setMode(mode: ColourModeT) {
		this.mode = mode;
		this.recolour();
	}

	private recolour() {
		if (this.data) this.colourise(this.data);
		if (this.meshData) this.colourise(this.meshData);
		this.dirty = true;
	}

	// Colours for points or wall vertices by this.mode.
	private colourise(cloud: CloudT) {
		const { pos, intensity, source, n, colours: c } = cloud;
		if (this.mode === 'height') {
			const [lo, hi] = this.zRange;
			const span = Math.max(hi - lo, 1e-6);
			for (let i = 0; i < n; i++) {
				const rgb = ramp((pos[i * 3 + 2] - lo) / span);
				c[i * 3] = rgb[0];
				c[i * 3 + 1] = rgb[1];
				c[i * 3 + 2] = rgb[2];
			}
		} else if (this.mode === 'scan') {
			const pal = PALETTE.map(hexRgb);
			for (let i = 0; i < n; i++) {
				const rgb = pal[source[i] % pal.length];
				c[i * 3] = rgb[0];
				c[i * 3 + 1] = rgb[1];
				c[i * 3 + 2] = rgb[2];
			}
		} else {
			for (let i = 0; i < n; i++) {
				const g = 35 + 220 * Math.pow(intensity[i] / 255, 0.8);
				c[i * 3] = g;
				c[i * 3 + 1] = g;
				c[i * 3 + 2] = g * 0.94 + 10;
			}
		}
		const object = cloud === this.data ? this.points : this.mesh;
		if (object) object.geometry.attributes.color.needsUpdate = true;
	}

	resetView() {
		if (this.flying) this.fly.unlock();
		this.targetAnim = null;
		this.orbit.target.set(0, 0, 0);
		const d = (this.radius / Math.sin(THREE.MathUtils.degToRad(this.camera.fov / 2))) * 0.85;
		this.camera.position.set(0.55, 0.6, 0.6).normalize().multiplyScalar(d);
		this.camera.up.set(0, 1, 0);
		this.camera.lookAt(0, 0, 0);
		this.orbit.update();
		this.dirty = true;
	}

	// Double-click: orbit around the point under the cursor.
	private centreOn(e: MouseEvent) {
		if (!this.points || this.flying) return;
		const r = this.canvas.getBoundingClientRect();
		const ndc = new THREE.Vector2(
			((e.clientX - r.left) / r.width) * 2 - 1,
			-((e.clientY - r.top) / r.height) * 2 + 1
		);
		this.raycaster.setFromCamera(ndc, this.camera);
		this.raycaster.params.Points.threshold = Math.max(this.points.material.size, 0.02);
		const targets = [this.points, this.mesh].filter(
			(o): o is PointsT | MeshT => o !== null && o.visible
		);
		const hit = this.raycaster.intersectObjects(targets, false)[0];
		if (!hit) return;
		this.targetAnim = { from: this.orbit.target.clone(), to: hit.point.clone(), t: 0 };
	}

	startFlying() {
		if (this.points) this.fly.lock();
	}

	private flyStarted() {
		this.flying = true;
		this.orbit.enabled = false;
		this.targetAnim = null;
		this.events.onFly?.(true);
	}

	private flyStopped() {
		this.flying = false;
		this.keys.clear();
		const dir = new THREE.Vector3();
		this.camera.getWorldDirection(dir);
		this.orbit.target
			.copy(this.camera.position)
			.addScaledVector(dir, Math.min(3, Math.max(0.5, this.radius / 10)));
		this.orbit.enabled = true;
		this.orbit.update();
		this.dirty = true;
		this.events.onFly?.(false);
	}

	private moveFly(dt: number) {
		const k = this.keys;
		const dir = new THREE.Vector3();
		this.camera.getWorldDirection(dir);
		const right = new THREE.Vector3().crossVectors(dir, this.camera.up).normalize();
		const move = new THREE.Vector3();
		if (k.has('KeyW') || k.has('ArrowUp')) move.add(dir);
		if (k.has('KeyS') || k.has('ArrowDown')) move.sub(dir);
		if (k.has('KeyD') || k.has('ArrowRight')) move.add(right);
		if (k.has('KeyA') || k.has('ArrowLeft')) move.sub(right);
		if (k.has('KeyE') || k.has('Space')) move.y += 1;
		if (k.has('KeyQ') || k.has('KeyC')) move.y -= 1;
		if (move.lengthSq() === 0) return false;
		const fast = k.has('ShiftLeft') || k.has('ShiftRight') ? 4 : 1;
		this.camera.position.addScaledVector(move.normalize(), this.speed * fast * Math.min(dt, 0.1));
		return true;
	}

	private tick(time: number) {
		this.timer.update(time);
		const dt = this.timer.getDelta();
		let moved = false;
		if (this.flying) {
			moved = this.moveFly(dt);
		} else {
			if (this.targetAnim) {
				const a = this.targetAnim;
				a.t = Math.min(1, a.t + dt / 0.35);
				this.orbit.target.lerpVectors(a.from, a.to, 1 - Math.pow(1 - a.t, 3));
				if (a.t >= 1) this.targetAnim = null;
				moved = true;
			}
			moved = this.orbit.update() || moved;
		}
		if (moved || this.dirty) {
			this.dirty = false;
			this.render();
		}
	}

	private render() {
		if (!this.edl || !this.points || !this.rt) {
			this.renderer.setRenderTarget(null);
			this.renderer.render(this.scene, this.camera);
			return;
		}
		this.renderer.setRenderTarget(this.rt);
		this.renderer.render(this.scene, this.camera);
		this.renderer.setRenderTarget(null);
		this.renderer.render(this.quadScene, this.quadCamera);
	}
}

function disposeObject(object: PointsT | MeshT) {
	object.removeFromParent();
	object.geometry.dispose();
	object.material.dispose();
}

function discTexture() {
	const c = document.createElement('canvas');
	c.width = c.height = 64;
	const g = c.getContext('2d')!;
	g.fillStyle = '#fff';
	g.beginPath();
	g.arc(32, 32, 31, 0, 2 * Math.PI);
	g.fill();
	return new THREE.CanvasTexture(c);
}
