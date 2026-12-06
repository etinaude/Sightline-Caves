<script lang="ts">
	// The 3D view and everything over it: measurements and markers, chips for what's cut away,
	// the point readout, the scale bar, tool hints, and the list of keys. Its keys work on both
	// the merge page and a saved scan's page.
	import { onMount, type Snippet } from 'svelte';
	import Overlay from '#lib/components/Overlay.svelte';
	import { BINDINGS, KEYS, typing, type KeyIdT } from '#lib/keys.ts';
	import { HINTS, tools } from '#lib/tools.svelte.ts';
	import { view } from '#lib/view.svelte.ts';
	import { formatLength } from '#lib/viewer/coords.ts';
	import { niceLength } from '#lib/viewer/screenshot.ts';

	let {
		inset,
		title,
		onerror,
		ontogglepanel,
		children
	}: {
		inset: number; // CSS px of the window the panel covers, on the left
		title: string; // what the map is called, for saved images
		onerror: (title: string, text: string) => void;
		ontogglepanel: () => void;
		children?: Snippet; // shown until there's a map
	} = $props();

	let canvas: HTMLCanvasElement;
	let help = $state(false);

	onMount(() => {
		view.attach(canvas, onerror);
		return () => view.detach();
	});

	// The picture is centred in the part of the window the panel doesn't cover.
	$effect(() => view.setLeftInset(inset));

	let chips = $derived.by(() => {
		const c = view.cuts;
		const out: { text: string; clear: () => void }[] = [];
		if (c.above !== null) {
			out.push({
				text: `Hiding above ${formatLength(c.above)}`,
				clear: () => view.setCuts({ ...c, above: null })
			});
		}
		if (c.below !== null) {
			out.push({
				text: `Hiding below ${formatLength(c.below)}`,
				clear: () => view.setCuts({ ...c, below: null })
			});
		}
		if (c.section) {
			out.push({
				text: `Cross-section, ${formatLength(c.section.thickness)} thick`,
				clear: () => view.setCuts({ ...c, section: null })
			});
		}
		return out;
	});

	let readout = $derived.by(() => {
		const h = view.hover;
		const f = view.frame;
		if (!view.readout || !h || !f) return null;
		const p = f.levelled ? f.levelledOf(h.map) : h.map;
		const height = f.height(h.map);
		const labels = view.header?.labels ?? [];
		const fit = h.fit === null || h.fit === 255 ? null : (h.fit / 254) ** 2 * 10;
		return {
			xyz: p.map((v) => v.toFixed(2)),
			frame: f.levelled ? 'levelled' : 'map frame, not levelled',
			height:
				height < 0
					? `${(-height).toFixed(2)} m below the start`
					: `${height.toFixed(2)} m above the start`,
			scan: h.source !== null && labels.length > 1 ? labels[h.source] : null,
			intensity:
				h.intensity !== null && view.header?.intensity ? `${Math.round(h.intensity * 100)}%` : null,
			fit:
				fit !== null
					? `Scans disagree by ${fit.toFixed(1)} cm`
					: h.fit === 255 && view.header?.fit
						? 'Only one scan saw this: not checked'
						: null,
			wall: h.index === null
		};
	});

	let bar = $derived(view.scale ? niceLength(view.scale, 120) : null);
	let hint = $derived.by(() => {
		if (tools.tool === 'none') return null;
		const text = HINTS[tools.tool];
		return tools.tool === 'level' ? `${tools.levelPoints.length} of 3 · ${text}` : text;
	});

	// One handler for the keys of KEYS (keys.ts).
	function keydown(e: KeyboardEvent) {
		if (view.flying || e.ctrlKey || e.metaKey || e.altKey || typing(e)) return;
		if (e.key === '[' || e.key === ']') {
			view.moveSection(e.key === ']' ? 1 : -1);
			return;
		}
		const id = BINDINGS[e.key.toLowerCase()];
		if (!id) return;
		const map = view.header !== null;
		const actions: Partial<Record<KeyIdT, () => void>> = {
			help: () => (help = !help),
			panel: ontogglepanel,
			escape: () => (help ? (help = false) : tools.escape()),
			...(map && {
				reset: () => view.resetView(),
				fly: () => view.startFlying(),
				'3d': () => view.setProjection('3d'),
				plan: () => view.setProjection('plan'),
				elevation: () => view.setProjection('elevation'),
				measure: () => tools.use('measure'),
				section: () => tools.use('section'),
				marker: () => tools.use('marker'),
				level: () => tools.use('level'),
				readout: () => view.setReadout(!view.readout),
				image: () => tools.saveImage(title),
				finish: () => tools.finish(),
				back: () => tools.back()
			})
		};
		const run = actions[id];
		if (!run) return;
		e.preventDefault();
		run();
	}
</script>

<svelte:window onkeydown={keydown} />

<canvas bind:this={canvas} style:cursor={tools.tool === 'none' ? 'auto' : 'crosshair'}></canvas>

