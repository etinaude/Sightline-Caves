<script lang="ts">
	// Measuring: the tool's button and the measurements made, with copy and delete.
	import { tip } from '#lib/keys.ts';
	import { tools, type MeasureT } from '#lib/tools.svelte.ts';
	import { formatLength } from '#lib/viewer/coords.ts';

	const letter = (i: number) =>
		String.fromCharCode(65 + (i % 26)) + (i >= 26 ? Math.floor(i / 26) : '');

	function describe(m: MeasureT) {
		const l = tools.lengths(m);
		if (!l) return { text: 'one point so far', parts: '' };
		const s = l.parts[0];
		const parts =
			m.points.length === 2 && s.level !== null && s.vertical !== null
				? `${formatLength(s.level)} level, ${formatLength(Math.abs(s.vertical))} ${s.vertical >= 0 ? 'up' : 'down'}`
				: m.points.length > 2
					? `${m.points.length} points`
					: '';
		return { text: formatLength(l.total), parts };
	}
</script>

<section>
	<h2>Measure</h2>
	<div class="buttons">
		<button
			aria-pressed={tools.tool === 'measure'}
			class:on={tools.tool === 'measure'}
			title={tip('measure')}
			onclick={() => tools.use('measure')}
		>
			{tools.tool === 'measure' ? 'Measuring (Esc stops)' : 'Measure'}
		</button>
		{#if tools.measures.length}
			<button onclick={() => tools.clearMeasures()}>Clear all</button>
		{/if}
	</div>
	{#if tools.measures.length}
		<ol>
			{#each tools.measures as m, i (m.id)}
				{@const d = describe(m)}
				<li>
					<span class="name">{letter(i)}</span>
					<span class="len">{d.text}</span>
					<span class="parts">{d.parts}</span>
					<button
						class="small"
						title="Copy"
						aria-label="Copy {letter(i)}"
						onclick={() => {
							navigator.clipboard?.writeText(d.text);
							tools.say('Copied');
						}}
					>
						⧉
					</button>
					<button
						class="small"
						title="Delete"
						aria-label="Delete {letter(i)}"
						onclick={() => tools.removeMeasure(m.id)}
					>
						×
					</button>
				</li>
			{/each}
		</ol>
	{/if}
	<p class="hint">
		Distances are between points on the map, so they include the rock's roughness. For a passage's
		width, measure across a cross-section.
	</p>
</section>

<style lang="scss">
	@use 'variables' as *;

	ol {
		list-style: none;
		padding: 0;
		margin: 8px 0 0;
	}

	li {
		display: grid;
		grid-template-columns: 22px auto 1fr auto auto;
		align-items: center;
		gap: 6px;
		padding: 3px 0;
		border-bottom: 1px solid $line;
	}

	.name {
		color: $muted;
		font-weight: 600;
	}

	.len {
		font-variant-numeric: tabular-nums;
	}

	.parts {
		color: $muted;
		font-size: 12px;
	}
</style>
