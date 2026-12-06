<script lang="ts">
	// A published scan in the 3D viewer: its thinned copy, every way of looking at it, and
	// downloads of both copies (the thinned one, and every point as LAZ). In the editor the owner
	// can also change it here (ScanEdit). Anyone can open a public scan; a hidden one only the
	// owner, in the editor.
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { cloud, fetchFile, pointsText } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cuts from '#lib/components/Cuts.svelte';
	import Markers from '#lib/components/Markers.svelte';
	import Measure from '#lib/components/Measure.svelte';
	import Panel from '#lib/components/Panel.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import ScanAbout from '#lib/components/ScanAbout.svelte';
	import ScanEdit from '#lib/components/ScanEdit.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import Viewport from '#lib/components/Viewport.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured, fbMessage, NOT_SET_UP } from '#lib/firebase.ts';
	import { EDITOR } from '#lib/mode.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import type { AlertT, CloudScanT } from '#lib/types/types.ts';
	import { view } from '#lib/view.svelte.ts';

	let panelHidden = $state(false);
	let panelWidth = $state(0);
	let scan = $state.raw<CloudScanT | null>(null);
	let error = $state.raw<AlertT | null>(null);
	let missing = $state(false);
	let got = $state(0); // bytes of the view downloaded so far
	let loading = $state(false);
	let opening = 0; // which open() is current: another scan may be opened before one finishes

	let id = $derived(page.params.id ?? '');
	let toGet = $derived(scan ? scan.files.view.size + (scan.files.mesh?.size ?? 0) : 0);

	$effect(() => account.start());

	// Opened once sign-in is known: a hidden scan is there only for the owner.
	$effect(() => {
		if (!configured) {
			error = { title: "Can't open this scan", text: NOT_SET_UP };
			return;
		}
		const [scanId, owner] = [id, account.owner];
		if (account.ready) untrack(() => open(scanId, owner)); // what open() reads mustn't rerun this
	});

	async function open(scanId: string, owner: boolean) {
		const mine = ++opening;
		const current = () => mine === opening;
		if (scan?.id !== scanId) scan = null;
		error = null;
		missing = false;
		try {
			const s = await cloud.get(scanId);
			if (!current()) return;
			if (!s) {
				missing = true;
				return;
			}
			const same = scan?.id === s.id && view.header;
			scan = s;
			if (same) return; // signed in or out while looking at it: nothing to load again
			const scope = `cloud:${scanId}`;
			view.setScope(scope, s.levelled ? { up: [0, 0, 1], from: 'saved' } : null);
			tools.setScope(
				scope,
				false,
				s.markers.map((m, i) => ({ id: i + 1, name: m.name, note: m.note ?? '', p: m.p }))
			);
			loading = true;
			got = 0;
			const points = await fetchFile(s.files.view.url, true, (b) => current() && (got = b));
			if (!current()) return;
			view.show({ ...s.view, labels: s.labels }, points, false);
			view.setRemoved(null);
			if (s.mesh && s.files.mesh) {
				const base = got;
				const buf = await fetchFile(s.files.mesh.url, true, (b) => current() && (got = base + b));
				if (!current()) return;
				view.setMesh(s.mesh, buf);
				view.setShow('walls');
			} else {
				view.clearMesh();
			}
		} catch (err) {
			if (!current()) return;
			if ((err as { code?: string }).code === 'permission-denied') missing = true;
			else error = { title: "Couldn't open this scan", text: fbMessage(err) };
		} finally {
			if (current()) loading = false;
		}
	}

	// The owner changed it: show the change (labels name the scans in the legend).
	function changed(s: CloudScanT) {
		const labels = s.labels.join('\n') !== scan?.labels.join('\n');
		scan = s;
		if (labels && view.header) view.relabel(s.labels);
	}
</script>

<svelte:head><title>{scan?.name ?? 'Scan'} · cave mapping</title></svelte:head>

<Viewport
	inset={panelWidth}
	title={scan?.name ?? 'scan'}
	onerror={(title, text) => (error = { title, text })}
	ontogglepanel={() => (panelHidden = !panelHidden)}
>
	<div class="placeholder" class:full={panelHidden}>
		<p class="big">
			{view.unsupported
				? "This browser can't show 3D (WebGL)"
				: error
					? error.title
					: missing
						? 'No such scan'
						: loading
							? 'Downloading the scan…'
							: 'Opening…'}
		</p>
	</div>
</Viewport>

