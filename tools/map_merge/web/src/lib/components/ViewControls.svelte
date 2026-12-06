<script lang="ts">
	// How the map is drawn: colours and their legend, point size, depth shading, fly and reset.
	import Segmented from '#lib/components/Segmented.svelte';
	import type { ViewHeaderT } from '#lib/types/types.ts';
	import { HEIGHT_CSS, INTENSITY_CSS, PALETTE } from '#lib/viewer/colours.ts';
	import { view } from '#lib/view.svelte.ts';

	let { header }: { header: ViewHeaderT } = $props();

	let stats = $derived.by(() => {
		const dims = header.max.map((v, i) => (v - header.min[i]).toFixed(1)).join(' × ');
		const shown = header.shown < header.total ? ` (showing ${header.shown.toLocaleString()})` : '';
		return `${header.total.toLocaleString()} points${shown}, ${dims} m`;
	});
	let heights = $derived(view.zRange.map((z) => `${(z + header.centre[2]).toFixed(1)} m`));
</script>

<section>
	<h2>View</h2>
	<Segmented
		label="Colour by"
		value={view.mode}
		onselect={(m) => view.setMode(m)}
		options={[
			{ value: 'height', label: 'Height' },
			{ value: 'scan', label: 'Scan', disabled: header.labels.length < 2 },
			{ value: 'intensity', label: 'Intensity', disabled: !header.intensity }
		]}
	/>
	<div class="legend">
		{#if view.mode === 'scan'}
			{#each header.labels as label, i (i)}
				<div class="item">
					<span class="swatch" style:background={PALETTE[i % PALETTE.length]}></span>
					<span title={label}>{label}</span>
				</div>
			{/each}
		{:else if view.mode === 'height'}
			<div class="ramp" style:background={HEIGHT_CSS}></div>
			<div class="ends">
				<span>{heights[0]}</span><span>height (z)</span><span>{heights[1]}</span>
			</div>
		{:else}
			<div class="ramp" style:background={INTENSITY_CSS}></div>
			<div class="ends"><span>low</span><span>intensity</span><span>high</span></div>
		{/if}
	</div>
	<label class="row">
		Point size
		<input
			type="range"
			min="0"
			max="100"
			value={view.pointSize}
			oninput={(e) => view.setPointSize(Number(e.currentTarget.value))}
		/>
	</label>
	<label class="row">
		<span>
			<input
				type="checkbox"
				checked={view.edl}
				onchange={(e) => view.setEdl(e.currentTarget.checked)}
			/>
			Depth shading
		</span>
	</label>
	<div class="buttons">
		<button onclick={() => view.startFlying()}>
			{view.flying ? 'Flying (Esc stops)' : 'Fly through (F)'}
		</button>
		<button onclick={() => view.resetView()}>Reset view (R)</button>
	</div>
	<p class="hint">
		Drag to turn, right-drag to pan, scroll to zoom, double-click a point to orbit around it. H
		hides this panel.
	</p>
	<p class="hint">{stats}</p>
</section>

<style lang="scss">
	@use 'variables' as *;

	.legend {
		margin: 10px 0 4px;
		font-size: 12.5px;
	}

	.ramp {
		height: 10px;
		border-radius: 3px;
	}

	.ends {
		display: flex;
		justify-content: space-between;
		color: $muted;
		margin-top: 3px;
	}

	.item {
		display: flex;
		align-items: center;
		gap: 8px;
		margin: 3px 0;

		span:last-child {
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
	}

	.swatch {
		width: 12px;
		height: 12px;
		border-radius: 3px;
		flex: none;
	}
</style>