{#if !view.header}{@render children?.()}{/if}

{#if view.header}
	<Overlay />
	<div class="top" style:left="{inset}px">
		{#each chips as chip (chip.text)}
			<span class="chip">
				{chip.text}
				<button class="small" aria-label="Show it again" title="Show it again" onclick={chip.clear}>
					×
				</button>
			</span>
		{/each}
		{#if tools.note}<span class="note" role="status">{tools.note}</span>{/if}
	</div>

	{#if readout}
		<div class="readout" style:left="{inset + 12}px">
			<button
				class="xyz"
				title="Copy the coordinates"
				onclick={() => {
					navigator.clipboard?.writeText(readout.xyz.join(', '));
					tools.say('Copied');
				}}
			>
				{readout.xyz.join('  ')}
			</button>
			<span class="muted">{readout.frame}{readout.wall ? ', on the walls' : ''}</span>
			<span>{readout.height}</span>
			{#if readout.scan}<span>Scan: {readout.scan}</span>{/if}
			{#if readout.intensity}<span>Intensity {readout.intensity}</span>{/if}
			{#if readout.fit}<span>{readout.fit}</span>{/if}
		</div>
	{/if}

	{#if bar}
		<div class="scale" aria-label="Scale">
			<span>{bar.metres} m</span>
			<div style:width="{bar.px}px"></div>
		</div>
	{/if}
{/if}

{#if view.flying}
	<div class="hint">
		Mouse to look · W A S D to move · E / Q up and down · Shift faster · scroll changes speed · Esc
		stops
	</div>
{:else if hint}
	<div class="hint" style:margin-left="{inset / 2}px">{hint}</div>
{/if}

{#if help}
	<div class="help-back" role="presentation" onclick={() => (help = false)}></div>
	<div class="help" role="dialog" aria-label="Keys">
		<h2>Keys</h2>
		<dl>
			{#each Object.entries(KEYS) as [id, k] (id)}
				{#if tools.editable || (id !== 'marker' && id !== 'level')}
					<dt><kbd>{k.keys}</kbd></dt>
					<dd>{k.what}</dd>
				{/if}
			{/each}
			<dt><kbd>Drag</kbd></dt>
			<dd>Turn · right-drag or Shift-drag pans · scroll zooms</dd>
			<dt><kbd>Double-click</kbd></dt>
			<dd>Orbit around that point</dd>
		</dl>
	</div>
{/if}

<style lang="scss">
	@use 'variables' as *;

	canvas {
		position: fixed;
		inset: 0;
		width: 100%;
		height: 100%;
		display: block;
		outline: none;
	}

	.top {
		position: fixed;
		top: 12px;
		right: 0;
		display: flex;
		justify-content: center;
		flex-wrap: wrap;
		gap: 8px;
		pointer-events: none;
		z-index: 8;
	}

	.chip,
	.note {
		pointer-events: auto;
		background: $panel;
		border: 1px solid $line;
		border-radius: 999px;
		padding: 4px 6px 4px 12px;
		display: flex;
		align-items: center;
		gap: 4px;
		font-size: 13px;
	}

	.chip {
		border-color: $warn;
	}

	.note {
		padding: 4px 12px;
		color: $text;
	}

	.readout {
		position: fixed;
		bottom: 12px;
		z-index: 8;
		background: $panel;
		border: 1px solid $line;
		border-radius: $radius;
		padding: 8px 10px;
		display: flex;
		flex-direction: column;
		gap: 2px;
		font-size: 12.5px;
		min-width: 230px;

		.xyz {
			font-family: $mono;
			font-variant-numeric: tabular-nums;
			text-align: left;
			padding: 2px 6px;
			margin: -2px -6px 2px;
		}

		.muted {
			color: $muted;
		}
	}

	.scale {
		position: fixed;
		right: 126px;
		bottom: 20px;
		z-index: 8;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 3px;
		font-size: 12px;
		text-shadow: 0 0 3px $bg;

		div {
			height: 5px;
			background: #fff;
			border: 1px solid $bg;
		}
	}

	.hint {
		position: fixed;
		bottom: 18px;
		left: 50%;
		transform: translateX(-50%);
		background: $panel;
		border: 1px solid $line;
		border-radius: 8px;
		padding: 8px 14px;
		color: $muted;
		z-index: 9;
		pointer-events: none;
		max-width: 70vw;
		text-align: center;
	}

	.help-back {
		position: fixed;
		inset: 0;
		background: rgba(0, 0, 0, 0.45);
		z-index: 30;
	}

	.help {
		position: fixed;
		top: 50%;
		left: 50%;
		transform: translate(-50%, -50%);
		background: $panel;
		border: 1px solid $line;
		border-radius: 10px;
		padding: 16px 20px;
		z-index: 31;
		max-height: 85vh;
		overflow-y: auto;

		dl {
			display: grid;
			grid-template-columns: auto 1fr;
			gap: 6px 14px;
			margin: 0;
		}

		dd {
			margin: 0;
		}
	}

	kbd {
		font-family: $mono;
		font-size: 12px;
		background: $button;
		border: 1px solid $button-line;
		border-radius: 4px;
		padding: 1px 6px;
		white-space: nowrap;
	}
</style>
