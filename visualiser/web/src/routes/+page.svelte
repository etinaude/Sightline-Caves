<script lang="ts">
	// Scans, the home page: the online library's published scans, the public ones (the owner, signed
	// in, also sees the hidden ones and can hide or edit them). In the editor, below them, the scans
	// on this computer, and a card for making a new one; signed in, the owner edits and publishes
	// them. Each opens in the 3D viewer.
	import { onMount, tick } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { tokenUrl } from '#lib/api.ts';
	import { cloud, pointsText } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import ScanCard from '#lib/components/ScanCard.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { configured, NOT_SET_UP } from '#lib/firebase.ts';
	import { KINDS, KIND_LABEL, library, when, type SortT } from '#lib/library.svelte.ts';
	import { EDITOR, EMULATORS } from '#lib/mode.ts';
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

	let online = $derived(cloud.groups(library.search, library.sort));
	let onlineShown = $derived(online.reduce((n, g) => n + g.scans.length, 0));

	const extent = (min: number[], max: number[]) =>
		`${min.map((a, i) => (max[i] - a).toFixed(0)).join(' × ')} m`;
	const localExtent = (e: [number, number, number]) =>
		`${e.map((v) => v.toFixed(0)).join(' × ')} m`;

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

<svelte:head><title>Scans · cave mapping</title></svelte:head>

<main bind:this={main} onscroll={() => (library.scrollTop = main.scrollTop)}>
	<header>
		<h1>Cave scans</h1>
		{#if EMULATORS}<span class="emulators">Emulators: test data</span>{/if}
	</header>

	<div class="controls">
		<input
			type="search"
			placeholder="Search names, caves, notes and tags"
			aria-label="Search"
			bind:value={library.search}
		/>
		<select aria-label="Sort" bind:value={library.sort}>
			{#each SORTS as s (s.value)}
				<option value={s.value}>{s.label}</option>
			{/each}
		</select>
	</div>

	{#if configured}
		<section class="part">
			{#if EDITOR}<h2 class="part-title">Online</h2>{/if}
			{#if cloud.error}
				<Alert title="Can't list the online scans" text={cloud.error} />
			{/if}
			{#if changeError}<Alert title="Not changed" text={changeError} small />{/if}
			{#if !cloud.loaded && !cloud.error}
				<p class="loading">Loading the scans…</p>
			{:else if cloud.loaded && !cloud.error && cloud.scans.length === 0}
				<div class="empty">
					<p class="big">Nothing published yet</p>
					{#if account.owner && EDITOR}
						<p>Publish one from <a href="#local">On this computer</a>.</p>
					{/if}
				</div>
			{:else if cloud.loaded && onlineShown === 0 && cloud.scans.length}
				<p class="hint">Nothing online matches the search.</p>
			{/if}

			{#each online as g (g.title)}
				<details open>
					<summary>
						<h2>{g.title}</h2>
						<span class="n">{g.scans.length}</span>
					</summary>
					<ul>
						{#each g.scans as s (s.id)}
							<ScanCard
								href="/scans/{s.id}"
								thumb={s.files.thumb?.url}
								name={s.name}
								when={cloudWhen(s)}
								facts={[
									pointsText(s.points),
									s.files.raw ? `${fmtSize(s.files.raw.size)} raw` : null,
									extent(s.view.min, s.view.max)
								]
									.filter(Boolean)
									.join(' · ')}
								badges={cloudBadges(s)}
								tags={s.info?.tags}
								flag={s.public ? null : 'Hidden'}
								foot={account.owner}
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
										<a href="/scans/{s.id}#tab=edit">Edit</a>
									{/if}
								{/snippet}
							</ScanCard>
						{/each}
					</ul>
				</details>
			{/each}
		</section>
	{:else if !EDITOR}
		<Alert title="Can't list the scans" text={NOT_SET_UP} />
	{/if}

	{#if EDITOR}
		<section class="part" id="local">
			<h2 class="part-title">
				On this computer <span class="path" title="The library folder">{library.root}</span>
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

			{#if account.editing}
				<ul>
					<ScanCard
						href="/merge"
						plus
						name="New scan"
						when="Merge sessions or drop scan files"
						facts=""
						badges={[]}
					/>
				</ul>
			{/if}

			{#if library.error}
				<Alert title="Can't list the scans" text={library.error} />
			{:else if library.loaded && library.scans.length === 0}
				<div class="empty">
					<p class="big">No scans here yet</p>
					<p>Sessions recorded with slam.sh, and scans you save, show up here.</p>
				</div>
			{:else if library.loaded && library.shown.length === 0}
				<div class="empty"><p class="big">Nothing matches</p></div>
			{/if}

			{#each library.groups as g (g.title)}
				<details open>
					<summary>
						<h2>{g.title}</h2>
						<span class="n">{g.scans.length}</span>
					</summary>
					<ul>
						{#each g.scans as s (s.id)}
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
										<a href="/scans/{published.id}">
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
				</details>
			{/each}
		</section>
	{/if}
</main>

<style lang="scss">
	@use 'variables' as *;

	main {
		height: 100%;
		overflow-y: auto;
		padding: 0 24px 32px;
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
		color: $muted;
		margin: 24px 0;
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

	details {
		margin-top: 14px;
	}

	summary {
		display: flex;
		align-items: baseline;
		gap: 8px;
		cursor: pointer;
		padding: 6px 0;
		border-bottom: 1px solid $line;

		h2 {
			margin: 0;
		}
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
