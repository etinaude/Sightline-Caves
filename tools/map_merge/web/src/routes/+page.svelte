<script lang="ts">
	// Scan merge: drop scan files, merge them on the server, finish the map and explore it in 3D.
	import { onMount } from 'svelte';
	import Alert from '#lib/components/Alert.svelte';
	import FileList from '#lib/components/FileList.svelte';
	import Finish from '#lib/components/Finish.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import Result from '#lib/components/Result.svelte';
	import ViewControls from '#lib/components/ViewControls.svelte';
	import { filesFromDrop } from '#lib/files.ts';
	import { session } from '#lib/session.svelte.ts';
	import { view } from '#lib/view.svelte.ts';

	let canvas: HTMLCanvasElement;
	let panelHidden = $state(false);
	let panelWidth = $state(0);
	let dragDepth = $state(0); // files are being dragged over the window while above 0

	onMount(() => {
		view.attach(canvas, (title, text) => session.setError(title, text));
		session.restore();
		return () => view.detach();
	});

	// The picture is centred in the part of the window the panel doesn't cover.
	$effect(() => view.setLeftInset(panelHidden ? 0 : panelWidth));

	const hasFiles = (e: DragEvent) => [...(e.dataTransfer?.types ?? [])].includes('Files');

	async function drop(e: DragEvent) {
		if (!hasFiles(e)) return;
		e.preventDefault();
		dragDepth = 0;
		if (session.busy || !e.dataTransfer) return;
		panelHidden = false;
		session.addFiles(await filesFromDrop(e.dataTransfer));
	}

	function keydown(e: KeyboardEvent) {
		if (view.flying || e.ctrlKey || e.metaKey || e.altKey) return;
		if ((e.target as Element | null)?.closest?.('input, textarea, select')) return;
		const key = e.key.toLowerCase();
		if (key === 'h') panelHidden = !panelHidden;
		else if (key === 'r' && view.header) view.resetView();
		else if (key === 'f' && view.header) view.startFlying();
	}
</script>

<svelte:window
	onkeydown={keydown}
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

<canvas bind:this={canvas}></canvas>

{#if !view.header}
	<div class="placeholder" class:full={panelHidden}>
		<p class="big">
			{view.unsupported ? "This browser can't show 3D (WebGL)" : 'Drop scan files here'}
		</p>
		<p>
			map.pcd files from slam.sh sessions, or whole session folders.<br />
			They are lined up by shape and merged into one map you can explore.
		</p>
	</div>
{/if}

{#if dragDepth > 0}
	<div class="drop-overlay"><p>Drop to add</p></div>
{/if}

<aside class:hidden={panelHidden} bind:clientWidth={panelWidth}>
	<header>
		<h1>Scan merge</h1>
		<button
			class="icon"
			title="Hide this panel (H)"
			aria-label="Hide panel"
			onclick={() => (panelHidden = true)}
		>
			&#x2039;
		</button>
	</header>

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
			<button disabled={session.busy || session.files.length === 0} onclick={() => session.clear()}>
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
		<ViewControls header={view.header} />
	{/if}
</aside>

{#if panelHidden}
	<button
		class="icon expand"
		title="Show the panel (H)"
		aria-label="Show panel"
		onclick={() => (panelHidden = false)}
	>
		&#x203A;
	</button>
{/if}

{#if view.flying}
	<div class="fly-help">
		Mouse to look · W A S D to move · E / Q up and down · Shift faster · scroll changes speed · Esc
		stops
	</div>
{/if}

<style lang="scss">
	@use 'variables' as *;

	canvas {
		position: fixed;
		inset: 0;
		width: 100%;
		height: 100%;
		display: block;
		outline: none;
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

	aside {
		position: fixed;
		top: 0;
		left: 0;
		bottom: 0;
		width: $panel-width;
		overflow-y: auto;
		background: $panel;
		border-right: 1px solid $line;
		padding: 0 16px 16px;
		z-index: 10;

		&.hidden {
			display: none;
		}
	}

	header {
		display: flex;
		align-items: center;
		justify-content: space-between;
		position: sticky;
		top: 0;
		background: $panel;
		padding: 14px 0 10px;
		z-index: 1;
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

	.expand {
		position: fixed;
		top: 12px;
		left: 12px;
		z-index: 10;
		background: $panel;
	}

	.fly-help {
		position: fixed;
		bottom: 18px;
		left: 50%;
		transform: translateX(-50%);
		background: $panel;
		border: 1px solid $line;
		border-radius: 8px;
		padding: 8px 14px;
		color: $muted;
		z-index: 10;
		pointer-events: none;
	}
</style>
