<script lang="ts">
	// One scan on this computer in the 3D viewer, view-only: every way of looking at it (colours,
	// cuts, measuring, plans, images), and nothing that changes it. The first time, its view files
	// are made on the server (kept in a cache outside the library folder). The owner can publish it
	// to the online library from here.
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { account } from '#lib/account.svelte.ts';
	import { api, apiBuffer, apiJson, message, tokenUrl } from '#lib/api.ts';
	import { cloud } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cuts from '#lib/components/Cuts.svelte';
	import Markers from '#lib/components/Markers.svelte';
	import Measure from '#lib/components/Measure.svelte';
	import Panel from '#lib/components/Panel.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import ScanAbout from '#lib/components/ScanAbout.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import Viewport from '#lib/components/Viewport.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured } from '#lib/firebase.ts';
	import { KIND_LABEL, when } from '#lib/library.svelte.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import type { AlertT, BuildT, MeshHeaderT, ScanDetailT, ViewHeaderT } from '#lib/types/types.ts';
	import { view } from '#lib/view.svelte.ts';

	const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

	let panelHidden = $state(false);
	let panelWidth = $state(0);
	let detail = $state.raw<ScanDetailT | null>(null);
	let build = $state.raw<BuildT | null>(null);
	let error = $state.raw<AlertT | null>(null);
	let opening = 0; // which open() is current: another scan may be opened before one finishes

	let id = $derived(page.params.id ?? '');
	let preparing = $derived(build?.state === 'queued' || build?.state === 'running');
	let report = $derived(detail?.report ?? null);
	let merge = $derived(detail?.kind === 'final' ? (report?.merge ?? null) : report);
	let removed = $derived((report?.trims ?? []).reduce((n, t) => n + (t.removed ?? 0), 0));
	let published = $derived(detail ? cloud.fromSource(detail.folder) : undefined);

	$effect(() => {
		open(id);
	});

	$effect(() => {
		account.start();
		if (configured && account.ready && !cloud.loaded) cloud.refresh();
	});

	async function open(scanId: string) {
		const mine = ++opening;
		const current = () => mine === opening;
		detail = build = error = null;
		try {
			const d = await apiJson<ScanDetailT>(`library/${scanId}`);
			if (!current()) return;
			detail = d;
			const scope = `scan:${scanId}`;
			view.setScope(scope, d.level);
			tools.setScope(
				scope,
				false,
				d.markers_list.map((m, i) => ({ id: i + 1, name: m.name, note: m.note ?? '', p: m.p }))
			);
			if (!d.viewable) return;
			if (!d.ready) {
				build = await apiJson<BuildT>(`library/${scanId}/prepare`, { method: 'POST' });
				while (current() && (build.state === 'queued' || build.state === 'running')) {
					await sleep(400);
					if (current()) build = await apiJson<BuildT>(`library/${scanId}/build`);
				}
				if (!current()) return;
				if (build.state !== 'done') {
					error = { title: "Couldn't prepare this scan", text: build.error ?? '' };
					return;
				}
			}
			const header = await apiJson<ViewHeaderT>(`library/${scanId}/view.json`);
			const points = await apiBuffer(`library/${scanId}/view.bin`);
			if (!current()) return;
			view.show(header, points, false);
			view.setRemoved(null);
			if (d.walls) {
				const mesh = await apiJson<MeshHeaderT>(`library/${scanId}/mesh.json`);
				const buf = await apiBuffer(`library/${scanId}/mesh.bin`);
				if (!current()) return;
				view.setMesh(mesh, buf);
				view.setShow('walls');
			} else {
				view.clearMesh();
			}
		} catch (err) {
			if (current()) error = { title: "Couldn't open this scan", text: message(err) };
		}
	}

	async function cancel() {
		await api(`library/${id}/cancel`, { method: 'POST' }).catch(() => {});
		goto('/');
	}

	async function reveal() {
		try {
			await api(`library/${id}/reveal`, { method: 'POST' });
		} catch (err) {
			error = { title: "Couldn't open the folder", text: message(err) };
		}
	}
