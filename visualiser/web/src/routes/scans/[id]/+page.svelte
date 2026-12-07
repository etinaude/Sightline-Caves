<script lang="ts">
	// A published scan in the 3D viewer: its thinned copy, every way of looking at it, and
	// downloads of both copies (the thinned one, and every point). The owner, signed in, gets the
	// View, Info, Edit and Publish tabs, to change it here (ScanEdit); visitors see View's, and
	// Info when it has some (CloudInfo). Anyone can open a public scan; a hidden one only the owner.
	import { page } from '$app/state';
	import { untrack } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { cloud, fetchFile, pointsText } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import CloudInfo from '#lib/components/CloudInfo.svelte';
	import Markers from '#lib/components/Markers.svelte';
	import Panel from '#lib/components/Panel.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import ScanAbout from '#lib/components/ScanAbout.svelte';
	import ScanEdit from '#lib/components/ScanEdit.svelte';
	import Tools from '#lib/components/Tools.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import Viewport from '#lib/components/Viewport.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured, fbMessage, NOT_SET_UP } from '#lib/firebase.ts';
	import { hasInfo } from '#lib/info.ts';
	import { openedTab, tabFromUrl, type TabIdT, type TabT } from '#lib/tabs.ts';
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
	let tab = $state<TabIdT>(tabFromUrl('view'));

	let id = $derived(page.params.id ?? '');
	let tabs = $derived<TabT[]>(
		account.owner
			? [
					{ id: 'view', label: 'View' },
					{ id: 'info', label: 'Info' },
					{ id: 'edit', label: 'Edit' },
					{ id: 'publish', label: 'Publish' }
				]
			: scan && hasInfo(scan.info, Boolean(scan.files.entrance))
				? [
						{ id: 'view', label: 'View' },
						{ id: 'info', label: 'Info' }
					]
				: []
	);
	let shownTab = $derived(tabs.some((t) => t.id === tab) ? tab : 'view');
	let toGet = $derived(scan ? scan.files.view.size + (scan.files.mesh?.size ?? 0) : 0);
	// The small copy, and every point when it's there, labelled by their format.
	let downloads = $derived.by(() => {
		if (!scan) return [];
		const type = (name: string) => name.split('.').pop()?.toUpperCase() ?? '';
		const { small, raw } = scan.files;
		const out = [
			{ label: 'Small copy', ...small, points: scan.smallPoints, type: type(small.name) }
		];
		if (raw) out.push({ label: 'Every point', ...raw, points: scan.points, type: type(raw.name) });
		return out;
	});

	$effect(() => account.start());

	$effect(() => {
		const t = shownTab;
		untrack(() => openedTab(t, 'view'));
	});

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

<Panel bind:hidden={panelHidden} bind:width={panelWidth} {tabs} bind:tab>
	<section class="first">
		<div class="title">
			<h1>{scan?.name ?? 'Scan'}</h1>
			{#if scan && !scan.public}
				<span class="badge hidden" title="Only you can see it">Hidden</span>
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
		<Alert title="No such scan" text="It may have been deleted, or hidden by its owner." />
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

	{#if scan && shownTab === 'view'}
		<section>
			<h2>Download</h2>
			<div class="downloads">
				{#each downloads as d (d.label)}
					<a class="button" href={d.url} download title="{pointsText(d.points)}, {d.type}">
						<span>{d.label} <span class="type">{d.type}</span></span>
						<span class="size">{fmtSize(d.size)}</span>
					</a>
				{/each}
			</div>
		</section>
	{/if}

	{#if shownTab === 'view'}
		{#if view.header && scan}
			<ViewControls header={view.header} />
			<Tools />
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
		{/if}
	{/if}

	{#if scan && shownTab === 'info'}
		<CloudInfo {scan} />
	{/if}

	{#if scan && account.owner}
		<!-- Kept while another tab is open, so details being typed aren't lost. -->
		<div hidden={shownTab !== 'edit'}>
			<ScanEdit {scan} part="edit" onchange={changed} />
		</div>
		{#if shownTab === 'publish'}
			<ScanEdit {scan} part="publish" onchange={changed} />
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

	.title {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;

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

		.size,
		.type {
			color: $muted;
		}

		.type {
			font-size: 12px;
			margin-left: 4px;
		}
	}
</style>
