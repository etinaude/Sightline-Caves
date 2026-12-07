<script lang="ts">
	// On the Publish page: what of the scan's Info goes online with it (as saved in its folder), and
	// a warning when the Info tab has changes that aren't saved, so won't go.
	import { drafts } from '#lib/info.svelte.ts';
	import { hasInfo, knownTags } from '#lib/info.ts';
	import type { ScanDetailT } from '#lib/types/types.ts';

	let { detail }: { detail: ScanDetailT } = $props();

	let info = $derived(detail.info);
	let parts = $derived.by(() => {
		if (!info || !hasInfo(info, Boolean(detail.info_photo))) return [];
		const n = knownTags(info.tags).length;
		const out: string[] = [];
		if (detail.info_photo) out.push('the photo');
		if (n) out.push(`${n} tag${n > 1 ? 's' : ''}`);
		if (info.description) out.push('the description');
		if (info.entrance)
			out.push(
				info.entrance_online === 'exact'
					? 'the exact entrance'
					: info.entrance_online === 'none'
						? 'not the entrance (kept here)'
						: 'the entrance to about 1 km'
			);
		return out;
	});
</script>

<p class="sub">Info about the cave</p>
<p class="note">
	{#if parts.length}
		Goes with it: {parts.join(', ')}.
	{:else}
		None yet.
	{/if}
	<a href="/local/{detail.id}#tab=info">{parts.length ? 'Change' : 'Add some'} in Info</a>
</p>
{#if drafts.dirty(detail.id)}
	<p class="note warn">The Info tab has unsaved changes: they don’t go online until saved.</p>
{/if}

<style lang="scss">
	@use 'variables' as *;

	.sub {
		margin: 12px 0 4px;
		font-size: 13px;
		color: $muted;
	}

	.note {
		margin: 0;
		font-size: 13px;
		line-height: 1.45;

		a {
			color: $accent;
		}

		&.warn {
			color: $warn;
			margin-top: 4px;
		}
	}
</style>
