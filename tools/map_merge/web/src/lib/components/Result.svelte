<script lang="ts">
	// The merge's outcome: how well each file fitted, warnings, and the files written.
	import { downloadUrl } from '#lib/api.ts';
	import { session } from '#lib/session.svelte.ts';
	import type { ResultT } from '#lib/types/types.ts';

	const DOWNLOADS = ['merged.pcd', 'merged.ply', 'report.json'];

	let { result }: { result: ResultT } = $props();

	let report = $derived(result.out_dir && result.report ? result.report : null);
	let title = $derived.by(() => {
		if (report)
			return `Merged ${report.files.length} files: ${report.points.toLocaleString()} points`;
		const labels = result.labels ?? [];
		const label = labels[0] || 'the file';
		return labels.length === 1 && session.files.length > 1
			? `All the files are the same; showing ${label}`
			: `Showing ${label}`;
	});

	const pct = (x: number) => `${Math.round(x * 100)}%`;
</script>

<section>
	<h2>{title}</h2>
	{#if report}
		<table>
			<thead>
				<tr>
					<th>File</th>
					<th>Points</th>
					<th title="Share of the file lying on the files fitted before it">Overlap</th>
					<th title="Share of that overlap lying on their surfaces">Agrees</th>
					<th title="Typical distance between the overlapping surfaces">RMS</th>
				</tr>
			</thead>
			<tbody>
				{#each report.files as f (f.index)}
					<tr>
						<td title={f.label + (f.index === 0 ? ' (sets the frame)' : '')}>{f.label}</td>
						<td>{f.points_used.toLocaleString()}</td>
						{#if f.fit}
							<td>{pct(f.fit.overlap)}</td>
							<td>{pct(f.fit.agreement)}</td>
							<td>{(f.fit.rms_m * 100).toFixed(1)} cm</td>
						{:else}
							<td title="The others were fitted to this one">—</td>
							<td></td>
							<td></td>
						{/if}
					</tr>
				{/each}
			</tbody>
		</table>
	{/if}
	{#if result.warnings?.length}
		<ul class="warnings">
			{#each result.warnings as w (w)}
				<li>{w}</li>
			{/each}
		</ul>
	{/if}
	{#if report}
		<p class="path">{result.out_dir}</p>
		<div class="buttons">
			{#each DOWNLOADS as name (name)}
				<a class="button" href={downloadUrl(session.jobId ?? '', name)} download={name}>{name}</a>
			{/each}
			<button onclick={() => session.reveal('merge')}>Open folder</button>
		</div>
	{/if}
</section>

<style lang="scss">
	@use 'variables' as *;

	h2 {
		color: $ok;
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-size: 12.5px;
	}

	th,
	td {
		text-align: right;
		padding: 3px 4px;
		border-bottom: 1px solid $line;

		&:first-child {
			text-align: left;
			max-width: 130px;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
	}

	th {
		color: $muted;
		font-weight: 500;
	}

	.warnings {
		padding-left: 18px;
		color: $warn;
		font-size: 12.5px;
	}
</style>
