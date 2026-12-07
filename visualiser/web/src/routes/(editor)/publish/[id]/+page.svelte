<script lang="ts">
	// Publish a scan on this computer to the online library (the owner, signed in). Its two copies
	// are made here first: every point as LAZ (for downloading), and a thinned copy for the viewer,
	// shown in 3D so it can be checked; the point spacing is slid or typed. Then the owner says who
	// sees it, and publishes, with what its Info tab says (its name, cave, notes and the rest);
	// nothing is listed online until every file is up. It's the scan's Publish tab: View and Edit
	// go back to its page (an edit in hand carries on there).
	import { page } from '$app/state';
	import { onMount, untrack } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { apiJson, message, tokenUrl } from '#lib/api.ts';
	import { cloud, fetchFile, pointsText } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import InfoSummary from '#lib/components/InfoSummary.svelte';
	import Panel from '#lib/components/Panel.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import Viewport from '#lib/components/Viewport.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured, NOT_SET_UP } from '#lib/firebase.ts';
	import { savedId } from '#lib/library.svelte.ts';
	import { publisher, type FormT } from '#lib/publish.svelte.ts';
	import {
		cmText,
		estimate,
		SLIDER_MAX,
		SPACING,
		SPACING_MAX,
		SPACING_MIN,
		toSpacing
	} from '#lib/spacing.ts';
	import { session } from '#lib/session.svelte.ts';
	import { openedTab, type TabT } from '#lib/tabs.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import type { AlertT, CloudScanT, ManifestT, ScanDetailT } from '#lib/types/types.ts';
	import { view } from '#lib/view.svelte.ts';
	import { defaultSlider } from '#lib/viewer/viewer.ts';

	// Fewer points than this look coarse online (each is drawn bigger, so not sparse).
	const FEW = 10_000;
	const PARTS = [
		{ part: 'small', label: 'Small copy' },
		{ part: 'raw', label: 'Every point' },
		{ part: 'view', label: 'Viewer points' },
		{ part: 'mesh', label: 'Viewer walls' },
		{ part: 'thumb', label: 'Picture' }
	] as const;

	let panelHidden = $state(false);
	let panelWidth = $state(0);
	let detail = $state.raw<ScanDetailT | null>(null);
	let error = $state.raw<AlertT | null>(null);
	let previewError = $state<string | null>(null);
	let form = $state<FormT>({ labels: [], public: true });
	let touched = false; // the form was changed here (so isn't filled again)
	let separate = $state(false); // publish as a new scan even though it was published before
	let shownFor = ''; // the manifest the preview is of
	let slid = $state<number | null>(null); // a spacing slid or typed, not yet asked for
	let typed = $state(''); // the spacing box's text
	let typing = false; // the box has focus: what's typed there stays as typed
	let asking: ReturnType<typeof setTimeout> | undefined;

	let id = $derived(page.params.id ?? '');
	let m = $derived(publisher.scanId === id ? publisher.manifest : null);
	let before = $derived(detail ? cloud.fromSource(detail.folder) : undefined);
	let existing = $derived<CloudScanT | null>(separate ? null : (before ?? null));
	let total = $derived(m ? PARTS.reduce((n, p) => n + (m.files[p.part]?.size ?? 0), 0) : 0);
	let preparing = $derived(publisher.scanId === id && publisher.stage === 'preparing');
	let uploading = $derived(publisher.stage === 'uploading');
	let done = $derived(publisher.scanId === id && publisher.stage === 'done');
	let tabs = $derived<TabT[]>([
		{ id: 'view', label: 'View', href: `/local/${id}` },
		{ id: 'info', label: 'Info', href: `/local/${id}#tab=info` },
		{ id: 'edit', label: 'Edit', href: `/local/${id}#tab=edit`, disabled: !account.editing },
		{ id: 'publish', label: 'Publish' }
	]);
	// This scan's edit, if one is in hand: saved as a new scan (which is what to publish), or not.
	let edit = $derived.by(() => {
		if (session.source?.id !== id) return null;
		const s = session.job.saved;
		if (s) return { saved: savedId(s.dir), name: s.dir.split('/').pop() ?? '' };
		return session.changed ? { saved: null, name: '' } : null;
	});
	// The spacing shown as chosen: the one used once the copies are made; and as slid meanwhile.
	let spacing = $derived(m ? m.spacing : publisher.scanId === id ? publisher.spacing : SPACING);
	let shownSpacing = $derived(slid ?? spacing);
	let counts = $derived(new Map(m?.options.map((o) => [o.spacing, o.points]) ?? []));
	let capNote = $derived(m ? overNote(m, publisher.spacing) : null);
	// The counts made last, kept while other copies are made, to estimate from as it's slid.
	let options = $state.raw<{ list: ManifestT['options']; points: number; max: number } | null>(
		null
	);
	// The spacing to say about how many points it keeps: as slid or typed, or while it's made.
	let estimating = $derived(slid ?? (preparing ? publisher.spacing : null));
	let guess = $derived(
		estimating !== null && options ? estimate(options.list, estimating, options.points) : null
	);
	let coarse = $derived(
		m !== null &&
			m.smallPoints < FEW &&
			m.options.some((o) => o.spacing < m.spacing && o.points > m.smallPoints)
	);
	let canPublish = $derived(account.owner && Boolean(m) && !uploading && !preparing);

	$effect(() => {
		if (m) options = { list: m.options, points: m.points, max: m.smallMax };
	});

	// The box shows the spacing, but not over what's being typed in it.
	$effect(() => {
		const text = String(Number(shownSpacing.toFixed(1)));
		if (!typing) typed = text;
	});

	$effect(() => account.start());

	onMount(() => openedTab('publish', 'publish'));

	$effect(() => {
		if (configured && account.ready && (!cloud.loaded || cloud.asOwner !== account.owner))
			cloud.refresh();
	});

	$effect(() => {
		const scanId = id;
		untrack(() => open(scanId));
	});

	async function open(scanId: string) {
		detail = null;
		error = null;
		slid = null;
		options = null;
		touched = false;
		if (!configured) {
			error = { title: "Can't publish", text: NOT_SET_UP };
			return;
		}
		try {
			const d = await apiJson<ScanDetailT>(`library/${scanId}`);
			if (scanId !== id) return;
			if (!d.viewable) {
				error = { title: "This scan can't be published", text: d.problem ?? 'It has no points.' };
				return;
			}
			detail = d;
			fill(d, cloud.fromSource(d.folder) ?? null);
			const scope = `publish:${scanId}`;
			view.setScope(scope, d.level);
			tools.setScope(
				scope,
				false,
				d.markers_list.map((mk, i) => ({ id: i + 1, name: mk.name, note: mk.note ?? '', p: mk.p }))
			);
			// The copies made earlier in this tab, at the spacing they were made at, or the one it was
			// published at.
			chosen = publisher.scanId === scanId;
			spacingFrom = before?.id ?? null;
			const cm = chosen ? publisher.spacing : startSpacing(before);
			if (publisher.scanId !== scanId || publisher.stage === 'idle' || publisher.stage === 'failed')
				publisher.prepare(scanId, cm);
		} catch (err) {
			error = { title: "Couldn't open this scan", text: message(err) };
		}
	}

	// The form starts from what was published before (the merged scans' names may have been
	// changed online since), or from the scan's own report. The rest is its Info's.
	function fill(d: ScanDetailT, published: CloudScanT | null) {
		form = {
			labels: [...(published?.labels.length === d.labels.length ? published.labels : d.labels)],
			public: published?.public ?? true
		};
	}

	// Fill again once the online list arrives, unless something was changed already.
	let filledFrom: string | null = null;
	$effect(() => {
		if (!detail || !before || filledFrom === before.id) return;
		filledFrom = before.id;
		if (!touched) fill(detail, before);
	});

	// The spacing a scan was published at (older scans have a percentage instead: the default).
	const startSpacing = (s: CloudScanT | undefined) =>
		s?.spacing && toSpacing(s.spacing) === s.spacing ? s.spacing : SPACING;

	// Likewise start again from the spacing it was published at, unless one was chosen.
	let chosen = false; // a spacing was chosen here (or earlier in this tab)
	let spacingFrom: string | null = null;
	$effect(() => {
		if (!detail || !before || spacingFrom === before.id) return;
		spacingFrom = before.id;
		const cm = startSpacing(before);
		if (chosen || cm === publisher.spacing || cm === m?.spacing) return;
		if (publisher.stage === 'preparing' || publisher.stage === 'ready') untrack(() => restart(cm));
	});

	async function restart(cm: number) {
		if (publisher.stage === 'preparing') await publisher.cancelPrepare();
		if (publisher.scanId === id && !chosen) publisher.prepare(id, cm);
	}

	// Show the thinned copy as it will be seen online.
	$effect(() => {
		const manifest = m;
		if (!manifest || !detail) return;
		const asked = publisher.spacing; // the copies are named by the spacing asked for
		const key = `${id}:${asked}:${manifest.spacing}:${manifest.smallPoints}`;
		if (key === shownFor) return;
		shownFor = key;
		preview(id, asked);
	});

	async function preview(scanId: string, asked: number) {
		const manifest = m;
		if (!manifest) return;
		previewError = null;
		try {
			const at = (f: string) => tokenUrl(`library/${scanId}/publish/${f}?spacing=${asked}`);
			const points = await fetchFile(at('view.bin.gz'), true);
			if (scanId !== id) return;
			// Another spacing keeps the camera, but its points are drawn the size the website draws
			// them, from this copy's own spacing.
			const again = view.header !== null;
			view.pointSize = defaultSlider(manifest.view.spacing);
			view.show({ ...manifest.view, labels: form.labels }, points, again);
			view.setRemoved(null);
			if (manifest.mesh) {
				view.setMesh(manifest.mesh, await fetchFile(at('mesh.bin.gz'), true));
				if (!again) view.setShow('walls'); // as the website opens it
			} else view.clearMesh();
		} catch (err) {
			previewError = message(err);
		}
	}

	// Renaming the merged scans shows in the legend straight away.
	$effect(() => {
		const labels = form.labels.map((l, i) => l.trim() || detail?.labels[i] || '');
		untrack(() => {
			if (view.header && labels.length === view.header.labels.length) view.relabel(labels);
		});
	});

	// Make the copies at another spacing; any being made at the one before stop.
	async function chooseSpacing(cm: number) {
		if ((cm === publisher.spacing || cm === m?.spacing) && publisher.stage !== 'failed') return;
		chosen = true;
		if (view.showing === 'walls') view.setShow('points'); // the spacing changes the points
		if (publisher.stage === 'preparing') await publisher.cancelPrepare();
		publisher.prepare(id, cm);
	}

	// Slid or typed: shown at once, with about how many points it keeps; asked for once it rests
	// (let go, or stopped typing), as each one is a new set of copies to make.
	function slide(cm: number, wait = 0) {
		const s = toSpacing(cm);
		if (s === null) return;
		slid = s;
		clearTimeout(asking);
		asking = setTimeout(ask, wait);
	}

	function ask() {
		clearTimeout(asking);
		if (slid === null) return;
		const cm = slid;
		chooseSpacing(cm).finally(() => {
			if (slid === cm) slid = null;
		});
	}

	function typedSpacing(final: boolean) {
		const cm = toSpacing(parseFloat(typed.replace(',', '.')));
		if (cm === null) {
			if (final) typed = String(Number(shownSpacing.toFixed(1))); // back to what it is
			return;
		}
		if (final) {
			slide(cm);
			typed = String(cm);
		} else slid = cm; // the estimate follows the typing; Enter or leaving the box asks
	}

	// Why the spacing asked for wasn't used, or which are too close: they'd keep more points than
	// the viewer handles well.
	function overNote(m: ManifestT, asked: number): string | null {
		const most = `${m.smallMax / 1e6} M`;
		if (m.spacing !== asked) {
			const n = counts.get(asked);
			return `${cmText(asked)} would keep ${n ? pointsText(n) : 'too many points'}, more than the viewer takes (${most} at most), so it's ${cmText(m.spacing)}.`;
		}
		const over = m.options.filter((o) => o.points > m.smallMax).map((o) => o.spacing);
		if (!over.length) return null;
		return `${cmText(Math.max(...over))} or closer would keep over ${most} points, too many for the viewer.`;
	}

	// "13,131", "1.8 M".
	const short = (n: number) => (n >= 1e6 ? `${(n / 1e6).toFixed(1)} M` : n.toLocaleString());

	function publish() {
		if (!detail) return;
		publisher.publish(
			detail,
			{ ...form, labels: form.labels.map((l, i) => l.trim() || detail!.labels[i]) },
			existing
		);
	}
