// Scan merge: drop scan files, merge them on the server, explore the result in 3D.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/OrbitControls.js';
import { PointerLockControls } from 'three/addons/PointerLockControls.js';

const TOKEN = document.querySelector('meta[name=token]').content;
const EXTENSIONS = ['.pcd', '.ply', '.xyz', '.xyzn', '.xyzrgb', '.pts'];
const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// The same blue-cyan-green-yellow-red ramp as merged.ply (cloudio.height_colours).
const RAMP = [[0.19, 0.07, 0.99], [0.07, 0.75, 0.93], [0.25, 0.85, 0.35],
              [0.98, 0.83, 0.12], [0.85, 0.15, 0.10]];
const PALETTE = ['#3fb6a8', '#f08a4b', '#8e9cf5', '#e8c547', '#e26d9b', '#6fd08c',
                 '#5ab4f0', '#d95f4f', '#b38be0', '#c8c8c8'];

// ---------------------------------------------------------------- server API

async function api(path, { method = 'GET', json } = {}) {
  const headers = { 'X-Token': TOKEN };
  let body;
  if (json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(json);
  }
  let res;
  try {
    res = await fetch(`/api/${path}`, { method, headers, body });
  } catch {
    throw new Error("Can't reach map_merge.sh. Is it still running in its terminal?");
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { msg = (await res.json()).error || msg; } catch { /* not JSON */ }
    throw new Error(msg);
  }
  return res;
}

// ---------------------------------------------------------------- files and merging

let jobId = null;
let job = { state: 'idle' };
const files = [];  // {id, label, size, file, status: queued|uploading|ready|error, progress, msg, xhr}
let uploading = false;
let polling = false;
let logCount = 0;

const extOf = (name) => (name.match(/\.[^./]+$/) || [''])[0].toLowerCase();
const isCloud = (name) => EXTENSIONS.includes(extOf(name));
const newId = () => (crypto.randomUUID ? crypto.randomUUID().slice(0, 13)
  : Math.random().toString(36).slice(2, 12));

function fmtSize(n) {
  if (n >= 1e9) return `${(n / 1e9).toFixed(1)} GB`;
  if (n >= 1e6) return `${(n / 1e6).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1e3))} kB`;
}

async function ensureJob() {
  if (!jobId) {
    jobId = (await (await api('jobs', { method: 'POST' })).json()).id;
    history.replaceState(null, '', `#job=${jobId}`);
  }
}

// Files from a drop, including the contents of dropped folders (only point clouds, and for a
// pair like merged.pcd + merged.ply in one folder, only the PCD).
function filesFromDrop(dt) {
  // Entries must be taken before the first await: the drop data is gone after that.
  const entries = [...dt.items].filter((i) => i.kind === 'file')
    .map((i) => (i.webkitGetAsEntry ? i.webkitGetAsEntry() : null));
  if (!entries.length || entries.some((e) => !e)) {
    return Promise.resolve([...dt.files].map((file) => ({ file, label: file.name })));
  }
  return (async () => {
    const found = [];
    for (const entry of entries) await walk(entry, found, false);
    const stems = new Set(found.filter((f) => extOf(f.label) === '.pcd')
      .map((f) => f.label.slice(0, -4)));
    return found.filter((f) => !(f.inFolder && extOf(f.label) === '.ply'
                                 && stems.has(f.label.slice(0, -4))));
  })();
}

async function walk(entry, found, inFolder) {
  if (entry.isFile) {
    if (inFolder && !isCloud(entry.name)) return;
    const file = await new Promise((res, rej) => entry.file(res, rej));
    found.push({ file, label: entry.fullPath.replace(/^\/+/, ''), inFolder });
  } else if (entry.isDirectory) {
    const reader = entry.createReader();
    const children = [];
    for (;;) {
      const batch = await new Promise((res, rej) => reader.readEntries(res, rej));
      if (!batch.length) break;
      children.push(...batch);
    }
    children.sort((a, b) => a.name.localeCompare(b.name));
    for (const child of children) await walk(child, found, true);
  }
}

function uniqueLabel(label) {
  let out = label;
  for (let n = 2; files.some((f) => f.label === out); n++) out = `${label} (${n})`;
  return out;
}

