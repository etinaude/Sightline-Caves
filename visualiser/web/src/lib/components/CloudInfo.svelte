<script lang="ts">
	// A published scan's Info tab, read-only for everyone: the info is changed on the computer the
	// scan was published from, so the owner is told so, with a link when that's this one.
	import { account } from '#lib/account.svelte.ts';
	import InfoView from '#lib/components/InfoView.svelte';
	import { hasOnlineInfo } from '#lib/info.ts';
	import { library } from '#lib/library.svelte.ts';
	import { EDITOR } from '#lib/mode.ts';
	import type { CloudScanT } from '#lib/types/types.ts';

	let { scan }: { scan: CloudScanT } = $props();

	let photo = $derived(scan.files.entrance?.url ?? null);
	let any = $derived(hasOnlineInfo(scan));
	let files = $derived(
		(scan.attachments ?? []).map((f) => ({ name: f.name, size: f.size, href: f.url }))
	);
	// The local scan it was published from, when it's on this computer (the editor's only).
	let source = $derived(EDITOR && scan.source ? library.inFolder(scan.source.folder) : undefined);

	$effect(() => {
		if (EDITOR && account.owner && !library.loaded) library.refresh();
	});
</script>

{#if any}
	<InfoView
		info={scan.info}
		{photo}
		approx={Boolean(scan.info?.entranceApprox)}
		notes={scan.notes}
		{files}
		noEntrance="The entrance isn't shown online."
	/>
{:else}
	<section><p class="hint gap">Nothing about the cave online yet.</p></section>
{/if}

{#if account.owner}
	<section>
		<p class="hint gap">
			Only you see this. The info (its name, cave and notes too) is changed in the editor, on the
			scan this came from: its Info tab, then <em>Update online info</em>.
		</p>
		{#if source}
			<a class="button" href="/local/{source.id}#tab=info">Change it on this computer</a>
		{/if}
	</section>
{/if}

<style>
	.gap {
		margin: 0 0 10px;
	}
</style>
