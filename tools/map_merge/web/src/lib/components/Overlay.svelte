<script lang="ts">
	// Lines, points and labels over the 3D view: measurements, markers, the levelling picks and
	// the point a click would land on. Re-projected from map coordinates on every frame drawn.
	import { tools } from '#lib/tools.svelte.ts';
	import { view } from '#lib/view.svelte.ts';
	import { formatLength, vec, type Vec3T } from '#lib/viewer/coords.ts';

	type PtT = { x: number; y: number } | null;

	let name = $state('');

	const letter = (i: number) =>
		String.fromCharCode(65 + (i % 26)) + (i >= 26 ? Math.floor(i / 26) : '');
	const mid = (a: PtT, b: PtT) => a && b && { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
	const path = (pts: PtT[]) =>
		pts.every(Boolean) ? pts.map((p, i) => `${i ? 'L' : 'M'}${p!.x},${p!.y}`).join(' ') : '';

	// Read frameNo so these follow the camera.
	function project(p: Vec3T): PtT {
		void view.frameNo;
		return view.viewer?.project(p) ?? null;
	}

	let measures = $derived(
		tools.measures.map((m, i) => {
			const pts = m.points.map(project);
			const l = tools.lengths(m);
			return {
				id: m.id,
				pts,
				d: path(pts),
				segments: (l?.parts ?? []).map((s, j) => ({
					at: mid(pts[j], pts[j + 1]),
					text:
						formatLength(s.length) +
						(s.level !== null && s.vertical !== null
							? `  ↔ ${s.level.toFixed(2)}  ↕ ${Math.abs(s.vertical).toFixed(2)}`
							: '')
				})),
				total: l && m.points.length > 2 ? `${letter(i)}: ${formatLength(l.total)}` : letter(i),
				end: pts.at(-1) ?? null
			};
		})
	);

	// The rubber band from the last point to the cursor.
	let band = $derived.by(() => {
		const last = tools.drawing ? tools.measures.at(-1)?.points.at(-1) : null;
		if (!last || !view.hover) return null;
		const a = project(last);
		const b = project(view.hover.map);
		return a && b && { a, b, text: formatLength(vec(last).distanceTo(vec(view.hover.map))) };
	});

	let snap = $derived(tools.tool !== 'none' && view.hover ? project(view.hover.map) : null);
	let levelPts = $derived(tools.levelPoints.map(project));
	let markers = $derived(tools.markers.map((m) => ({ id: m.id, name: m.name, at: project(m.p) })));
	let pending = $derived(tools.pending ? project(tools.pending) : null);

	function addMarker(e: SubmitEvent) {
		e.preventDefault();
		tools.addMarker(name);
		name = '';
	}
</script>

<svg aria-hidden="true">
	{#each measures as m (m.id)}
		<path class="halo" d={m.d} />
		<path d={m.d} />
		{#each m.pts as p, i (i)}
			{#if p}<circle cx={p.x} cy={p.y} r="3.5" />{/if}
		{/each}
		{#each m.segments as s, i (i)}
			{#if s.at}<text x={s.at.x + 6} y={s.at.y - 6}>{s.text}</text>{/if}
		{/each}
		{#if m.end}<text class="name" x={m.end.x + 8} y={m.end.y + 16}>{m.total}</text>{/if}
	{/each}
	{#if band}
		<line class="halo" x1={band.a.x} y1={band.a.y} x2={band.b.x} y2={band.b.y} />
		<line class="band" x1={band.a.x} y1={band.a.y} x2={band.b.x} y2={band.b.y} />
		<text x={band.b.x + 12} y={band.b.y - 10}>{band.text}</text>
	{/if}
	{#each levelPts as p, i (i)}
		{#if p}
			<circle class="level" cx={p.x} cy={p.y} r="5" />
			<text x={p.x + 8} y={p.y - 8}>{i + 1}</text>
		{/if}
	{/each}
	{#each markers as m (m.id)}
		{#if m.at}
			<circle class="marker" cx={m.at.x} cy={m.at.y} r="5" />
			<text class="name" x={m.at.x + 9} y={m.at.y + 4}>{m.name}</text>
		{/if}
	{/each}
	{#if snap}<circle class="snap" cx={snap.x} cy={snap.y} r="7" />{/if}
	{#if pending}<circle class="marker" cx={pending.x} cy={pending.y} r="5" />{/if}
</svg>

{#if pending}
	<form
		class="name-it"
		style:left="{pending.x + 12}px"
		style:top="{pending.y - 14}px"
		onsubmit={addMarker}
	>
		<!-- svelte-ignore a11y_autofocus -->
		<input
			bind:value={name}
			placeholder="Marker name"
			aria-label="Marker name"
			maxlength="60"
			autofocus
			onkeydown={(e) => {
				if (e.key === 'Escape') tools.escape();
			}}
		/>
		<button class="primary" type="submit">Add</button>
	</form>
{/if}

<style lang="scss">
	@use 'variables' as *;

	svg {
		position: fixed;
		inset: 0;
		width: 100%;
		height: 100%;
		pointer-events: none;
		z-index: 5;
	}

	path,
	line {
		fill: none;
		stroke: #fff;
		stroke-width: 2;
		stroke-linejoin: round;

		&.halo {
			stroke: rgba(13, 16, 20, 0.8);
			stroke-width: 5;
		}
	}

	line.band {
		stroke-dasharray: 6 4;
	}

	circle {
		fill: #fff;
		stroke: rgba(13, 16, 20, 0.85);
		stroke-width: 2;

		&.snap {
			fill: none;
			stroke: #fff;
			stroke-width: 2;
		}

		&.level {
			fill: $accent;
		}

		&.marker {
			fill: $warn;
		}
	}

	text {
		fill: #fff;
		font-size: 13px;
		font-weight: 600;
		paint-order: stroke;
		stroke: rgba(13, 16, 20, 0.85);
		stroke-width: 4px;
		stroke-linejoin: round;

		&.name {
			font-size: 12.5px;
		}
	}

	.name-it {
		position: fixed;
		z-index: 15;
		display: flex;
		gap: 6px;
		background: $panel;
		border: 1px solid $line;
		border-radius: $radius;
		padding: 6px;

		input {
			width: 170px;
		}
	}
</style>