function addFiles(found) {
  if (!found.length) return;
  for (const { file, label } of found) {
    const f = { id: newId(), label: uniqueLabel(label), size: file.size, file,
                status: 'queued', progress: 0, msg: '' };
    if (!isCloud(file.name)) {
      f.status = 'error';
      f.msg = `Can't read ${extOf(file.name) || 'this'} files; use PCD, PLY, XYZ or PTS`;
    } else if (file.size === 0) {
      f.status = 'error';
      f.msg = 'The file is empty';
    }
    files.push(f);
  }
  renderFiles();
  pumpUploads();
}

async function pumpUploads() {
  if (uploading) return;
  uploading = true;
  try {
    await ensureJob();
    for (let f; (f = files.find((x) => x.status === 'queued'));) {
      f.status = 'uploading';
      renderFiles();
      try {
        await upload(f);
        if (f.status === 'uploading') f.status = 'ready';
      } catch (err) {
        if (f.status === 'uploading') { f.status = 'error'; f.msg = err.message; }
      }
      renderFiles();
    }
  } catch (err) {
    showError('Upload failed', err.message);
  } finally {
    uploading = false;
    updateButtons();
  }
}

function upload(f) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    f.xhr = xhr;
    xhr.open('PUT', `/api/jobs/${jobId}/files/${f.id}`);
    xhr.setRequestHeader('X-Token', TOKEN);
    xhr.setRequestHeader('X-Label', encodeURIComponent(f.label));
    xhr.upload.onprogress = (e) => {
      if (!e.lengthComputable) return;
      f.progress = e.loaded / e.total;
      const bar = document.querySelector(`#files li[data-id="${f.id}"] .upbar div`);
      if (bar) bar.style.width = `${Math.round(f.progress * 100)}%`;
    };
    xhr.onload = () => {
      if (xhr.status === 200) return resolve();
      let msg = xhr.statusText;
      try { msg = JSON.parse(xhr.responseText).error || msg; } catch { /* not JSON */ }
      reject(new Error(msg));
    };
    xhr.onerror = () => reject(new Error("Upload failed: is map_merge.sh still running?"));
    xhr.onabort = () => reject(new Error('Removed'));
    xhr.send(f.file);
  });
}

async function removeFile(f) {
  if (job.state === 'running') return;
  const i = files.indexOf(f);
  if (i < 0) return;
  files.splice(i, 1);
  const was = f.status;
  f.status = 'removed';
  if (was === 'uploading' && f.xhr) f.xhr.abort();
  renderFiles();
  if ((was === 'ready' || was === 'uploading') && jobId) {
    await api(`jobs/${jobId}/files/${f.id}`, { method: 'DELETE' }).catch(() => {});
  }
}

function moveFile(id, beforeId) {
  const from = files.findIndex((f) => f.id === id);
  if (from < 0 || id === beforeId) return;
  const [f] = files.splice(from, 1);
  const to = beforeId === null ? files.length : files.findIndex((x) => x.id === beforeId);
  files.splice(to < 0 ? files.length : to, 0, f);
  renderFiles();
}