<Panel bind:hidden={panelHidden} bind:width={panelWidth}>
	<section class="first">
		<a class="back" href="/">‹ All scans</a>
		<div class="title">
			<h1>{scan?.name ?? 'Scan'}</h1>
			{#if EDITOR}
				{#if scan && !scan.public}
					<span class="badge hidden" title="Only you can see it">Hidden</span>
				{:else if scan && account.owner}
					<span class="badge" title="Anyone can find and open it">Public</span>
				{:else}
					<span class="badge" title="Nothing on this page changes the scan">View only</span>
				{/if}
			{/if}
		</div>
		{#if scan}
			<p class="hint">
				{[scan.cave, scan.savedAt?.replace('T', ' ').slice(0, 16)].filter(Boolean).join(' · ')}
			</p>
			{#if scan.notes}<p class="notes">{scan.notes}</p>{/if}
		{/if}
	</section>

	{#if missing}
		<Alert
			title="No such scan"
			text={EDITOR
				? "It may have been deleted, or hidden by its owner. If it's yours, sign in to see it."
				: 'It may have been deleted, or hidden by its owner.'}
		/>
	{/if}
	{#if error}
		<Alert title={error.title} text={error.text} />
	{/if}
	{#if loading && scan}
		<section>
			<h2>Downloading</h2>
			<Progress
				progress={toGet ? Math.min(1, got / toGet) : 0}
				message={`${fmtSize(got)} of ${fmtSize(toGet)}`}
			/>
		</section>
	{/if}

	{#if scan}
		<section>
			<h2>Download</h2>
			<div class="downloads">
				<a class="button" href={scan.files.small.url} download>
					<span>Small copy (PLY)</span>
					<span class="size">{fmtSize(scan.files.small.size)}</span>
				</a>
				{#if scan.files.raw}
					<a class="button" href={scan.files.raw.url} download>
						<span>Every point ({scan.files.raw.name.split('.').pop()?.toUpperCase()})</span>
						<span class="size">{fmtSize(scan.files.raw.size)}</span>
					</a>
				{/if}
			</div>
			<p class="hint">
				{#if !scan.files.raw}
					It has {pointsText(scan.smallPoints)}, evenly spread: what's shown here.
					{#if scan.smallPoints < scan.points}The full scan has {pointsText(scan.points)}.{/if}
				{:else if scan.smallPoints >= scan.points}
					The scan is small, so both have all {pointsText(scan.points)}: the full copy is
					compressed, the small one quicker to open.
				{:else}
					The small copy has {pointsText(scan.smallPoints)}, evenly spread: what's shown here.
					{#if scan.files.raw}The full scan has {pointsText(scan.points)}.{/if}
				{/if}
				{#if scan.files.raw?.name.endsWith('.laz')}LAZ opens in CloudCompare, PDAL and QGIS.{/if}
			</p>
		</section>
	{/if}

	{#if view.header && scan}
		<ViewControls header={view.header} title={scan.name} />
		<Measure />
		<Cuts />
		{#if tools.markers.length}<Markers editable={false} />{/if}
	{/if}

	{#if scan}
		<ScanAbout
			merge={scan.merge}
			points={scan.points}
			trims={scan.trims}
			walls={scan.walls}
			levelled={scan.levelled}
		/>
		{#if EDITOR && account.owner}
			<ScanEdit {scan} onchange={changed} />
		{/if}
	{/if}
</Panel>

<style lang="scss">
	@use 'variables' as *;

	.placeholder {
		position: fixed;
		inset: 0 0 0 $panel-width;
		display: flex;
		align-items: center;
		justify-content: center;
		color: $muted;
		pointer-events: none;

		&.full {
			left: 0;
		}

		.big {
			font-size: 22px;
		}
	}

	section.first {
		border-top: 0;
		padding-top: 0;
	}

	.back {
		color: $muted;
		text-decoration: none;
		font-size: 13px;

		&:hover {
			color: $text;
		}
	}

	.title {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		margin-top: 8px;

		h1 {
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
	}

	.badge {
		flex: none;
		font-size: 12px;
		padding: 2px 8px;
		border-radius: 10px;
		border: 1px solid $accent;
		color: $accent;

		&.hidden {
			border-color: $warn;
			color: $warn;
		}
	}

	.notes {
		margin: 8px 0 0;
		white-space: pre-wrap;
	}

	.downloads {
		display: flex;
		flex-direction: column;
		gap: 6px;

		a {
			display: flex;
			justify-content: space-between;
			gap: 10px;
		}

		.size {
			color: $muted;
		}
	}
</style>
