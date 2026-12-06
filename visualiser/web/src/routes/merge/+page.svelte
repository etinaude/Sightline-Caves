<script lang="ts">
	// Merge: drop scan files, merge them on the server, finish the map and explore it in 3D. Only
	// where map_merge.sh serves the page: the website says where to find it instead.
	import { onMount } from 'svelte';
	import { isLocal } from '#lib/api.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Cuts from '#lib/components/Cuts.svelte';
	import FileList from '#lib/components/FileList.svelte';
	import Finish from '#lib/components/Finish.svelte';
	import Markers from '#lib/components/Markers.svelte';
	import Nav from '#lib/components/Nav.svelte';
	import SignIn from '#lib/components/SignIn.svelte';
	import Measure from '#lib/components/Measure.svelte';
	import Panel from '#lib/components/Panel.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import Result from '#lib/components/Result.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import Viewport from '#lib/components/Viewport.svelte';
	import { filesFromDrop } from '#lib/files.ts';
	import { session } from '#lib/session.svelte.ts';
	import { view } from '#lib/view.svelte.ts';

	let panelHidden = $state(false);
	let panelWidth = $state(0);
	let dragDepth = $state(0); // files are being dragged over the window while above 0

	let title = $derived(session.finalName || 'merged map');
	const local = isLocal();

	onMount(() => {
		if (local) session.restore();
	});

	const hasFiles = (e: DragEvent) => local && [...(e.dataTransfer?.types ?? [])].includes('Files');

	async function drop(e: DragEvent) {
		if (!hasFiles(e)) return;
		e.preventDefault();
		dragDepth = 0;
		if (session.busy || !e.dataTransfer) return;
		panelHidden = false;
		session.addFiles(await filesFromDrop(e.dataTransfer));
	}
</script>

<svelte:head><title>Merge · cave mapping</title></svelte:head>

<svelte:window
	ondragenter={(e) => {
		if (!hasFiles(e)) return;
		e.preventDefault();
		dragDepth++;
	}}
	ondragleave={(e) => {
		if (hasFiles(e)) dragDepth = Math.max(0, dragDepth - 1);
	}}
	ondragover={(e) => {
		if (!hasFiles(e)) return;
		e.preventDefault();
		if (e.dataTransfer) e.dataTransfer.dropEffect = session.busy ? 'none' : 'copy';
	}}
	ondrop={drop}
/>

{#if !local}
	<main class="hosted">
		<header><Nav /><span class="grow"></span><SignIn /></header>
		<div class="away">
			<p class="big">Merging runs on the computer with the scans</p>
			<p>
				Scans are lined up, merged, trimmed and saved by <code>scripts/map_merge.sh</code> from the cave-mapping
				repository, on the computer the scanner's sessions are copied to. It opens this same page there,
				where the owner can then publish the saved scans here.
			</p>
			<p><a href="/">See the published scans</a></p>
		</div>
	</main>
{:else}
	<Viewport
		inset={panelWidth}
		{title}
		onerror={(t, x) => session.setError(t, x)}
		ontogglepanel={() => (panelHidden = !panelHidden)}
	>
		<div class="placeholder" class:full={panelHidden}>
			<p class="big">
				{view.unsupported ? "This browser can't show 3D (WebGL)" : 'Drop scan files here'}
			</p>
			<p>
				map.pcd files from slam.sh sessions, or whole session folders.<br />
				They are lined up by shape and merged into one map you can explore.
			</p>
		</div>
	</Viewport>

	{#if dragDepth > 0}
		<div class="drop-overlay"><p>Drop to add</p></div>
	{/if}

	<Panel bind:hidden={panelHidden} bind:width={panelWidth}>
		<section class="first">
			<FileList />
			<details>
				<summary>Settings</summary>
				<label>
					Minimum overlap
					<span>
						<input
							type="number"
							min="0"
							max="100"
							step="1"
							bind:value={session.settings.minOverlap}
						/>
						%
					</span>
				</label>
				<p class="hint">How much of each map must overlap the others.</p>
				<label>
					Registration voxel
					<span>
						<input
							type="number"
							min="0"
							step="0.01"
							placeholder="auto"
							bind:value={session.settings.voxel}
						/>
						m
					</span>
				</label>
				<p class="hint">Detail used to line the maps up; auto picks 5–25 cm from the maps.</p>
				<label>
					Output point spacing
					<span>
						<input type="number" min="0" step="0.005" bind:value={session.settings.resolution} />
						m
					</span>
				</label>
				<p class="hint">Points closer than this are thinned out; 0 keeps them all.</p>
			</details>
			<div class="buttons">
				<button
					class="primary"
					disabled={session.busy || session.pending || session.ready === 0}
					onclick={() => session.runMerge()}
				>
					{session.runLabel}
				</button>
				{#if session.busy}
					<button onclick={() => session.cancel()}>Cancel</button>
				{/if}
				<button
					disabled={session.busy || session.files.length === 0}
					onclick={() => session.clear()}
				>
					Clear
				</button>
			</div>
		</section>

		{#if session.progressShown}
			<section>
				<Progress progress={session.mergeBar} log={session.log} />
			</section>
		{/if}
		{#if session.error}
			<Alert title={session.error.title} text={session.error.text} scroll />
		{/if}
		{#if session.resultShown && session.job.result}
			<Result result={session.job.result} />
		{/if}
		{#if session.stage}
			<Finish stage={session.stage} />
		{/if}
		{#if view.header}
			<ViewControls header={view.header} {title} />
			<Measure />
			<Cuts />
			<Markers editable />
		{/if}
	</Panel>
{/if}

<style lang="scss">
	@use 'variables' as *;

	.hosted {
		height: 100%;
		overflow-y: auto;
		padding: 0 24px 32px;

		header {
			display: flex;
			align-items: center;
			gap: 16px;
			padding: 12px 0;
		}

		.grow {
			flex: 1;
		}
	}

	.away {
		margin: 80px auto;
		max-width: 560px;
		text-align: center;
		color: $muted;
		line-height: 1.55;

		.big {
			font-size: 22px;
			color: $text;
		}

		a {
			color: $accent;
		}
	}

	.placeholder {
		position: fixed;
		inset: 0 0 0 $panel-width;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		text-align: center;
		color: $muted;
		pointer-events: none;
		line-height: 1.5;

		&.full {
			left: 0;
		}

		.big {
			font-size: 26px;
			color: $text;
			margin: 0 0 8px;
		}
	}

	.drop-overlay {
		position: fixed;
		inset: 12px;
		border: 3px dashed $accent;
		border-radius: 14px;
		background: $accent-t;
		display: flex;
		align-items: center;
		justify-content: center;
		z-index: 20;
		pointer-events: none;

		p {
			font-size: 28px;
		}
	}

	section.first {
		border-top: 0;
		padding-top: 0;
	}

	details {
		margin-top: 10px;

		summary {
			cursor: pointer;
			color: $muted;
		}

		label {
			display: flex;
			justify-content: space-between;
			align-items: center;
			margin-top: 10px;
		}

		.hint {
			margin-top: 2px;
		}
	}
</style>