function renderFiles() {
  const ol = $('files');
  ol.textContent = '';
  const busy = job.state === 'running';
  files.forEach((f, i) => {
    const li = document.createElement('li');
    li.dataset.id = f.id;
    li.draggable = !busy;
    const num = document.createElement('span');
    num.className = 'num';
    num.textContent = i + 1;
    const name = document.createElement('span');
    name.className = 'name';
    name.textContent = f.label;
    name.title = f.label;
    const size = document.createElement('span');
    size.className = 'size';
    size.textContent = f.status === 'error' ? '' : fmtSize(f.size);
    const remove = document.createElement('button');
    remove.className = 'remove';
    remove.textContent = '×';
    remove.title = 'Remove';
    remove.setAttribute('aria-label', `Remove ${f.label}`);
    remove.disabled = busy;
    remove.onclick = () => removeFile(f);
    li.append(num, name, size, remove);
    if (f.status === 'queued' || f.status === 'uploading') {
      const bar = document.createElement('div');
      bar.className = 'upbar';
      const fill = document.createElement('div');
      fill.style.width = `${Math.round(f.progress * 100)}%`;
      bar.append(fill);
      li.append(bar);
    }
    if (f.status === 'error') {
      const msg = document.createElement('span');
      msg.className = 'msg';
      msg.textContent = f.msg;
      li.append(msg);
    }
    li.addEventListener('dragstart', (e) => {
      e.dataTransfer.setData('text/x-scan-id', f.id);
      e.dataTransfer.effectAllowed = 'move';
      li.classList.add('dragging');
    });
    li.addEventListener('dragend', () => renderFiles());
    li.addEventListener('dragover', (e) => {
      if (![...e.dataTransfer.types].includes('text/x-scan-id')) return;
      e.preventDefault();
      const r = li.getBoundingClientRect();
      const after = e.clientY > r.top + r.height / 2;
      li.classList.toggle('drop-after', after);
      li.classList.toggle('drop-before', !after);
    });
    li.addEventListener('dragleave', () => li.classList.remove('drop-before', 'drop-after'));
    li.addEventListener('drop', (e) => {
      const id = e.dataTransfer.getData('text/x-scan-id');
      if (!id) return;
      e.preventDefault();
      e.stopPropagation();
      const after = li.classList.contains('drop-after');
      const next = files[files.indexOf(f) + 1];
      moveFile(id, after ? (next ? next.id : null) : f.id);
    });
    ol.append(li);
  });
  $('frame-hint').hidden = files.filter((f) => f.status !== 'error').length < 2;
  updateButtons();
}

function updateButtons() {
  const busy = job.state === 'running';
  const pending = files.some((f) => f.status === 'queued' || f.status === 'uploading');
  const ready = files.filter((f) => f.status === 'ready').length;
  const run = $('run');
  run.disabled = busy || pending || ready === 0;
  run.textContent = pending ? 'Uploading…' : busy ? 'Working…'
    : ready === 0 ? 'Merge' : ready === 1 ? 'View' : `Merge ${ready} files`;
  $('cancel').hidden = !busy;
  $('clear').disabled = busy || files.length === 0;
}

function number(id, fallback) {
  const v = parseFloat($(id).value);
  return Number.isFinite(v) && v >= 0 ? v : fallback;
}

async function runMerge() {
  const ready = files.filter((f) => f.status === 'ready');
  if (!ready.length) return;
  showError(null);
  $('result').hidden = true;
  try {
    await api(`jobs/${jobId}/run`, { method: 'POST', json: {
      order: ready.map((f) => f.id),
      min_overlap: number('min-overlap', 5),
      voxel: number('voxel', 0),
      resolution: number('resolution', 0.02),
    } });
  } catch (err) {
    showError("Couldn't start", err.message);
    return;
  }
  logCount = 0;
  $('log').textContent = '';
  $('bar').style.width = '0';
  $('progress').hidden = false;
  job = { state: 'running' };
  renderFiles();
  poll();
}

async function poll() {
  if (polling) return;
  polling = true;
  try {
    for (;;) {
      const s = await (await api(`jobs/${jobId}?since=${logCount}`)).json();
      if (s.log.length) {
        const log = $('log');
        log.textContent += s.log.join('\n') + '\n';
        log.scrollTop = log.scrollHeight;
      }
      logCount = s.log_total;
      $('bar').style.width = `${Math.round(s.progress * 100)}%`;
      job = s;
      if (s.state !== 'running') {
        await finished(s);
        break;
      }
      await sleep(400);
    }
  } catch (err) {
    job = { state: 'idle' };
    showError('Lost contact', err.message);
  } finally {
    polling = false;
    renderFiles();
  }
}

async function finished(s) {
  if (s.state === 'failed') {
    showError(s.result ? 'Something went wrong' : "Can't merge these files", s.error);
  } else if (s.state === 'done') {
    showResult(s);
    if (s.view) await loadView();
  }
}

function showError(title, text) {
  if (!title) {
    $('error').hidden = true;
    return;
  }
  $('error-title').textContent = title;
  $('error-text').textContent = text || '';
  $('error').hidden = false;
  $('error').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
}

function cell(tag, text, title) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (title) el.title = title;
  return el;
}