</script>

<svelte:head><title>{detail?.name ?? 'Scan'} · cave mapping</title></svelte:head>

<Viewport
	inset={panelWidth}
	title={detail?.name ?? 'scan'}
	onerror={(title, text) => (error = { title, text })}
	ontogglepanel={() => (panelHidden = !panelHidden)}
>
	<div class="placeholder" class:full={panelHidden}>
		<p class="big">
			{view.unsupported
				? "This browser can't show 3D (WebGL)"
				: error
					? error.title
					: preparing
						? 'Preparing the view…'
						: detail && !detail.viewable
							? (detail.problem ?? 'Nothing to show')
							: 'Opening…'}
		</p>
	</div>
</Viewport>

<Panel bind:hidden={panelHidden} bind:width={panelWidth}>
	<section class="first">
		<a class="back" href="/#local">‹ All scans</a>
		<div class="title">
			<h1>{detail?.name ?? 'Scan'}</h1>
			<span class="badge" title="Nothing on this page changes the scan or its files">
				View only
			</span>
		</div>
		{#if detail}
			<p class="hint">
				{[KIND_LABEL[detail.kind], detail.cave, when(detail)].filter(Boolean).join(' · ')}
			</p>
			{#if detail.notes}<p class="notes">{detail.notes}</p>{/if}
			{#if detail.problem}<p class="problem">{detail.problem}</p>{/if}
		{/if}
	</section>

	{#if preparing && build}
		<section>
			<h2>Preparing the view</h2>
			<Progress
				progress={build.progress ?? 0}
				message={build.state === 'queued'
					? 'Waiting for another scan to finish…'
					: (build.log ?? 'Starting…')}
			/>
			<p class="hint">Only the first time: it's kept for next time.</p>
			<div class="buttons"><button onclick={cancel}>Cancel</button></div>
		</section>
	{/if}
	{#if error}
		<Alert title={error.title} text={error.text} />
	{/if}

	{#if view.header && detail}
		<ViewControls header={view.header} title={detail.name} />
		<Measure />
		<Cuts />
		{#if tools.markers.length}<Markers editable={false} />{/if}
	{/if}

	{#if detail}
		<ScanAbout
			{merge}
			points={detail.points}
			trims={report?.trims?.length ?? 0}
			removed={report?.trims?.length ? removed : null}
			walls={report?.walls ?? null}
			levelled={detail.levelled}
		/>

		{#if configured && detail.viewable}
			<section>
				<h2>Online library</h2>
				{#if published}
					<p class="hint">
						Published as <a href="/scans/{published.id}">{published.name}</a>{published.public
							? ', public.'
							: ', hidden: only you see it.'}
					</p>
				{:else}
					<p class="hint">Not published.</p>
				{/if}
				{#if account.owner}
					<div class="buttons">
						<a class="button" href="/publish/{detail.id}">
							{published ? 'Publish again…' : 'Publish…'}
						</a>
					</div>
				{/if}
			</section>
		{/if}

		<section>
			<h2>Files</h2>
			<ul class="files">
				{#each detail.files as f (f.name)}
					<li>
						<a href={tokenUrl(`library/${detail.id}/file/${encodeURIComponent(f.name)}`)} download>
							{f.name}
						</a>
						<span>{fmtSize(f.size)}</span>
					</li>
				{/each}
			</ul>
			<p class="path">{detail.path}</p>
			<div class="buttons"><button onclick={reveal}>Open folder</button></div>
		</section>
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
	}

	.notes {
		margin: 8px 0 0;
		white-space: pre-wrap;
	}

	.problem {
		color: $warn;
		margin: 6px 0 0;
	}

	.hint a {
		color: $accent;
	}

	ul.files {
		list-style: none;
		padding: 0;
		margin: 0 0 8px;

		li {
			display: flex;
			justify-content: space-between;
			gap: 8px;
			padding: 2px 0;
			font-size: 13px;
		}

		a {
			color: $accent;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}

		span {
			color: $muted;
			flex: none;
		}
	}
</style>
