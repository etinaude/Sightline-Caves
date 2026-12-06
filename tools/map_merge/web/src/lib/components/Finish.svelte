<script lang="ts">
	// Finishing the merged map: trim stray points, make walls, level it, undo, and save the final
	// scan.
	import { account } from '#lib/account.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import { tip } from '#lib/keys.ts';
	import { isMerge, session } from '#lib/session.svelte.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import type { StageT, TrimInfoT } from '#lib/types/types.ts';
	import { view } from '#lib/view.svelte.ts';

	let { stage }: { stage: StageT } = $props();

	// The Scans page's id for a saved folder: its path in the library folder, base64url
	// (library.py's make_id). Saved scans are always right in it, under an ASCII name.
	const scanId = (dir: string) =>
		btoa(dir.split('/').pop() ?? '')
			.replaceAll('+', '-')
			.replaceAll('/', '_')
			.replace(/=+$/, '');

	let job = $derived(session.job);
	let stages = $derived(job.stages ?? []);
	let busy = $derived(job.state === 'running');
	let stepRunning = $derived(busy && !isMerge(job));
	let trims = $derived(stages.filter((s) => s.kind === 'trim').length);
	let trim = $derived(stage.kind === 'trim' ? stage.info : null);
	let walls = $derived(stage.walls.at(-1));
	let stale = $derived(!walls && stages.slice(0, -1).some((s) => s.walls.length));
	let undoable = $derived(walls ? 'walls' : stages.length > 1 ? 'trim' : null);

	function trimText(i: TrimInfoT) {
		const share = i.removed / i.points;
		const n = (x: number) => x.toLocaleString();
		return (
			`${trims > 1 ? `Trim ${trims}: removed` : 'Removed'} ${n(i.removed)} of ${n(i.points)} ` +
			`points (${(100 * share).toFixed(share < 0.001 ? 3 : 2)}%): ${n(i.alone)} alone, ` +
			`${n(i.off_surface)} just off surfaces, ${n(i.clump_points)} in ${i.clumps} floating ` +
			`clump${i.clumps === 1 ? '' : 's'}.`
		);
	}
</script>

