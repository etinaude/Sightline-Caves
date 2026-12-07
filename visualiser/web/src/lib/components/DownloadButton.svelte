<script lang="ts">
	// A published scan's one download, for the panel's footer: a zip of everything about it
	// (lib/download.ts), with its size. While it downloads, its progress and Cancel take the
	// button's place, and leaving the page asks first. How it went shows in the button for a few
	// seconds (so the footer keeps its height), or, if it failed, in a line under it.
	import { beforeNavigate } from '$app/navigation';
	import { onDestroy } from 'svelte';
	import Progress from '#lib/components/Progress.svelte';
	import { contents, saveZip, zipPlan, zipSize } from '#lib/download.ts';
	import { fmtSize } from '#lib/files.ts';
	import { EDITOR } from '#lib/mode.ts';
	import type { CloudScanT } from '#lib/types/types.ts';

	let { scan }: { scan: CloudScanT | null } = $props(); // null while it loads

	const SITE = (import.meta.env.VITE_SITE_URL ?? '').replace(/\/+$/, '');

	let job = $state<{ done: number; total: number } | null>(null);
	let done = $state<string | null>(null); // how the last one went: Downloaded, Cancelled
	let error = $state<string | null>(null);
	let stop: AbortController | null = null;
	let fade: ReturnType<typeof setTimeout> | undefined;
	// Focus follows the button to Cancel and back, so the keyboard doesn't lose its place.
	let main = $state<HTMLButtonElement>();
	let cancel = $state<HTMLButtonElement>();
	let keep = $state(false);

	$effect(() => {
		if (!keep) return;
		if (job) cancel?.focus();
		else if (main) {
			main.focus();
			keep = false;
		}
	});

	// Its page on the website: this site's own, or from the editor the one set up for it.
	let link = $derived(
		!scan
			? null
			: EDITOR
				? SITE && `${SITE}/scans/${scan.id}`
				: `${location.origin}/scans/${scan.id}`
	);
	let plan = $derived(scan ? zipPlan(scan, link) : null);
	let size = $derived(plan ? zipSize(plan) : null);

	function finished(text: string) {
		done = text;
		fade = setTimeout(() => (done = null), 5000);
	}

	async function start() {
		if (!scan || job) return;
		clearTimeout(fade);
		done = error = null;
		keep = document.activeElement === main;
		stop = new AbortController();
		const { signal } = stop;
		try {
			// Called at once: the Save dialog (Chrome, Edge) needs the click that started it.
			const name = await saveZip(zipPlan(scan, link), signal, (done, total) => {
				if (!signal.aborted) job = { done, total };
			});
			if (name) finished('Downloaded');
		} catch (err) {
			const message = (err as Error).message;
			if (signal.aborted) finished('Cancelled');
			// A file's own failure already says what couldn't be downloaded.
			else if (/^(Can't|Couldn't) download/.test(message)) error = message;
			else error = `Couldn't download the scan: ${message}`;
		} finally {
			job = null;
			stop = null;
		}
	}

	beforeNavigate((nav) => {
		if (!job) return;
		if (nav.type === 'leave')
			nav.cancel(); // the browser asks
		else if (confirm('Leave this page? The download will stop.')) stop?.abort();
		else nav.cancel();
	});

	onDestroy(() => {
		stop?.abort();
		clearTimeout(fade);
	});
</script>

<div class="download">
	{#if job}
		<div class="busy">
			<div>
				<Progress
					progress={job.total ? Math.min(1, job.done / job.total) : 0}
					message="Downloading {fmtSize(job.done)} of {fmtSize(job.total)}"
				/>
			</div>
			<button bind:this={cancel} onclick={() => stop?.abort()}>Cancel</button>
		</div>
	{:else}
		<button
			bind:this={main}
			class="primary"
			disabled={!plan}
			title={plan ? contents(plan) : 'Loading the scan…'}
			onclick={start}
		>
			<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
				<path d="M12 3v12M7 10l5 5 5-5M5 20h14" />
			</svg>
			<span>Download scan</span>
			<span class="size">
				{done === 'Downloaded'
					? '✓ Downloaded'
					: (done ?? (size !== null ? `zip · ${fmtSize(size)}` : ''))}
			</span>
		</button>
	{/if}
	<span class="said" role="status">
		{done === 'Downloaded' ? `Downloaded ${plan?.zip}` : done ? 'Download cancelled' : ''}
	</span>
	{#if error}
		<p class="error" role="alert">{error}</p>
	{/if}
</div>

<style lang="scss">
	@use 'variables' as *;

	.primary {
		display: flex;
		align-items: center;
		gap: 8px;
		width: 100%;
		padding: 9px 14px;

		svg {
			flex: none;
			fill: none;
			stroke: currentColor;
			stroke-width: 2.2;
			stroke-linecap: round;
			stroke-linejoin: round;
		}

		.size {
			margin-left: auto;
			font-weight: 400;
			opacity: 0.8;
		}
	}

	// As tall as the button, so the footer doesn't jump when one takes the other's place.
	.busy {
		display: grid;
		grid-template-columns: 1fr auto;
		align-items: center;
		gap: 12px;
		min-height: 40px;

		:global(.hint) {
			margin-top: 6px;
		}
	}

	// For screen readers only.
	.said {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
	}

	.error {
		margin: 8px 0 0;
		font-size: 12.5px;
		line-height: 1.45;
		color: $error;
	}
</style>
