<script lang="ts">
	// How the map is drawn: 3D, plan or elevation; colours and their legend; point size, depth
	// shading and point info; fly, reset, a saved image and a link back to this view.
	import Segmented from '#lib/components/Segmented.svelte';
	import { tip } from '#lib/keys.ts';
	import { EDITOR } from '#lib/mode.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import type { ViewHeaderT } from '#lib/types/types.ts';
	import {
		HEIGHT_CSS,
		INTENSITY_CSS,
		NO_FIT_CSS,
		PALETTE,
		VIRIDIS_CSS
	} from '#lib/viewer/colours.ts';
	import { view } from '#lib/view.svelte.ts';

	let { header, title }: { header: ViewHeaderT; title: string } = $props();

	let stats = $derived.by(() => {
		const dims = header.max.map((v, i) => (v - header.min[i]).toFixed(1)).join(' × ');
		const shown = header.shown < header.total ? ` (showing ${header.shown.toLocaleString()})` : '';
		return `${header.total.toLocaleString()} points${shown}, ${dims} m`;
	});
	let heights = $derived(view.heights.map((h) => `${h.toFixed(1)} m`));
	let fit = $derived(header.fit ?? null);
	const cm = (v: number | null) => (v === null ? '—' : `${v.toFixed(1)} cm`);
</script>

<section>
	<h2>View</h2>
	<Segmented
		label="View from"
		value={view.projection}
		onselect={(p) => view.setProjection(p)}
		options={[
			{ value: '3d', label: '3D', title: tip('3d') },
			{ value: 'plan', label: 'Plan', title: tip('plan') },
			{ value: 'elevation', label: 'Elevation', title: tip('elevation') }
		]}
	/>
	{#if view.hasMesh}
		<div class="gap"></div>
		<Segmented
			label="Show"
			value={view.showing}
			onselect={(v) => view.setShow(v)}
			options={[
				{ value: 'points', label: 'Points' },
				{ value: 'walls', label: 'Walls' },
				{ value: 'both', label: 'Both' }
			]}
		/>
	{/if}
	<div class="gap"></div>
	<Segmented
		label="Colour by"
		value={view.mode}
		onselect={(m) => view.setMode(m)}
		options={[
			{ value: 'height', label: 'Height' },
			{
				value: 'scan',
				label: 'Scan',
				disabled: header.labels.length < 2,
				title: 'Needs two or more scans'
			},
			{
				value: 'intensity',
				label: 'Intensity',
				disabled: !header.intensity,
				title: 'These files have no intensity'
			},
			{
				value: 'fit',
				label: 'Fit',
				disabled: !fit,
				title: 'Where the scans disagree: needs a merge of two or more'
			}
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
				<span>{heights[0]}</span>
				<span>{view.frame?.levelled ? 'height above the start' : 'map z, not levelled'}</span>
				<span>{heights[1]}</span>
			</div>
		{:else if view.mode === 'fit' && fit}
			<div class="ramp" style:background={VIRIDIS_CSS}></div>
			<div class="ends">
				<span>0</span><span>where the scans disagree</span><span>
					{Math.round(view.fitMax * 100)} cm
				</span>
			</div>
			<div class="item">
				<span class="swatch" style:background={NO_FIT_CSS}></span>
				<span>grey: no overlap, so not checked</span>
			</div>
			<label class="row">
				Top of the colours
				<input
					type="range"
					min="1"
					max="10"
					step="0.5"
					value={view.fitMax * 100}
					oninput={(e) => view.setFitMax(Number(e.currentTarget.value) / 100)}
				/>
			</label>
			<table>
				<thead>
					<tr>
						<th>Scan</th>
						<th title="Half the checked points are closer than this">Median</th>
						<th title="95% of the checked points are closer than this">95%</th>
					</tr>
				</thead>
				<tbody>
					{#each fit.scans as s, i (i)}
						<tr>
							<td title={header.labels[i]}>{header.labels[i]}</td>
							<td>{cm(s.median_cm)}</td>
							<td>{cm(s.p95_cm)}</td>
						</tr>
					{/each}
				</tbody>
			</table>
			<p class="hint">Under about 2 cm is lidar noise. Grey parts weren't seen by two scans.</p>
			{#if fit.worst}
				<div class="buttons">
					<button onclick={() => fit.worst && view.lookAt(fit.worst)}>
						Show the worst spot ({cm(fit.worst_cm)})
					</button>
				</div>
			{/if}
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
	<label class="row" title={tip('readout')}>
		<span>
			<input
				type="checkbox"
				checked={view.readout}
				onchange={(e) => view.setReadout(e.currentTarget.checked)}
			/>
			Point info under the cursor
		</span>
	</label>
	<div class="buttons">
		<button onclick={() => view.startFlying()} title={tip('fly')}>
			{view.flying ? 'Flying (Esc stops)' : 'Fly through'}
		</button>
		<button onclick={() => view.resetView()} title={tip('reset')}>Reset view</button>
		<button onclick={() => tools.saveImage(title)} title={tip('image')}>Save image</button>
		<button onclick={() => tools.saveImage(title, 2)} title="At twice the screen's resolution">
			Image ×2
		</button>
		<button
			onclick={() => {
				navigator.clipboard?.writeText(location.href);
				tools.say('Link copied');
			}}
			title={EDITOR
				? 'A link to this view. It works on this computer while map_merge.sh is running.'
				: 'A link to this view, to share'}
		>
			Copy link
		</button>
	</div>
	<p class="hint">
		Drag to turn, right-drag to pan, scroll to zoom, double-click a point to orbit around it. Press
		? for the keys.
	</p>
	<p class="hint">{stats}</p>
</section>

<style lang="scss">
	@use 'variables' as *;

	.gap {
		height: 8px;
	}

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

	table {
		width: 100%;
		border-collapse: collapse;
		margin-top: 6px;
	}

	th,
	td {
		text-align: right;
		padding: 2px 4px;
		border-bottom: 1px solid $line;

		&:first-child {
			text-align: left;
			max-width: 150px;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
	}

	th {
		color: $muted;
		font-weight: 500;
	}
</style>
