<script lang="ts">
	// Scans, the home page: the online library (published scans; the owner also sees the hidden
	// ones), and, when map_merge.sh serves the page, the scans on this computer, which the owner
	// can publish. Each opens in the 3D viewer, view-only.
	import { onMount, tick } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { isLocal, tokenUrl } from '#lib/api.ts';
	import { cloud, pointsText } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Nav from '#lib/components/Nav.svelte';
	import ScanCard from '#lib/components/ScanCard.svelte';
	import SignIn from '#lib/components/SignIn.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { EMULATORS, configured } from '#lib/firebase.ts';
	import { KINDS, KIND_LABEL, library, when, type SortT } from '#lib/library.svelte.ts';
	import type { CloudScanT, ScanT } from '#lib/types/types.ts';

	const local = isLocal();
	let main: HTMLElement;
	let changing = $state<string | null>(null); // a scan whose visibility is being changed
	let changeError = $state<string | null>(null);

	onMount(() => {
		account.start();
		const stop = local ? library.watch() : () => {};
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
		<Nav />
		<span class="grow"></span>
		<SignIn />
	</header>
	{#if EMULATORS}
		<p class="emulators">Emulator build: the online library here is local test data.</p>
	{/if}

	<div class="controls">
		<input
			type="search"
			placeholder="Search names, caves and notes"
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
			{#if local}
				<h2 class="part-title">Online library</h2>
				<p class="hint">
					{account.owner
						? 'Published scans: public ones anyone can see, and the hidden ones only you see.'
						: 'Published scans, which anyone can see.'}
				</p>
			{/if}
			{#if cloud.error}
				<Alert title="Can't list the online scans" text={cloud.error} />
			{/if}
			{#if changeError}<Alert title="Not changed" text={changeError} small />{/if}
			{#if !cloud.loaded && !cloud.error}
				<p class="loading">Loading the scans…</p>
			{:else if cloud.loaded && !cloud.error && cloud.scans.length === 0}
				<div class="empty">
					<p class="big">Nothing published yet</p>
					{#if account.owner && local}
						<p>Publish a scan from <a href="#local">On this computer</a> below.</p>
					{:else if account.owner}
						<p>Scans are published from the computer that has them: run scripts/map_merge.sh.</p>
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
										<a href="/scans/{s.id}#edit">Edit</a>
									{/if}
								{/snippet}
							</ScanCard>
						{/each}
					</ul>
				</details>
			{/each}
		</section>
	{:else if !local}
		<Alert
			title="The online library isn't set up"
			text="This copy of the app has no Firebase config."
		/>
	{/if}

	{#if local}
		<section class="part" id="local">
			<h2 class="part-title">On this computer</h2>
			<p class="path" title="The library folder">{library.root}</p>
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

			{#if library.error}
				<Alert title="Can't list the scans" text={library.error} />
			{:else if library.loaded && library.scans.length === 0}
				<div class="empty">
					<p class="big">No scans in {library.root || 'the library folder'} yet</p>
					<p>
						Merge some sessions on the <a href="/merge">Merge page</a> and press Save final scan. Sessions
						recorded with slam.sh show up here too.
					</p>
				</div>
			{:else if library.loaded && library.shown.length === 0}
				<div class="empty">
					<p class="big">Nothing matches</p>
					<p>Clear the search, or show more kinds of scan above.</p>
				</div>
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
		padding: 12px 0;
		z-index: 1;
	}

	.grow {
		flex: 1;
	}

	.emulators {
		margin: 0 0 10px;
		padding: 6px 10px;
		border: 1px dashed $warn;
		border-radius: $radius;
		color: $warn;
		font-size: 13px;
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
		margin: 40px auto;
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