function showResult(s) {
  const r = s.result;
  const table = $('result-table');
  const downloads = $('downloads');
  const warnings = $('warnings');
  table.textContent = '';
  downloads.textContent = '';
  warnings.textContent = '';
  for (const w of r.warnings || []) warnings.append(cell('li', w));
  if (r.out_dir && r.report) {
    const rep = r.report;
    $('result-title').textContent =
      `Merged ${rep.files.length} files: ${rep.points.toLocaleString()} points`;
    const head = document.createElement('tr');
    head.append(cell('th', 'File'), cell('th', 'Points'),
      cell('th', 'Overlap', 'Share of the file lying on the files fitted before it'),
      cell('th', 'Agrees', 'Share of that overlap lying on their surfaces'),
      cell('th', 'RMS', 'Typical distance between the overlapping surfaces'));
    table.append(head);
    for (const f of rep.files) {
      const tr = document.createElement('tr');
      const fit = f.fit;
      tr.append(cell('td', f.label, f.label + (f.index === 0 ? ' (sets the frame)' : '')),
        cell('td', f.points_used.toLocaleString()),
        cell('td', fit ? `${Math.round(fit.overlap * 100)}%` : '—',
             fit ? '' : 'The others were fitted to this one'),
        cell('td', fit ? `${Math.round(fit.agreement * 100)}%` : ''),
        cell('td', fit ? `${(fit.rms_m * 100).toFixed(1)} cm` : ''));
      table.append(tr);
    }
    $('out-dir').textContent = r.out_dir;
    for (const name of ['merged.pcd', 'merged.ply', 'report.json']) {
      const a = document.createElement('a');
      a.className = 'button';
      a.href = `/api/jobs/${jobId}/download/${name}?t=${encodeURIComponent(TOKEN)}`;
      a.download = name;
      a.textContent = name;
      downloads.append(a);
    }
    const open = cell('button', 'Open folder');
    open.onclick = () => api(`jobs/${jobId}/reveal`, { method: 'POST' })
      .catch((err) => showError("Couldn't open the folder", err.message));
    downloads.append(open);
  } else {
    const label = (r.labels || [])[0] || 'the file';
    $('result-title').textContent = (r.labels || []).length === 1 && files.length > 1
      ? `All the files are the same; showing ${label}` : `Showing ${label}`;
    $('out-dir').textContent = '';
  }
  $('result').hidden = false;
}

async function loadView() {
  try {
    const header = await (await api(`jobs/${jobId}/view.json`)).json();
    const buf = await (await api(`jobs/${jobId}/view.bin`)).arrayBuffer();
    viewer.show(header, buf);
  } catch (err) {
    showError("Couldn't show the map", err.message);
  }
}

// ---------------------------------------------------------------- 3D explorer

const EDL_VERTEX = `
varying vec2 vUv;
void main() {
  vUv = uv;
  gl_Position = vec4(position.xy, 0.0, 1.0);
}`;

// Eye-dome lighting: darkens each point by how much nearer its neighbours on screen are, which
// brings out the shape of walls and edges without needing normals.
const EDL_FRAGMENT = `
#include <packing>
uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform vec2 uSize;
uniform float cameraNear;
uniform float cameraFar;
uniform float strength;
varying vec2 vUv;

float logDepth(vec2 uv) {
  float d = texture2D(tDepth, uv).x;
  if (d >= 1.0) return 0.0;
  return log2(-perspectiveDepthToViewZ(d, cameraNear, cameraFar));
}

float response(float depth, vec2 offset) {
  float n = logDepth(vUv + offset / uSize);
  return n == 0.0 ? 0.0 : max(0.0, depth - n);
}

void main() {
  vec4 color = texture2D(tColor, vUv);
  float depth = logDepth(vUv);
  if (depth == 0.0) {
    gl_FragColor = color;
    return;
  }
  float r = 1.4;
  float sum = response(depth, vec2(r, 0.0)) + response(depth, vec2(-r, 0.0))
            + response(depth, vec2(0.0, r)) + response(depth, vec2(0.0, -r))
            + response(depth, vec2(0.7 * r, 0.7 * r)) + response(depth, vec2(-0.7 * r, 0.7 * r))
            + response(depth, vec2(0.7 * r, -0.7 * r)) + response(depth, vec2(-0.7 * r, -0.7 * r));
  float shade = exp(-sum / 8.0 * 300.0 * strength);
  gl_FragColor = vec4(color.rgb * shade, 1.0);
}`;

