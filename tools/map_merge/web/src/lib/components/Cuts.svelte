<script lang="ts">
	// Seeing inside: hide what's above or below a height (the ceiling, for a plan), and a thin
	// cross-section that slides along the passage. Chips over the view show what's hidden.
	import { tip } from '#lib/keys.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import { view } from '#lib/view.svelte.ts';

	let cuts = $derived(view.cuts);
	let section = $derived(cuts.section);
	const round = (v: number) => Math.round(v * 10) / 10;

	function height(which: 'above' | 'below', on: boolean) {
		const start = which === 'above' ? view.heights[1] : view.heights[0];
		view.setCuts({ ...cuts, [which]: on ? round(start) : null });
	}

	function setHeight(which: 'above' | 'below', value: string) {
		const v = parseFloat(value);
		if (Number.isFinite(v)) view.setCuts({ ...cuts, [which]: v });
	}
</script>

<section>
	<h2>Cut away</h2>
	{#each [['above', 'Hide above'], ['below', 'Hide below']] as const as [which, label] (which)}
		<label class="row">
			<span>
				<input
					type="checkbox"
					checked={cuts[which] !== null}
					onchange={(e) => height(which, e.currentTarget.checked)}
				/>
				{label}
			</span>
			<span>
				<input
					type="number"
					step="0.1"
					disabled={cuts[which] === null}
					value={cuts[which] ?? ''}
					aria-label="{label}, metres above the start"
					onchange={(e) => setHeight(which, e.currentTarget.value)}
				/>
				m
			</span>
		</label>
	{/each}
	<div class="buttons">
		<button
			onclick={() => view.cutCeiling()}
			title="Hide everything more than 1 m above the middle of the view"
		>
			Remove the ceiling
		</button>
	</div>

	<h3>Cross-section</h3>
	<div class="buttons">
		<button
			aria-pressed={tools.tool === 'section'}
			class:on={tools.tool === 'section'}
			title={tip('section')}
			onclick={() => tools.use('section')}
		>
			{section ? 'Place it again' : 'Place a cross-section'}
		</button>
		{#if section}
			<button onclick={() => view.faceSection()} title="Look at it face on, in an elevation">
				Face on
			</button>
			<button onclick={() => view.setCuts({ ...cuts, section: null })}>Remove</button>
		{/if}
	</div>
	{#if section}
		<label class="row">
			Thickness
			<span>
				<input
					type="number"
					min="0.05"
					max="2"
					step="0.05"
					value={section.thickness}
					onchange={(e) => {
						const v = parseFloat(e.currentTarget.value);
						if (v >= 0.05 && v <= 2) view.setSectionThickness(v);
					}}
				/>
				m
			</span>
		</label>
		<div class="buttons">
			<button onclick={() => view.moveSection(-1)} title={tip('step', 'Move back')}>◀ Move</button>
			<button onclick={() => view.moveSection(1)} title={tip('step', 'Move on')}>Move ▶</button>
			<button onclick={() => view.turnSection(15)} title="Turn 15° anticlockwise">↺ 15°</button>
			<button onclick={() => view.turnSection(-15)} title="Turn 15° clockwise">↻ 15°</button>
		</div>
	{/if}
	{#if !view.frame?.levelled}
		<p class="hint warn">The map isn't levelled, so cuts follow its tilt. Level it under Finish.</p>
	{/if}
</section>

<style lang="scss">
	@use 'variables' as *;

	.warn {
		color: $warn;
	}
</style>
