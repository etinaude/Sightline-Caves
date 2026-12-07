<script lang="ts">
	// A published scan's Info tab: the same for everyone, read-only. The info is kept with the
	// scan on the computer it was published from and changed there (the editor's Info tab), so the
	// owner is told where, and in the editor given a link to it when it's on this computer.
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
	let source = $derived(
		EDITOR && scan.source ? library.scans.find((s) => s.folder === scan.source?.folder) : undefined
	);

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
