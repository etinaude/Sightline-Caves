<script lang="ts">
	// Named spots on the map (a squeeze, a sump, a survey station). Click one to fly there. On the
	// merge page they can be added, renamed and deleted, and go into the final scan; a saved scan
	// shows its own, read-only.
	import { tip } from '#lib/keys.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import { view } from '#lib/view.svelte.ts';

	let { editable }: { editable: boolean } = $props();
</script>

<section>
	<h2>Markers</h2>
	{#if editable}
		<div class="buttons">
			<button
				aria-pressed={tools.tool === 'marker'}
				class:on={tools.tool === 'marker'}
				title={tip('marker')}
				onclick={() => tools.use('marker')}
			>
				{tools.tool === 'marker' ? 'Adding (Esc stops)' : 'Add a marker'}
			</button>
		</div>
	{/if}
	{#if tools.markers.length}
		<ul>
			{#each tools.markers as m (m.id)}
				<li>
					<button
						class="small go"
						title="Go there"
						aria-label="Go to {m.name}"
						onclick={() => view.lookAt(m.p)}
					>
						◎
					</button>
					{#if editable}
						<input
							type="text"
							value={m.name}
							aria-label="Marker name"
							maxlength="60"
							onchange={(e) => tools.renameMarker(m.id, e.currentTarget.value)}
						/>
						<button
							class="small"
							title="Delete"
							aria-label="Delete {m.name}"
							onclick={() => tools.removeMarker(m.id)}
						>
							×
						</button>
					{:else}
						<button class="link" onclick={() => view.lookAt(m.p)}>{m.name}</button>
					{/if}
				</li>
			{/each}
		</ul>
		{#if editable}<p class="hint">They're saved with the final scan.</p>{/if}
	{:else}
		<p class="hint">
			{editable
				? 'Name spots on the map: a squeeze, a sump, a survey station.'
				: 'No markers were saved with this scan.'}
		</p>
	{/if}
</section>

<style lang="scss">
	@use 'variables' as *;

	ul {
		list-style: none;
		padding: 0;
		margin: 8px 0 0;
	}

	li {
		display: flex;
		align-items: center;
		gap: 4px;
		margin-bottom: 4px;

		input {
			flex: 1;
			min-width: 0;
			padding: 3px 6px;
		}
	}

	.go {
		color: $warn;
	}

	.link {
		background: transparent;
		border: 0;
		padding: 2px 4px;
		text-align: left;

		&:hover {
			text-decoration: underline;
			background: transparent;
		}
	}
</style>
