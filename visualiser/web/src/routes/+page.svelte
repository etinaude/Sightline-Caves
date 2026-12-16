<script lang="ts">
	// The home page: the online library's scans (the hidden ones too for the owner) and, in the
	// editor, the scans on this computer.
	import { onMount, tick } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { tokenUrl } from '#lib/api.ts';
	import { cardOf, cloud, pointsText } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Loader from '#lib/components/Loader.svelte';
	import ScanCard from '#lib/components/ScanCard.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured, NOT_SET_UP } from '#lib/firebase.ts';
	import { KINDS, KIND_LABEL, library, when, type SortT } from '#lib/library.svelte.ts';
	import { EDITOR, EMULATORS } from '#lib/mode.ts';
	import { phone } from '#lib/phone.svelte.ts';
	import type { CloudScanT, ScanT } from '#lib/types/types.ts';

	let main: HTMLElement;
	let changing = $state<string | null>(null); // a scan whose visibility is being changed
	let changeError = $state<string | null>(null);

	onMount(() => {
		account.start();
		const stop = EDITOR ? library.watch() : () => {};
		// Back from a scan: where the list was left.
		tick().then(() => (main.scrollTop = library.scrollTop));
		return stop;
	});

	// Read the online list once sign-in is known, and again when the owner signs in or out.
	$effect(() => {
		if (!configured || !account.ready) return;
		if (!cloud.loaded || cloud.asOwner !== account.owner) cloud.refresh();
	});

	const SORTS: { value: SortT; label: string }[] = [
		{ value: 'newest', label: 'Newest first' },
		{ value: 'oldest', label: 'Oldest first' },
		{ value: 'name', label: 'Name' },
		{ value: 'size', label: 'Largest first' },
		{ value: 'points', label: 'Most points' }
	];

	let online = $derived(cloud.shown(library.search, library.sort));
	// About how many cards show before scrolling (a few rows of a wide window's).
	const FIRST = 8;

	const extent = (min: number[], max: number[]) =>
		`${min.map((a, i) => (max[i] - a).toFixed(0)).join(' × ')} m`;
	const localExtent = (e: [number, number, number]) =>
		`${e.map((v) => v.toFixed(0)).join(' × ')} m`;

	// In the editor a published scan opens as the scan on this computer it came from, when that's
	// here: there it can be edited, and published again.
	function opens(s: CloudScanT) {
		const local = EDITOR && s.source ? library.inFolder(s.source.folder) : undefined;
		return local ? `/local/${local.id}` : `/scans/${cloud.slugOf(s)}`;
	}

	function cloudWhen(s: CloudScanT) {
		if (s.savedAt) return s.savedAt.replace('T', ' ').slice(0, 16);
		return s.createdAt ? s.createdAt.toLocaleString(undefined, { dateStyle: 'medium' }) : '';
	}

	function cloudBadges(s: CloudScanT) {
		const b: string[] = [];
		if (s.labels.length > 1) b.push(`${s.labels.length} scans`);
		if (s.mesh) b.push('Walls');
		if (s.levelled) b.push('Level');
		if (s.markers.length) b.push(`${s.markers.length} marker${s.markers.length > 1 ? 's' : ''}`);
		return b;
	}

	function localBadges(s: ScanT) {
		const b = [KIND_LABEL[s.kind]];
		if (s.scans && s.scans > 1) b.push(`${s.scans} scans`);
		if (s.walls) b.push('Walls');
		if (s.levelled) b.push('Level');
		if (s.markers) b.push(`${s.markers} marker${s.markers > 1 ? 's' : ''}`);
		return b;
	}

	async function setPublic(s: CloudScanT, value: boolean) {
		changing = s.id;
		changeError = null;
		try {
			await cloud.update(s.id, { public: value });
		} catch (err) {
			changeError = `Couldn't change ${s.name}: ${err instanceof Error ? err.message : err}`;
		} finally {
			changing = null;
		}
	}
</script>

<svelte:head><title>Sightline Caves</title></svelte:head>

