<script lang="ts">
	// How the map is drawn: 3D, plan or elevation; points or walls; colours and their legend
	// (the height bar is height's); depth shading, point info, the scanner's path (if it was
	// saved), flying through, and playing the scan as it was recorded. The website colours by
	// height or intensity only (MODES).
	import Segmented from '#lib/components/Segmented.svelte';
	import { tip } from '#lib/keys.ts';
	import type { ViewHeaderT } from '#lib/types/types.ts';
	import { INTENSITY_CSS, NO_FIT_CSS, PALETTE, VIRIDIS_CSS } from '#lib/viewer/colours.ts';
	import { clock } from '#lib/viewer/route.ts';
	import { MODES, view } from '#lib/view.svelte.ts';

	let { header }: { header: ViewHeaderT } = $props();

	let stats = $derived.by(() => {
		const dims = header.max.map((v, i) => (v - header.min[i]).toFixed(1)).join(' × ');
		const shown = header.shown < header.total ? ` (showing ${header.shown.toLocaleString()})` : '';
		return `${header.total.toLocaleString()} points${shown}, ${dims} m`;
	});
	let fit = $derived(header.fit ?? null);
	const cm = (v: number | null) => (v === null ? '—' : `${v.toFixed(1)} cm`);
	// Playing the scan: from the start, on from where it was stopped, or again.
	let playLabel = $derived(
		view.playing
			? 'Pause'
			: view.reveal === null
				? 'Play the scan'
				: view.reveal >= 1
					? 'Play again'
					: 'Play on'
	);
	// How far through: the recording's clock with a path, else the share of the points.
	let duration = $derived(view.route ? view.route.end - view.route.start : null);
	let whereAt = $derived(
		view.revealTime !== null && duration !== null
			? `${clock(view.revealTime)} / ${clock(duration)}`
			: `${Math.round((view.reveal ?? 1) * 100)}%`
	);
	let colours = $derived(
		[
			{ value: 'height' as const, label: 'Height' },
			{
				value: 'scan' as const,
				label: 'Scan',
				disabled: header.labels.length < 2,
				title: 'Needs two or more scans'
			},
			{
				value: 'intensity' as const,
				label: 'Intensity',
				disabled: !header.intensity,
				title: 'These files have no intensity'
			},
			{
				value: 'fit' as const,
				label: 'Fit',
				disabled: !fit,
				title: 'Where the scans disagree: needs a merge of two or more'
			}
		].filter((o) => MODES.includes(o.value))
	);
</script>

<section>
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
		options={colours}
	/>
	<!-- Height's legend is the height bar, on the right of the view. -->
	{#if view.mode !== 'height'}
		<div class="legend">
			{#if view.mode === 'scan'}
				{#each header.labels as label, i (i)}
					<div class="item">
						<span class="swatch" style:background={PALETTE[i % PALETTE.length]}></span>
						<span title={label}>{label}</span>
					</div>
				{/each}
			{:else if view.mode === 'fit' && fit}
				<div class="ramp" style:background={VIRIDIS_CSS}></div>
				<div class="ends">
					<span>0</span><span>scans disagree by</span><span>
						{Math.round(view.fitMax * 100)} cm
					</span>
				</div>
				<div class="item">
					<span class="swatch" style:background={NO_FIT_CSS}></span>
					<span>not seen by two scans</span>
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
	{/if}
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
	{#if view.route}
		<label
			class="row"
			title="The line the scanner took, faint where walls hide it. Playing the scan follows it."
		>
			<span>
				<input
					type="checkbox"
					checked={view.showPath}
					onchange={(e) => view.setShowPath(e.currentTarget.checked)}
				/>
				Where the scanner went
			</span>
			<span class="hint">{clock(duration ?? 0)}</span>
		</label>
	{/if}
	<div class="buttons">
		<button onclick={() => view.startFlying()} title={tip('fly')}>
			{view.flying ? 'Flying (Esc stops)' : 'Fly through'}
		</button>
		<button
			aria-pressed={view.playing}
			onclick={() => (view.playing ? view.pause() : view.play())}
			title={view.route
				? 'The map as it was made, by the clock: the scanner walks its path, and the points appear as it scanned them, the newest brighter'
				: 'The map as it was made: its points appear in the order they were recorded, the newest brighter'}
		>
			{playLabel}
		</button>
	</div>
	{#if view.reveal !== null}
		<div class="replay">
			<input
				type="range"
				min="0"
				max="1"
				step="0.001"
				value={view.reveal}
				aria-label={view.route
					? 'How far into the recording'
					: 'How much of the scan is shown, in the order it was recorded'}
				aria-valuetext={whereAt}
				oninput={(e) => view.scrub(e.currentTarget.valueAsNumber)}
			/>
			<span class="hint" class:clock={view.route}>{whereAt}</span>
			<button onclick={() => view.showAll()}>Show all</button>
		</div>
	{/if}
	<p class="hint stats">{stats}</p>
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

	.stats {
		margin-top: 10px;
	}

	.replay {
		display: flex;
		align-items: center;
		gap: 8px;
		margin-top: 8px;

		input {
			flex: 1;
			min-width: 0;
		}

		.hint {
			width: 3em;
			text-align: right;
			font-variant-numeric: tabular-nums;

			&.clock {
				width: auto;
				white-space: nowrap;
			}
		}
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