class Viewer {
  constructor(canvas) {
    THREE.ColorManagement.enabled = false;  // colours are used exactly as computed
    this.canvas = canvas;
    this.renderer = new THREE.WebGLRenderer({ canvas, antialias: false,
                                              powerPreference: 'high-performance' });
    this.renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0x0d1014);
    this.camera = new THREE.PerspectiveCamera(60, 1, 0.03, 1000);

    this.orbit = new OrbitControls(this.camera, canvas);
    this.orbit.enableDamping = true;
    this.orbit.dampingFactor = 0.15;
    this.orbit.screenSpacePanning = true;
    this.orbit.addEventListener('change', () => { this.dirty = true; });

    this.fly = new PointerLockControls(this.camera, canvas);
    this.fly.addEventListener('change', () => { this.dirty = true; });
    this.fly.addEventListener('lock', () => this.flyStarted());
    this.fly.addEventListener('unlock', () => this.flyStopped());
    this.flying = false;
    this.keys = new Set();
    this.speed = 2;

    this.points = null;
    this.data = null;
    this.disc = discTexture();  // round points rather than squares
    this.mode = 'height';
    this.edl = true;
    this.dirty = true;
    this.radius = 10;
    this.targetAnim = null;
    this.clock = new THREE.Clock();
    this.raycaster = new THREE.Raycaster();

