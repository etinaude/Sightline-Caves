<script lang="ts">
	// On the Publish page: what goes online with the scan from its Info tab, as saved in its folder
	// (its name, cave and notes, and about the cave), and a warning when the Info tab has changes
	// that aren't saved, so won't go.
	import { drafts } from '#lib/info.svelte.ts';
	import { knownTags } from '#lib/info.ts';
	import type { ScanDetailT } from '#lib/types/types.ts';

	let { detail }: { detail: ScanDetailT } = $props();

	let info = $derived(detail.info);
	let parts = $derived.by(() => {
		const out: string[] = [];
		if (detail.notes) out.push('the notes');
		if (detail.info_photo) out.push('the photo');
		const n = knownTags(info?.tags).length;
		if (n) out.push(`${n} tag${n > 1 ? 's' : ''}`);
		if (info?.description) out.push('the description');
		if (info?.entrance)
			out.push(
				info.entrance_online === 'exact'
					? 'the exact entrance'
					: info.entrance_online === 'none'
						? 'not the entrance (kept here)'
						: 'the entrance to about 1 km'
			);
		const f = detail.info_files.length;
		if (f) out.push(`${f} file${f > 1 ? 's' : ''}`);
		return out;
	});
</script>

<dl class="details">
	<dt>Name</dt>
	<dd>{detail.name}</dd>
	<dt>Cave</dt>
	<dd class:none={!detail.cave}>{detail.cave ?? 'not set'}</dd>
</dl>
<p class="note">
	{#if parts.length}
		With {parts.join(', ')}.
	{:else}
		Nothing else about it yet.
	{/if}
	<a href="/local/{detail.id}#tab=info">Change in Info</a>
</p>
{#if drafts.dirty(detail.id)}
	<p class="note warn">The Info tab has unsaved changes: they don’t go online until saved.</p>
{/if}

<style lang="scss">
	@use 'variables' as *;

	.details {
		display: grid;
		grid-template-columns: auto 1fr;
		gap: 2px 12px;
		margin: 10px 0 4px;
		font-size: 13px;

		dt {
			color: $muted;
		}

		dd {
			margin: 0;
			overflow-wrap: anywhere;

			&.none {
				color: $muted;
			}
		}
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
