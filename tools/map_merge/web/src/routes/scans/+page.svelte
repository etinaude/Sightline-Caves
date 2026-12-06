<script lang="ts">
	// Scans: everything saved in the library folder, grouped by cave. Each opens in the 3D viewer,
	// view-only.
	import { onMount, tick } from 'svelte';
	import { tokenUrl } from '#lib/api.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Nav from '#lib/components/Nav.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { KINDS, KIND_LABEL, library, when, type SortT } from '#lib/library.svelte.ts';

	let main: HTMLElement;

	onMount(() => {
		const stop = library.watch();
		// Back from a scan: where the list was left.
		tick().then(() => (main.scrollTop = library.scrollTop));
		return stop;
	});

	const SORTS: { value: SortT; label: string }[] = [
		{ value: 'newest', label: 'Newest first' },
		{ value: 'oldest', label: 'Oldest first' },
		{ value: 'name', label: 'Name' },
		{ value: 'size', label: 'Largest first' },
		{ value: 'points', label: 'Most points' }
	];

	const extent = (e: [number, number, number]) => `${e.map((v) => v.toFixed(0)).join(' × ')} m`;
	const points = (n: number) =>
		n >= 1e6 ? `${(n / 1e6).toFixed(1)} M points` : `${n.toLocaleString()} points`;
</script>

<svelte:head><title>Scans · cave mapping</title></svelte:head>

<main bind:this={main} onscroll={() => (library.scrollTop = main.scrollTop)}>
	<header>
		<Nav />
		<span class="path" title="The library folder">{library.root}</span>
	</header>

	<div class="controls">
		<input
			type="search"
			placeholder="Search names, caves and notes"
			aria-label="Search"
			bind:value={library.search}
		/>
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
		<select aria-label="Sort" bind:value={library.sort}>
			{#each SORTS as s (s.value)}
				<option value={s.value}>{s.label}</option>
			{/each}
		</select>
	</div>

	{#if library.error}
		<Alert title="Can't list the scans" text={library.error} />
	{:else if library.loaded && library.scans.length === 0}
		<div class="empty">
			<p class="big">No scans in {library.root || 'the library folder'} yet</p>
			<p>
				Merge some sessions on the <a href="/">Merge page</a> and press Save final scan. Sessions recorded
				with slam.sh show up here too.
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
					<li>
						<svelte:element
							this={s.viewable ? 'a' : 'div'}
							class="card"
							href={s.viewable ? `/scans/${s.id}` : undefined}
						>
							<div class="thumb">
								{#if s.ready && s.key}
									<img
										src={tokenUrl(`library/${s.id}/thumb.png?k=${s.key}`)}
										alt="{s.name} from above"
										loading="lazy"
									/>
								{:else}
									<span>
										{s.building === 'running' || s.building === 'queued'
											? 'Making the picture…'
											: s.viewable
												? 'Opens in a moment'
												: ''}
									</span>
								{/if}
							</div>
							<div class="text">
								<h3 title={s.folder}>{s.name}</h3>
								<p class="when">{when(s)}</p>
								<p class="facts">
									{[
										s.points !== null ? points(s.points) : null,
										fmtSize(s.size),
										s.extent ? extent(s.extent) : null
									]
										.filter(Boolean)
										.join(' · ')}
								</p>
								<p class="badges">
									<span class="badge">{KIND_LABEL[s.kind]}</span>
									{#if s.scans && s.scans > 1}<span class="badge">{s.scans} scans</span>{/if}
									{#if s.walls}<span class="badge">Walls</span>{/if}
									{#if s.levelled}<span class="badge">Level</span>{/if}
									{#if s.markers}<span class="badge">
											{s.markers} marker{s.markers > 1 ? 's' : ''}
										</span>{/if}
								</p>
								{#if s.problem}<p class="problem">{s.problem}</p>{/if}
							</div>
						</svelte:element>
					</li>
				{/each}
			</ul>
		</details>
	{/each}
</main>

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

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

	.controls {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 10px;
		margin-bottom: 12px;

		input[type='search'] {
			width: 280px;
		}
	}

	.kinds {
		display: flex;
		gap: 6px;

		button {
			padding: 5px 10px;
			border-radius: 16px;
		}
	}

	.n {
		color: $muted;
		margin-left: 2px;
	}

	.empty {
		margin: 80px auto;
		max-width: 520px;
		text-align: center;
		color: $muted;
		line-height: 1.5;

		.big {
			font-size: 22px;
			color: $text;
		}

		a {
			color: $accent;
		}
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

	.card {
		display: flex;
		flex-direction: column;
		height: 100%;
		background: $item;
		border: 1px solid $line;
		border-radius: 10px;
		overflow: hidden;
		color: $text;
		text-decoration: none;
	}

	a.card {
		&:hover {
			border-color: $button-line;
			background: $button;
		}

		&:focus-visible {
			@include focus-ring;
		}
	}

	.thumb {
		aspect-ratio: 16 / 10;
		background: $field;
		display: flex;
		align-items: center;
		justify-content: center;
		color: $muted;
		font-size: 12.5px;

		img {
			width: 100%;
			height: 100%;
			object-fit: contain;
		}
	}

	.text {
		padding: 10px 12px 12px;

		h3 {
			margin: 0;
			font-size: 15px;
			color: $text;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}

		p {
			margin: 3px 0 0;
			font-size: 12.5px;
		}
	}

	.when,
	.facts {
		color: $muted;
	}

	.badges {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-top: 8px !important;
	}

	.badge {
		background: $track;
		border-radius: 4px;
		padding: 1px 6px;
		font-size: 11.5px;
	}

	.problem {
		color: $warn;
	}
</style>