<main bind:this={main} onscroll={() => (library.scrollTop = main.scrollTop)}>
	<header>
		<h1><img src="/favicon.svg" alt="" width="32" height="32" />Sightline Caves</h1>
		{#if EMULATORS}<span class="emulators">Emulators: test data</span>{/if}
	</header>

	<div class="controls">
		<input
			type="search"
			placeholder={phone.on ? 'Search' : 'Search names, caves, notes and tags'}
			aria-label="Search"
			bind:value={library.search}
		/>
		<!-- On a phone, an icon button that opens the phone's own picker. -->
		<label class="sort">
			<svg viewBox="0 0 24 24" aria-hidden="true">
				<path d="M7 4v16M3 16l4 4 4-4M17 20V4M13 8l4-4 4 4" />
			</svg>
			<select aria-label="Sort" bind:value={library.sort}>
				{#each SORTS as s (s.value)}
					<option value={s.value}>{s.label}</option>
				{/each}
			</select>
		</label>
	</div>

	{#if configured}
		<section class="part">
			{#if EDITOR}<h2 class="part-title">Online</h2>{/if}
			{#if cloud.error}
				<Alert title="Can't list the online scans" text={cloud.error} />
			{/if}
			{#if changeError}<Alert title="Not changed" text={changeError} small />{/if}
			{#if !cloud.loaded && !cloud.error}
				<div class="loading"><Loader text="Loading the scans…" /></div>
			{:else if cloud.loaded && !cloud.error && cloud.scans.length === 0}
				<div class="empty">
					<p class="big">Nothing published yet</p>
					{#if account.owner && EDITOR}
						<p>Publish one from <a href="#local">This computer</a>.</p>
					{/if}
				</div>
			{:else if cloud.loaded && online.length === 0 && cloud.scans.length}
				<p class="hint">Nothing online matches the search.</p>
			{/if}

			{#if online.length}
				<ul>
					{#each online as s, i (s.id)}
						{@const { source, card } = cardOf(s)}
						<ScanCard
							href={opens(s)}
							thumb={(card ?? source)?.url}
							sharp={card && source && card.size < source.size ? source.url : null}
							photo={Boolean(s.files.cover)}
							first={i < FIRST}
							name={s.name}
							when={cloudWhen(s)}
							facts={[
								pointsText(s.points),
								s.files.raw && !phone.on ? `${fmtSize(s.files.raw.size)} raw` : null,
								extent(s.view.min, s.view.max)
							]
								.filter(Boolean)
								.join(' · ')}
							badges={cloudBadges(s)}
							tags={s.info?.tags}
							flag={s.public ? null : 'Hidden'}
							foot={account.owner && !phone.on}
						>
							{#snippet children()}
								{#if account.owner}
									<label class="toggle" title="Public scans are listed for everyone">
										<input
											type="checkbox"
											checked={s.public}
											disabled={changing === s.id}
											onchange={(e) => setPublic(s, e.currentTarget.checked)}
										/>
										Public
									</label>
									<span class="grow"></span>
									<a href="{opens(s)}#tab=edit">Edit</a>
								{/if}
							{/snippet}
						</ScanCard>
					{/each}
				</ul>
			{/if}
		</section>
	{:else if !EDITOR}
		<Alert title="Can't list the scans" text={NOT_SET_UP} />
	{/if}

	{#if EDITOR}
		<section class="part" id="local">
			<h2 class="part-title">
				This computer <span class="path" title="The library folder">{library.root}</span>
			</h2>
			<div class="kinds" role="group" aria-label="Show">
				{#each KINDS as k (k.kind)}
					<button
						class:on={library.kinds.includes(k.kind)}
						aria-pressed={library.kinds.includes(k.kind)}
						onclick={() => library.toggle(k.kind)}
					>
						{k.label} <span class="n">{library.count(k.kind)}</span>
					</button>
				{/each}
			</div>

			{#if account.editing || library.shown.length}
				<ul>
					{#if account.editing}
						<ScanCard
							href="/merge"
							plus
							name="New scan"
							when="Merge sessions or drop scan files"
							facts=""
							badges={[]}
						/>
					{/if}
					{#each library.shown as s (s.id)}
						{@const published = cloud.fromSource(s.folder)}
						<ScanCard
							href={s.viewable ? `/local/${s.id}` : undefined}
							thumb={s.ready && s.key ? tokenUrl(`library/${s.id}/thumb.png?k=${s.key}`) : null}
							placeholder={s.building === 'running' || s.building === 'queued'
								? 'Making the picture…'
								: s.viewable
									? 'Opens in a moment'
									: ''}
							name={s.name}
							title={s.folder}
							when={when(s)}
							facts={[
								s.points !== null ? pointsText(s.points) : null,
								fmtSize(s.size),
								s.extent ? localExtent(s.extent) : null
							]
								.filter(Boolean)
								.join(' · ')}
							badges={localBadges(s)}
							tags={s.tags}
							problem={s.problem}
							foot={Boolean(published) || (configured && s.viewable)}
						>
							{#snippet children()}
								{#if published}
									<a href="/scans/{cloud.slugOf(published)}">
										Published{published.public ? '' : ' (hidden)'} ›
									</a>
								{:else if configured && s.viewable}
									{#if account.owner}
										<a href="/publish/{s.id}">Publish…</a>
									{:else}
										<span class="muted">Not published</span>
									{/if}
								{/if}
							{/snippet}
						</ScanCard>
					{/each}
				</ul>
			{/if}

			{#if library.error}
				<Alert title="Can't list the scans" text={library.error} />
			{:else if library.loaded && library.scans.length === 0}
				<div class="empty">
					<p class="big">No scans here yet</p>
					<p>Processed sessions (./run.sh process) and scans you save show up here.</p>
				</div>
			{:else if library.loaded && library.shown.length === 0}
				<div class="empty"><p class="big">Nothing matches</p></div>
			{/if}
		</section>
	{/if}
</main>

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

	main {
		height: 100%;
		overflow-y: auto;
		padding: 0 24px 32px;

		@include phone {
			padding: 0 16px calc(24px + env(safe-area-inset-bottom));
		}
	}

	header {
		display: flex;
		align-items: center;
		gap: 16px;
		position: sticky;
		top: 0;
		background: $bg;
		// Room on the right for the avatar, fixed in the corner over it.
		padding: 14px 200px 12px 0;
		min-height: 60px;
		z-index: 1;

		h1 {
			font-size: 20px;
			display: flex;
			align-items: center;
			gap: 8px;
		}

		// The title scrolls away; the search row under it stays.
		@include phone {
			position: static;
			padding: calc(12px + env(safe-area-inset-top)) 0 8px;
			min-height: 0;

			h1 {
				font-size: 24px;
			}
		}
	}

	.grow {
		flex: 1;
	}

	.emulators {
		padding: 2px 8px;
		border: 1px dashed $warn;
		border-radius: $radius;
		color: $warn;
		font-size: 12px;
	}

	.path {
		font-size: 12.5px;
		font-weight: 400;
		color: $muted;
		margin-left: 8px;
		font-family: $mono;
	}

	.controls {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px;
		margin-bottom: 4px;

		input[type='search'] {
			width: 280px;
		}

		// Search and sort stay in reach under the title as the list scrolls.
		@include phone {
			position: sticky;
			top: 0;
			z-index: 1;
			flex-wrap: nowrap;
			gap: 8px;
			margin: 0 -16px;
			padding: 4px 16px 10px;
			background: $bg;

			// 16 px, or the phone zooms in on the field.
			input[type='search'] {
				flex: 1;
				min-width: 0;
				height: 44px;
				font-size: 16px;
				padding: 0 14px;
				border-radius: 22px;
			}
		}
	}

	.sort svg {
		display: none;
	}

	.sort {
		@include phone {
			position: relative;
			flex: none;
			display: grid;
			place-items: center;
			width: 44px;
			height: 44px;
			border-radius: 50%;
			background: $button;
			border: 1px solid $button-line;

			&:focus-within {
				@include focus-ring;
			}

			svg {
				display: block;
				width: 20px;
				height: 20px;
				fill: none;
				stroke: $text;
				stroke-width: 2;
				stroke-linecap: round;
				stroke-linejoin: round;
			}

			select {
				position: absolute;
				inset: 0;
				opacity: 0;
				font-size: 16px;
			}
		}
	}

	section.part {
		border-top: 0;
		padding: 8px 0 16px;
	}

	.part-title {
		font-size: 18px;
		margin: 14px 0 0;
	}

	.kinds {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
		margin-top: 8px;

		button {
			padding: 5px 10px;
			border-radius: 16px;
		}
	}

	.n,
	.muted {
		color: $muted;
	}

	.n {
		margin-left: 2px;
	}

	.loading {
		margin: 48px 0;
	}

	.empty {
		margin: 28px auto;
		max-width: 520px;
		text-align: center;
		color: $muted;
		line-height: 1.5;

		.big {
			font-size: 22px;
			color: $text;
		}
	}

	a {
		color: $accent;
	}

	ul {
		list-style: none;
		padding: 0;
		margin: 12px 0 0;
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
		gap: 14px;
	}

	.toggle {
		display: flex;
		align-items: center;
		gap: 6px;
		cursor: pointer;
	}
</style>