<section>
	<h2>Finish</h2>
	<div class="step">
		<div class="step-row">
			<button
				disabled={busy}
				onclick={() => session.runStep('trim', { strength: session.trimStrength })}
			>
				Trim outliers
			</button>
			<select bind:value={session.trimStrength} disabled={busy} aria-label="How much to trim">
				<option value="light">Light</option>
				<option value="normal">Normal</option>
				<option value="strong">Strong</option>
			</select>
		</div>
		<p class="hint">
			Removes stray points: dust and mist in the air, ghosts trailing off edges, and small clumps
			floating free of the map. They show in red until you save.
		</p>
		{#if trim}
			<p class="status removed">{trimText(trim)}</p>
			{#if trim.removed > 0}
				<label class="row">
					<span>
						<input
							type="checkbox"
							checked={view.showRemoved}
							onchange={(e) => view.setShowRemoved(e.currentTarget.checked)}
						/>
						Show the removed points
					</span>
				</label>
			{/if}
		{/if}
	</div>

	<div class="step">
		<div class="step-row">
			<button
				disabled={busy}
				onclick={() => session.runStep('walls', { detail: session.wallsDetail })}
			>
				Make walls
			</button>
			<select bind:value={session.wallsDetail} disabled={busy} aria-label="Wall detail">
				<option value="coarse">Coarse (10 cm)</option>
				<option value="normal">Normal (5 cm)</option>
				<option value="fine">Fine (3 cm)</option>
			</select>
		</div>
		<p class="hint">Builds solid surfaces over the points. Gaps the lidar never saw stay open.</p>
		{#if walls}
			<p class="status">
				Walls: {walls.triangles.toLocaleString()} triangles, {Math.round(walls.spacing_m * 100)} cm detail.
			</p>
		{:else if stale}
			<p class="status stale">The walls were made before this trim; make them again to match.</p>
		{/if}
	</div>

	<div class="step">
		<div class="step-row">
			<button
				disabled={busy}
				aria-pressed={tools.tool === 'level'}
				class:on={tools.tool === 'level'}
				title={tip('level')}
				onclick={() => tools.use('level')}
			>
				{tools.tool === 'level' ? `Levelling: ${tools.levelPoints.length} of 3` : 'Level the map'}
			</button>
			{#if view.level}
				<button disabled={busy} onclick={() => tools.unlevel()}>Undo levelling</button>
			{/if}
		</div>
		<p class="hint">
			Click three points on floor you know is level. Heights, cuts and plans then use real up, and
			the final scan is saved level.
		</p>
		{#if view.level}
			<p class="status">
				Levelled from three floor points{tools.levelTilt !== null
					? `: the map turned ${tools.levelTilt.toFixed(1)}°`
					: ''}.
			</p>
			{#if (tools.levelTilt ?? 0) > 30}
				<p class="status stale">That's a big turn. Were those three points on the floor?</p>
			{/if}
		{:else}
			<p class="status">Not levelled: up is whichever way the first scan's rig was tilted.</p>
		{/if}
	</div>

	{#if stepRunning}
		<div class="progress">
			<Progress progress={session.finishBar} message={session.finishMsg} />
		</div>
	{/if}
	{#if session.finishError}
		<Alert small title={session.finishError.title} text={session.finishError.text} />
	{/if}
	<div class="buttons">
		<button disabled={busy || !undoable} onclick={() => session.undo()}>
			{undoable === 'walls' ? 'Undo walls' : undoable === 'trim' ? 'Undo trim' : 'Undo'}
		</button>
		{#if stepRunning}
			<button onclick={() => session.cancel(true)}>Cancel</button>
		{/if}
	</div>

	<div class="step save">
		<label for="final-name">Final scan name</label>
		<div class="step-row">
			<input
				id="final-name"
				type="text"
				spellcheck="false"
				autocomplete="off"
				maxlength="80"
				bind:value={session.finalName}
				onkeydown={(e) => {
					if (e.key === 'Enter') session.saveFinal();
				}}
			/>
			<button class="primary" disabled={busy} onclick={() => session.saveFinal()}>
				Save final scan
			</button>
		</div>
		<div class="more">
			<label>
				Cave
				<input type="text" maxlength="80" placeholder="optional" bind:value={session.cave} />
			</label>
			<label>
				Notes
				<textarea rows="2" maxlength="2000" placeholder="optional" bind:value={session.notes}
				></textarea>
			</label>
		</div>
		<p class="hint">
			{#if job.out_root}
				Saves the map as it is now, with its walls if made, into {job.out_root}/&lt;name&gt;/:
				points as PCD and PLY, walls as PLY and OBJ, and a report. The Scans page groups scans by
				cave.
			{:else}
				Saves the map as it is now, with its walls if made.
			{/if}
		</p>
		{#if job.saved}
			<p class="ok">Saved</p>
			<p class="path">{job.saved.dir}</p>
			<ul class="path">
				{#each job.saved.files as f (f)}
					<li>{f}</li>
				{/each}
			</ul>
			<div class="buttons">
				<button onclick={() => session.reveal('final')}>Open folder</button>
				<a class="button" href="/local/{scanId(job.saved.dir)}">See it on the Scans page</a>
				{#if account.owner}
					<a class="button" href="/publish/{scanId(job.saved.dir)}">Publish it online…</a>
				{/if}
			</div>
		{/if}
	</div>
</section>

<style lang="scss">
	@use 'variables' as *;

	.step {
		margin-bottom: 14px;

		.hint {
			margin-top: 5px;
		}

		&.save {
			border-top: 1px solid $line;
			padding-top: 12px;
			margin: 14px 0 0;

			label {
				display: block;
				color: $muted;
				margin-bottom: 6px;
			}
		}
	}

	.step.save .more {
		display: grid;
		gap: 6px;
		margin-top: 8px;

		label {
			display: grid;
			gap: 3px;
			margin: 0;
			font-size: 12.5px;
		}

		input,
		textarea {
			width: 100%;
		}

		textarea {
			resize: vertical;
		}
	}

	.step-row {
		display: flex;
		gap: 8px;
		align-items: center;

		button {
			flex: none;
		}

		select,
		input {
			flex: 1;
			min-width: 0;
		}
	}

	.status {
		font-size: 12.5px;
		line-height: 1.45;
		margin: 6px 0 0;

		&.removed::before {
			content: '';
			display: inline-block;
			width: 9px;
			height: 9px;
			border-radius: 50%;
			background: $removed;
			margin-right: 6px;
		}

		&.stale {
			color: $warn;
		}
	}

	.progress {
		margin: 4px 0 8px;
	}

	.ok {
		color: $ok;
		font-weight: 600;
		margin: 10px 0 2px;
	}

	ul {
		list-style: none;
		padding: 0;
		margin: 4px 0 0;
	}
</style>
