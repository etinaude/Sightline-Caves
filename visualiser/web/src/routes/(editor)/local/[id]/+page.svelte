<script lang="ts">
	// One scan on this computer in the 3D viewer: every way of looking at it (colours, cuts,
	// measuring, plans). The first time, its view files are made on the server (kept in a cache
	// outside the library folder). Signed in as the owner, the panel has four tabs: View; Info
	// (about the cave: its entrance, a photo, tags; kept in the scan's folder); Edit (trim, walls,
	// levelling and markers, saved as a new scan beside it: the scan itself is never changed); and
	// Publish, the Publish page, to put it in the online library. Signed out, View, and Info when
	// it has some.
	import { page } from '$app/state';
	import { onDestroy, untrack } from 'svelte';
	import { goto } from '$app/navigation';
	import { account } from '#lib/account.svelte.ts';
	import { api, apiBuffer, apiJson, message, tokenUrl } from '#lib/api.ts';
	import { cloud } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Finish from '#lib/components/Finish.svelte';
	import LocalInfo from '#lib/components/LocalInfo.svelte';
	import Markers from '#lib/components/Markers.svelte';
	import Panel from '#lib/components/Panel.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import ScanAbout from '#lib/components/ScanAbout.svelte';
	import Tools from '#lib/components/Tools.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import Viewport from '#lib/components/Viewport.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured } from '#lib/firebase.ts';
	import { hasInfo } from '#lib/info.ts';
	import { KIND_LABEL, when } from '#lib/library.svelte.ts';
	import { session } from '#lib/session.svelte.ts';
	import { NO_PUBLISHING, openedTab, tabFromUrl, type TabIdT, type TabT } from '#lib/tabs.ts';
	import { tools, type MarkerT } from '#lib/tools.svelte.ts';
	import type { AlertT, BuildT, MeshHeaderT, ScanDetailT, ViewHeaderT } from '#lib/types/types.ts';
	import { load, view } from '#lib/view.svelte.ts';

	const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

	let panelHidden = $state(false);
	let panelWidth = $state(0);
	let detail = $state.raw<ScanDetailT | null>(null);
	let build = $state.raw<BuildT | null>(null);
	let error = $state.raw<AlertT | null>(null);
	let shown = $state<string | null>(null); // the scan whose view is showing
	let editFor = $state<string | null>(null); // the scan an edit was started for
	let opening = 0; // which open() is current: another scan may be opened before one finishes
	let tab = $state<TabIdT>(tabFromUrl('view', ['view', 'info', 'edit']));

	let id = $derived(page.params.id ?? '');
	let preparing = $derived(build?.state === 'queued' || build?.state === 'running');
	let report = $derived(detail?.report ?? null);
	let merge = $derived(detail?.kind === 'final' ? (report?.merge ?? null) : report);
	let removed = $derived((report?.trims ?? []).reduce((n, t) => n + (t.removed ?? 0), 0));
	let published = $derived(detail ? cloud.fromSource(detail.folder) : undefined);
	let markers = $derived<MarkerT[]>(
		(detail?.markers_list ?? []).map((m, i) => ({
			id: i + 1,
			name: m.name,
			note: m.note ?? '',
			p: m.p
		}))
	);
	// Editing: signed in, with the scan showing and its edit started on the server.
	let canEdit = $derived(account.editing && shown === id && detail?.id === id);
	let editing = $derived(canEdit && editFor === id && session.source?.id === id);
	let tabs = $derived<TabT[]>(
		account.editing
			? [
					{ id: 'view', label: 'View' },
					{ id: 'info', label: 'Info' },
					{
						id: 'edit',
						label: 'Edit',
						disabled: detail ? !detail.viewable : false,
						title: detail && !detail.viewable ? 'It has no points to edit' : undefined
					},
					{
						id: 'publish',
						label: 'Publish',
						href: `/publish/${id}`,
						disabled: !configured || (detail ? !detail.viewable : false),
						title: configured ? undefined : NO_PUBLISHING
					}
				]
			: detail && hasInfo(detail.info, Boolean(detail.info_photo))
				? [
						{ id: 'view', label: 'View' },
						{ id: 'info', label: 'Info' }
					]
				: []
	);
	let shownTab = $derived(tabs.some((t) => t.id === tab) ? tab : 'view');

	$effect(() => {
		const scanId = id;
		untrack(() => open(scanId)); // only a new id opens it again, not what open() reads
	});

	$effect(() => {
		account.start();
		if (configured && account.ready && !cloud.loaded) cloud.refresh();
	});

	$effect(() => {
		const t = shownTab;
		untrack(() => openedTab(t, 'view'));
	});

	// Signed in with the scan showing: its edit starts when Edit is first opened, or carries on
	// from the one in hand (back from the Publish page, say). Signed out, it stops.
	$effect(() => {
		const [scanId, can, wanted] = [id, canEdit, shownTab === 'edit'];
		untrack(() => {
			const inHand = session.source?.id === scanId;
			if (can && editFor !== scanId && (wanted || inHand)) startEditing(scanId);
			else if (!can && editFor) stopEditing();
		});
	});

	// The edit is kept for coming back to; only its steps stop loading into the view.
	onDestroy(() => (session.onScreen = false));

	async function open(scanId: string) {
		const mine = ++opening;
		const current = () => mine === opening;
		detail = build = error = null;
		shown = null;
		if (editFor) stopEditing();
		try {
			const d = await apiJson<ScanDetailT>(`library/${scanId}`);
			if (!current()) return;
			detail = d;
			const scope = `scan:${scanId}`;
			view.setScope(scope, d.level);
			tools.setScope(scope, false, markers);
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
			shown = scanId;
		} catch (err) {
			if (current()) error = { title: "Couldn't open this scan", text: message(err) };
		}
	}

	// The markers get a scope of their own while editing, so ones added survive a reload.
	async function startEditing(scanId: string) {
		editFor = scanId;
		const d = detail;
		if (!d) return;
		try {
			if (!(await session.resume(scanId))) await session.edit(d);
			if (editFor !== scanId) return;
			session.onScreen = true;
			const scope = `edit:${scanId}`;
			const kept = load<{ markers?: MarkerT[] }>(scope, 'notes')?.markers;
			tools.setScope(scope, true, kept ? null : markers);
		} catch (err) {
			if (editFor === scanId) {
				editFor = null;
				error = { title: "Couldn't open it for editing", text: message(err) };
			}
		}
	}

	function stopEditing() {
		editFor = null;
		session.onScreen = false;
		session.leaveEdit();
		if (detail) tools.setScope(`scan:${detail.id}`, false, markers);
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

<Panel bind:hidden={panelHidden} bind:width={panelWidth} {tabs} bind:tab>
	<section class="first">
		<h1 title={detail?.folder}>{detail?.name ?? 'Scan'}</h1>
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
			<Progress
				progress={build.progress ?? 0}
				message={build.state === 'queued'
					? 'Waiting for another scan to finish…'
					: (build.log ?? 'Preparing the view…')}
			/>
			<div class="buttons"><button onclick={cancel}>Cancel</button></div>
		</section>
	{/if}
	{#if error}
		<Alert title={error.title} text={error.text} />
	{/if}

	{#if shownTab === 'edit'}
		{#if editing && session.stage}
			<Finish stage={session.stage} />
			<Markers editable />
		{:else if canEdit && !error}
			<section><p class="hint">Opening it for editing…</p></section>
		{/if}
	{:else if shownTab === 'info'}
		{#if detail}
			<LocalInfo
				{detail}
				editable={account.editing}
				published={configured ? published : undefined}
				onchange={(s) => detail && (detail = { ...detail, ...s, tags: s.info?.tags ?? [] })}
			/>
		{/if}
	{:else if detail}
		{#if editing && session.changed}
			<p class="edited">The view shows your edits: they're not in this scan until saved (Edit).</p>
		{/if}
		{#if view.header}
			<ViewControls header={view.header} />
			<Tools />
			{#if tools.markers.length}<Markers editable={false} />{/if}
		{/if}

		<ScanAbout
			{merge}
			points={detail.points}
			trims={report?.trims?.length ?? 0}
			removed={report?.trims?.length ? removed : null}
			walls={report?.walls ?? null}
			levelled={detail.levelled}
		/>

		{#if configured && published}
			<section class="online">
				<a href="/scans/{published.id}">
					Published{published.public ? '' : ' (hidden)'} as {published.name} ›
				</a>
			</section>
		{/if}

		<section>
			<details>
				<summary>Files <span class="n">{detail.files.length}</span></summary>
				<ul class="files">
					{#each detail.files as f (f.name)}
						<li>
							<a
								href={tokenUrl(`library/${detail.id}/file/${encodeURIComponent(f.name)}`)}
								download
							>
								{f.name}
							</a>
							<span>{fmtSize(f.size)}</span>
						</li>
					{/each}
				</ul>
				<p class="path">{detail.path}</p>
				<div class="buttons"><button onclick={reveal}>Open folder</button></div>
			</details>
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

		h1 {
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
	}

	.notes {
		margin: 8px 0 0;
		white-space: pre-wrap;
	}

	.problem {
		color: $warn;
		margin: 6px 0 0;
	}

	.online a {
		display: block;
		color: $accent;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.edited {
		margin: 0 0 12px;
		font-size: 12.5px;
		line-height: 1.45;
		color: $warn;
	}

	details summary {
		cursor: pointer;
		font-weight: 600;

		.n {
			color: $muted;
			font-weight: 400;
			margin-left: 4px;
		}
	}

	ul.files {
		list-style: none;
		padding: 0;
		margin: 8px 0;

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
