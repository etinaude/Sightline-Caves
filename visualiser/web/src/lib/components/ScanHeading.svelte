<script lang="ts">
	// A scan on this computer's name, then what it is, its cave and when, for the panel's heading.
	import { KIND_LABEL, when } from '#lib/library.svelte.ts';
	import type { ScanDetailT } from '#lib/types/types.ts';

	let { detail }: { detail: ScanDetailT | null } = $props();
</script>

<h1 title={detail?.folder}>{detail?.name ?? 'Scan'}</h1>
{#if detail}
	<p class="hint">
		{[KIND_LABEL[detail.kind], detail.cave, when(detail)].filter(Boolean).join(' · ')}
	</p>
	{#if detail.problem}<p class="problem">{detail.problem}</p>{/if}
{/if}

<style lang="scss">
	@use 'variables' as *;

	.problem {
		color: $warn;
		margin: 6px 0 0;
	}
</style>
