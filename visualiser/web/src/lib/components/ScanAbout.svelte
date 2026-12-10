<script lang="ts">
	// What's known about a saved scan, online or on this computer: the Info tab's Details.
	import FitTable from '#lib/components/FitTable.svelte';
	import type { ReportT, ViewHeaderT, WallsInfoT } from '#lib/types/types.ts';
	import { pointsAndSize } from '#lib/view.svelte.ts';

	let {
		merge,
		points,
		trims,
		removed = null,
		walls,
		levelled,
		header = null
	}: {
		merge: ReportT | null;
		points: number | null;
		trims: number;
		removed?: number | null; // stray points the trims removed, when known
		walls: WallsInfoT | null;
		levelled: boolean;
		header?: ViewHeaderT | null; // its view, once loaded: how big it is
	} = $props();
</script>

<section>
	<h2>Details</h2>
	{#if merge?.files?.length}
		<FitTable report={merge} />
	{/if}
	<ul>
		{#if points !== null}<li>{pointsAndSize(points, header)}</li>{/if}
		{#if trims}
			<li>
				Trimmed {trims === 1 ? 'once' : `${trims} times`}{removed !== null
					? `: ${removed.toLocaleString()} stray points removed`
					: ''}
			</li>
		{/if}
		{#if walls}
			<li>
				Walls: {walls.triangles.toLocaleString()} triangles, {Math.round(walls.spacing_m * 100)} cm detail
			</li>
		{/if}
		<li>{levelled ? 'Levelled' : 'Not levelled'}</li>
	</ul>
</section>

<style lang="scss">
	ul {
		margin: 8px 0 0;
		padding-left: 18px;
		font-size: 13px;
		line-height: 1.6;
	}
</style>
