<script lang="ts">
	// What's known about a saved scan, online or on this computer: how well its merge fitted, its
	// points, trims, walls and whether it was levelled.
	import FitTable from '#lib/components/FitTable.svelte';
	import type { ReportT, WallsInfoT } from '#lib/types/types.ts';

	let {
		merge,
		points,
		trims,
		removed = null,
		walls,
		levelled
	}: {
		merge: ReportT | null;
		points: number | null;
		trims: number;
		removed?: number | null; // stray points the trims removed, when known
		walls: WallsInfoT | null;
		levelled: boolean;
	} = $props();
</script>

<section>
	<h2>About this scan</h2>
	{#if merge?.files?.length}
		<FitTable report={merge} />
	{/if}
	<ul>
		{#if points !== null}<li>{points.toLocaleString()} points</li>{/if}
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
		<li>
			{levelled
				? 'Saved level: heights are true heights'
				: "Not levelled: heights are along the map's own z"}
		</li>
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