</script>

<svelte:head><title>Publish {detail?.name ?? ''} · cave mapping</title></svelte:head>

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
						? 'Making the copies…'
						: 'Opening…'}
		</p>
	</div>
</Viewport>

<Panel bind:hidden={panelHidden} bind:width={panelWidth} {tabs} tab="publish">
	<section class="first">
		<h1 title={detail?.folder}>{detail?.name ?? 'Scan'}</h1>
		<p class="hint">To the online library: its copies are made here, then uploaded.</p>
	</section>

	{#if edit}
		<section>
			{#if edit.saved}
				<p class="note">
					Your edit of it was saved as <a href="/publish/{edit.saved}">{edit.name}</a>: publish that
					one to put the edit online. This publishes the scan as it was.
				</p>
			{:else}
				<p class="note warn">
					Your edits aren't saved, so this publishes the scan as it was. To publish them, save them
					as a new scan (<a href="/local/{id}#tab=edit">Edit</a>) and publish that.
				</p>
			{/if}
		</section>
	{/if}

	{#if error}
		<Alert title={error.title} text={error.text} />
	{/if}

	{#if detail}
		{#if !account.owner}
			<section>
				<div class="buttons">
					<button class="primary" disabled={account.busy} onclick={() => account.signIn()}>
						Sign in to publish
					</button>
				</div>
			</section>
		{/if}

		<section>
			<h2 id="spacing-label">Points shown online</h2>
			<div class="spacing">
				<input
					type="range"
					min={SPACING_MIN}
					max={SLIDER_MAX}
					step="0.5"
					aria-labelledby="spacing-label"
					aria-valuetext="One point every {cmText(shownSpacing)}"
					disabled={uploading}
					value={Math.min(shownSpacing, SLIDER_MAX)}
					oninput={(e) => (slid = toSpacing(e.currentTarget.valueAsNumber))}
					onchange={(e) => slide(e.currentTarget.valueAsNumber, 400)}
				/>
				<label class="cm">
					<input
						type="text"
						inputmode="decimal"
						aria-label="Point spacing in centimetres"
						title="{SPACING_MIN} to {SPACING_MAX} cm, to the millimetre"
						disabled={uploading}
						bind:value={typed}
						onfocus={() => (typing = true)}
						oninput={() => typedSpacing(false)}
						onkeydown={(e) => {
							if (e.key === 'Enter') typedSpacing(true);
							if (e.key === 'Escape') {
								slid = null;
								typed = String(Number(spacing.toFixed(1)));
							}
						}}
						onblur={() => {
							typing = false;
							typedSpacing(true);
						}}
					/>
					cm
				</label>
			</div>
			<p class="hint">
				One point kept every {cmText(shownSpacing)}: points closer than that are thinned out. Slide,
				or type it to the millimetre ({SPACING_MIN} to {SPACING_MAX} cm).
			</p>
			{#if guess !== null && options && estimating !== m?.spacing}
				<p class={guess > options.max ? 'note warn' : 'hint'}>
					About {short(guess)} points{guess > options.max
						? `: more than the viewer takes (${options.max / 1e6} M), so a coarser spacing would be used`
						: ''}.
				</p>
			{/if}
			{#if preparing}
				<Progress
					progress={publisher.build?.progress ?? 0}
					message={publisher.build?.state === 'queued'
						? 'Waiting for another scan to finish…'
						: (publisher.build?.log ?? 'Starting…')}
				/>
				<div class="buttons"><button onclick={() => publisher.cancelPrepare()}>Cancel</button></div>
			{:else if m && (slid ?? m.spacing) === m.spacing}
				<p class="hint">Keeps {short(m.smallPoints)} of {short(m.points)} points</p>
				{#if capNote}
					<!-- A warning only when the spacing asked for couldn't be had. -->
					<p class={m.spacing === publisher.spacing ? 'hint' : 'note warn'}>{capNote}</p>
				{/if}
				{#if coarse}
					<p class="note">
						Only {m.smallPoints.toLocaleString()} points: it may look coarse online. A closer spacing
						keeps more.
					</p>
				{/if}
				{#if previewError}<Alert title="Couldn't show it" text={previewError} small />{/if}
			{:else if publisher.scanId === id && publisher.stage === 'failed' && !uploading}
				<Alert title="Couldn't make the copies" text={publisher.error ?? ''} small />
				<div class="buttons">
					<button onclick={() => publisher.prepare(id, publisher.spacing)}>Try again</button>
				</div>
			{/if}
		</section>

		<section>
			{#if before}
				<p class="note">
					Published before as <a href="/scans/{before.id}">{before.name}</a>.
					{separate
						? 'This publishes a second, separate scan.'
						: 'Publishing again replaces its files and these details.'}
				</p>
				<label class="check">
					<input type="checkbox" bind:checked={separate} disabled={uploading} />
					Publish as a separate new scan instead
				</label>
			{/if}
			<InfoSummary {detail} />
			{#if form.labels.length > 1}
				<p class="sub">Merged from</p>
				{#each form.labels as _, i (i)}
					<input
						type="text"
						class="label"
						maxlength="120"
						aria-label="Name of scan {i + 1}"
						bind:value={form.labels[i]}
						oninput={() => (touched = true)}
						disabled={uploading}
					/>
				{/each}
			{/if}
			<p class="sub">Who sees it</p>
			<Segmented
				label="Who sees it"
				options={[
					{ value: 'public', label: 'Public', title: 'Listed for everyone', disabled: uploading },
					{ value: 'hidden', label: 'Hidden', title: 'Only you see it', disabled: uploading }
				]}
				value={form.public ? 'public' : 'hidden'}
				onselect={(v) => {
					form.public = v === 'public';
					touched = true;
				}}
			/>
		</section>

		{#if m}
			<section>
				<table>
					<tbody>
						{#each PARTS as p (p.part)}
							{#if m.files[p.part]}
								<tr><td>{p.label}</td><td>{fmtSize(m.files[p.part]!.size)}</td></tr>
							{/if}
						{/each}
						<tr class="total"><td>Upload</td><td>{fmtSize(total)}</td></tr>
					</tbody>
				</table>
			</section>
		{/if}

		<section>
			{#if uploading}
				<Progress
					progress={publisher.total ? publisher.sent / publisher.total : 0}
					message={`Uploading ${publisher.current || '…'}: ${fmtSize(publisher.sent)} of ${fmtSize(publisher.total)}`}
				/>
				<div class="buttons">
					<button onclick={() => publisher.cancelUpload()}>Cancel</button>
				</div>
			{:else if done && publisher.published}
				<p class="ok">Published</p>
				<div class="buttons">
					<a class="button" href="/scans/{publisher.published}">Open it online</a>
					<a class="button" href="/">All scans</a>
				</div>
			{:else}
				{#if publisher.stage === 'failed' && publisher.error && m}
					<Alert title="Not published" text={publisher.error} small />
				{/if}
				<div class="buttons">
					<button class="primary" disabled={!canPublish} onclick={publish}>
						{publisher.stage === 'failed' && m
							? 'Publish again'
							: existing
								? 'Publish, replacing the old copy'
								: 'Publish'}
					</button>
				</div>
			{/if}
		</section>

		{#if view.header}
			<ViewControls header={view.header} />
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

		h1 {
			margin-top: 8px;
		}
	}

	.warn {
		color: $warn;
	}

	// The slider, and the box to type it in beside it.
	.spacing {
		display: flex;
		align-items: center;
		gap: 10px;

		input[type='range'] {
			flex: 1;
			min-width: 0;
		}

		.cm {
			display: flex;
			align-items: center;
			gap: 5px;
			font-size: 13px;
			color: $muted;

			input {
				width: 58px;
				padding: 4px 6px;
				text-align: right;
				font-variant-numeric: tabular-nums;
				color: $text;
			}
		}
	}

	.spacing + .hint {
		margin-top: 6px;
	}

	.check {
		display: flex;
		align-items: center;
		gap: 6px;
		margin-top: 6px;
		font-size: 13px;
	}

	.sub {
		margin: 12px 0 4px;
		font-size: 13px;
		color: $muted;
	}

	input.label {
		display: block;
		width: 100%;
		margin-top: 4px;
	}

	.note {
		margin: 0;
		font-size: 13px;
		line-height: 1.45;

		a {
			color: $accent;
		}
	}

	table {
		width: 100%;
		border-collapse: collapse;
		font-size: 13px;

		td {
			padding: 3px 0;
		}

		td:last-child {
			text-align: right;
			color: $muted;
			white-space: nowrap;
		}

		.total td {
			border-top: 1px solid $line;
			font-weight: 600;
			color: $text;
		}
	}

	.ok {
		color: $ok;
		font-weight: 600;
		margin: 0;
	}
</style>