    this.rt = null;  // made by resize()
    this.edlMaterial = new THREE.ShaderMaterial({
      uniforms: {
        tColor: { value: null },
        tDepth: { value: null },
        uSize: { value: new THREE.Vector2(1, 1) },
        cameraNear: { value: this.camera.near },
        cameraFar: { value: this.camera.far },
        strength: { value: 1.0 },
      },
      vertexShader: EDL_VERTEX,
      fragmentShader: EDL_FRAGMENT,
      depthTest: false,
      depthWrite: false,
    });
    this.quadScene = new THREE.Scene();
    this.quadScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), this.edlMaterial));
    this.quadCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

    window.addEventListener('resize', () => this.resize());
    canvas.addEventListener('dblclick', (e) => this.centreOn(e));
    canvas.addEventListener('wheel', (e) => {
      if (!this.flying) return;
      e.preventDefault();
      this.speed *= e.deltaY < 0 ? 1.25 : 0.8;
    }, { passive: false });
    window.addEventListener('keydown', (e) => {
      if (!this.flying) return;
      this.keys.add(e.code);
      e.preventDefault();  // Space must not press the focused button, and so on
    });
    window.addEventListener('keyup', (e) => this.keys.delete(e.code));
    window.addEventListener('blur', () => this.keys.clear());
    document.addEventListener('pointerlockerror', () => {
      showError("Couldn't start flying", 'Click "Fly through" to start (the browser needs a click).');
    });
    this.resize();
    this.renderer.setAnimationLoop(() => this.tick());
  }

  resize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h;
    // Centre the picture in the part of the window the panel doesn't cover.
    const panel = document.body.classList.contains('panel-hidden') ? 0 : $('panel').offsetWidth;
    if (panel > 0 && w > panel * 2) this.camera.setViewOffset(w, h, -panel / 2, 0, w, h);
    else this.camera.clearViewOffset();
    this.camera.updateProjectionMatrix();
    const size = this.renderer.getDrawingBufferSize(new THREE.Vector2());
    // A new target rather than setSize(): its depth texture would keep the old size.
    if (this.rt) {
      this.rt.depthTexture.dispose();
      this.rt.dispose();
    }
    this.rt = new THREE.WebGLRenderTarget(size.x, size.y);
    this.rt.depthTexture = new THREE.DepthTexture(size.x, size.y);
    this.edlMaterial.uniforms.tColor.value = this.rt.texture;
    this.edlMaterial.uniforms.tDepth.value = this.rt.depthTexture;
    this.edlMaterial.uniforms.uSize.value.copy(size);
    this.dirty = true;
  }

  show(header, buf) {
    const n = header.shown;
    const pos = new Float32Array(buf, 0, n * 3);
    const intensity = new Uint8Array(buf, n * 12, n);
    const source = new Uint8Array(buf, n * 13, n);
    if (this.points) {
      this.scene.remove(this.points);
      this.points.geometry.dispose();
      this.points.material.dispose();
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    this.colours = new Uint8Array(n * 3);
    geometry.setAttribute('color', new THREE.BufferAttribute(this.colours, 3, true));
    geometry.computeBoundingSphere();
    const material = new THREE.PointsMaterial({ size: 0.03, vertexColors: true,
                                                sizeAttenuation: true, alphaMap: this.disc,
                                                alphaTest: 0.5 });
    this.points = new THREE.Points(geometry, material);
    this.points.rotation.x = -Math.PI / 2;  // the maps are z-up; three.js is y-up
    this.scene.add(this.points);
    this.data = { header, pos, intensity, source, n };

    // Height range for colouring, from up to 200k points.
    const step = Math.max(1, Math.floor(n / 200000));
    const zs = [];
    for (let i = 0; i < n; i += step) zs.push(pos[i * 3 + 2]);
    zs.sort((a, b) => a - b);
    this.zRange = [zs[Math.floor(zs.length * 0.02)] ?? 0, zs[Math.floor(zs.length * 0.98)] ?? 1];

    const ext = header.max.map((v, i) => v - header.min[i]);
    this.radius = Math.max(0.5, Math.hypot(...ext) / 2);
    this.camera.near = Math.min(0.03, this.radius / 100);
    this.camera.far = Math.max(100, this.radius * 20);
    this.camera.updateProjectionMatrix();
    this.edlMaterial.uniforms.cameraNear.value = this.camera.near;
    this.edlMaterial.uniforms.cameraFar.value = this.camera.far;
    this.speed = Math.min(20, Math.max(0.5, this.radius / 15));

    const size = Math.min(0.5, Math.max(0.004, (header.spacing || 0.02) * 1.6));
    $('point-size').value = Math.round(Math.log(size / 0.004) / Math.log(125) * 100);
    this.setPointSize($('point-size').value);
    const hasIntensity = header.intensity;
    document.querySelector('#colour-mode [data-mode=intensity]').disabled = !hasIntensity;
    document.querySelector('#colour-mode [data-mode=scan]').disabled = header.labels.length < 2;
    let mode = this.mode;
    if ((mode === 'intensity' && !hasIntensity) || (mode === 'scan' && header.labels.length < 2)) {
      mode = 'height';
    }
    if (header.labels.length > 1 && this.lastLabels !== header.labels.join('\n')) mode = 'scan';
    this.lastLabels = header.labels.join('\n');
    this.setMode(mode);
    this.resetView();

    const dims = ext.map((v) => v.toFixed(1)).join(' × ');
    $('stats').textContent = `${header.total.toLocaleString()} points`
      + (header.shown < header.total ? ` (showing ${header.shown.toLocaleString()})` : '')
      + `, ${dims} m`;
    $('controls').hidden = false;
    $('placeholder').hidden = true;
  }

  setPointSize(slider) {
    if (!this.points) return;
    this.points.material.size = 0.004 * Math.pow(125, slider / 100);
    this.dirty = true;
  }

  setMode(mode) {
    this.mode = mode;
    for (const b of document.querySelectorAll('#colour-mode button')) {
      b.classList.toggle('on', b.dataset.mode === mode);
    }
    if (!this.data) return;
    const { pos, intensity, source, n, header } = this.data;
    const c = this.colours;
    if (mode === 'height') {
      const [lo, hi] = this.zRange;
      const span = Math.max(hi - lo, 1e-6);
      for (let i = 0; i < n; i++) {
        const rgb = ramp((pos[i * 3 + 2] - lo) / span);
        c[i * 3] = rgb[0]; c[i * 3 + 1] = rgb[1]; c[i * 3 + 2] = rgb[2];
      }
    } else if (mode === 'scan') {
      const pal = PALETTE.map(hexRgb);
      for (let i = 0; i < n; i++) {
        const rgb = pal[source[i] % pal.length];
        c[i * 3] = rgb[0]; c[i * 3 + 1] = rgb[1]; c[i * 3 + 2] = rgb[2];
      }
    } else {
      for (let i = 0; i < n; i++) {
        const g = 35 + 220 * Math.pow(intensity[i] / 255, 0.8);
        c[i * 3] = g; c[i * 3 + 1] = g; c[i * 3 + 2] = g * 0.94 + 10;
      }
    }
    this.points.geometry.attributes.color.needsUpdate = true;
    this.dirty = true;
    this.legend(header);
  }

  legend(header) {
    const el = $('legend');
    el.textContent = '';
    if (this.mode === 'scan') {
      header.labels.forEach((label, i) => {
        const item = document.createElement('div');
        item.className = 'item';
        const sw = document.createElement('span');
        sw.className = 'swatch';
        sw.style.background = PALETTE[i % PALETTE.length];
        item.append(sw, cell('span', label, label));
        el.append(item);
      });
      return;
    }
    const bar = document.createElement('div');
    bar.className = 'ramp';
    const ends = document.createElement('div');
    ends.className = 'ends';
    if (this.mode === 'height') {
      bar.style.background = `linear-gradient(to right, ${RAMP.map((s) =>
        `rgb(${s.map((v) => Math.round(v * 255)).join(',')})`).join(', ')})`;
      const z0 = header.centre[2];
      ends.append(cell('span', `${(this.zRange[0] + z0).toFixed(1)} m`),
                  cell('span', 'height (z)'),
                  cell('span', `${(this.zRange[1] + z0).toFixed(1)} m`));
    } else {
      bar.style.background = 'linear-gradient(to right, rgb(35,35,43), rgb(255,255,250))';
      ends.append(cell('span', 'low'), cell('span', 'intensity'), cell('span', 'high'));
    }
    el.append(bar, ends);
  }

  resetView() {
    if (this.flying) this.fly.unlock();
    this.targetAnim = null;
    this.orbit.target.set(0, 0, 0);
    const d = this.radius / Math.sin(THREE.MathUtils.degToRad(this.camera.fov / 2)) * 0.85;
    this.camera.position.set(0.55, 0.6, 0.6).normalize().multiplyScalar(d);
    this.camera.up.set(0, 1, 0);
    this.camera.lookAt(0, 0, 0);
    this.orbit.update();
    this.dirty = true;
  }

  centreOn(e) {
    if (!this.points || this.flying) return;
    const r = this.canvas.getBoundingClientRect();
    const ndc = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1,
                                  -((e.clientY - r.top) / r.height) * 2 + 1);
    this.raycaster.setFromCamera(ndc, this.camera);
    this.raycaster.params.Points.threshold = Math.max(this.points.material.size, 0.02);
    const hit = this.raycaster.intersectObject(this.points)[0];
    if (!hit) return;
    this.targetAnim = { from: this.orbit.target.clone(), to: hit.point.clone(), t: 0 };
  }

  startFlying() {
    if (!this.points) return;
    this.fly.lock();
  }

  flyStarted() {
    this.flying = true;
    this.orbit.enabled = false;
    this.targetAnim = null;
    $('fly-help').hidden = false;
    $('fly').textContent = 'Flying (Esc stops)';
  }

  flyStopped() {
    this.flying = false;
    this.keys.clear();
    const dir = new THREE.Vector3();
    this.camera.getWorldDirection(dir);
    this.orbit.target.copy(this.camera.position)
      .addScaledVector(dir, Math.min(3, Math.max(0.5, this.radius / 10)));
    this.orbit.enabled = true;
    this.orbit.update();
    $('fly-help').hidden = true;
    $('fly').textContent = 'Fly through (F)';
    this.dirty = true;
  }

  moveFly(dt) {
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

  tick() {
    const dt = this.clock.getDelta();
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

  render() {
    if (!this.edl || !this.points) {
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

function discTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = '#fff';
  g.beginPath();
  g.arc(32, 32, 31, 0, 2 * Math.PI);
  g.fill();
  return new THREE.CanvasTexture(c);
}

function ramp(t) {
  t = Math.min(1, Math.max(0, t));
  const x = t * (RAMP.length - 1);
  const i = Math.min(Math.floor(x), RAMP.length - 2);
  const f = x - i;
  return [0, 1, 2].map((j) => Math.round(255 * (RAMP[i][j] * (1 - f) + RAMP[i + 1][j] * f)));
}

function hexRgb(hex) {
  return [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));
}

// ---------------------------------------------------------------- wiring

let viewer;
try {
  viewer = new Viewer($('view'));
} catch (err) {
  $('placeholder').querySelector('.big').textContent = "This browser can't show 3D (WebGL)";
  viewer = { show() {}, setMode() {}, setPointSize() {}, resetView() {}, startFlying() {},
             points: null, edl: true, dirty: true };
}

function setPanel(visible) {
  document.body.classList.toggle('panel-hidden', !visible);
  $('expand').hidden = visible;
  if (viewer.resize) viewer.resize();
}

let dragDepth = 0;
const hasFiles = (e) => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
window.addEventListener('dragenter', (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  dragDepth++;
  $('drop-overlay').hidden = false;
});
window.addEventListener('dragleave', (e) => {
  if (!hasFiles(e)) return;
  dragDepth = Math.max(0, dragDepth - 1);
  if (!dragDepth) $('drop-overlay').hidden = true;
});
window.addEventListener('dragover', (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  e.dataTransfer.dropEffect = job.state === 'running' ? 'none' : 'copy';
});
window.addEventListener('drop', async (e) => {
  if (!hasFiles(e)) return;
  e.preventDefault();
  dragDepth = 0;
  $('drop-overlay').hidden = true;
  if (job.state === 'running') return;
  setPanel(true);
  addFiles(await filesFromDrop(e.dataTransfer));
});

$('dropzone').addEventListener('click', () => $('picker').click());
$('dropzone').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); $('picker').click(); }
});
$('picker').addEventListener('change', () => {
  addFiles([...$('picker').files].map((file) => ({ file, label: file.name })));
  $('picker').value = '';
});
$('run').addEventListener('click', runMerge);
$('cancel').addEventListener('click', () => {
  api(`jobs/${jobId}/cancel`, { method: 'POST' }).catch((err) => showError('Cancel failed', err.message));
});
$('clear').addEventListener('click', async () => {
  for (const f of [...files]) await removeFile(f);
  showError(null);
  $('result').hidden = true;
  $('progress').hidden = true;
});
$('collapse').addEventListener('click', () => setPanel(false));
$('expand').addEventListener('click', () => setPanel(true));
for (const b of document.querySelectorAll('#colour-mode button')) {
  b.addEventListener('click', () => viewer.setMode(b.dataset.mode));
}
$('point-size').addEventListener('input', (e) => viewer.setPointSize(e.target.value));
$('edl').addEventListener('change', (e) => { viewer.edl = e.target.checked; viewer.dirty = true; });
$('fly').addEventListener('click', () => viewer.startFlying());
$('reset').addEventListener('click', () => viewer.resetView());
window.addEventListener('keydown', (e) => {
  if (viewer.flying || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.target.closest && e.target.closest('input, textarea, select')) return;
  if (e.key === 'h' || e.key === 'H') setPanel(document.body.classList.contains('panel-hidden'));
  else if ((e.key === 'r' || e.key === 'R') && viewer.points) viewer.resetView();
  else if ((e.key === 'f' || e.key === 'F') && viewer.points) viewer.startFlying();
});

// A merge to show straight away (map_merge.sh --view), or this page's earlier one on reload.
(async () => {
  const m = location.hash.match(/job=([A-Za-z0-9_-]+)/);
  if (!m) return;
  try {
    const s = await (await api(`jobs/${m[1]}`)).json();
    jobId = m[1];
    job = s;
    for (const f of s.files) {
      files.push({ id: f.id, label: f.label, size: f.size, status: 'ready', progress: 1, msg: '' });
    }
    renderFiles();
    if (s.state === 'running') {
      $('progress').hidden = false;
      poll();
    } else {
      await finished(s);
    }
  } catch {
    history.replaceState(null, '', location.pathname);  // from an earlier run of the server
  }
})();
updateButtons();
