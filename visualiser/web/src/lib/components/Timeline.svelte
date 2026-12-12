<script lang="ts">
	// The timeline along the bottom of the view, styled after the side bar (RangeBar): the map as it was
	// made, by the recording's clock when the scanner's path was saved, else in the order its
	// points were recorded. Click or drag to jump; the button plays from there.
	import { tip } from '#lib/keys.ts';
	import { phone } from '#lib/phone.svelte.ts';
	import { tools } from '#lib/tools.svelte.ts';
	import { clock } from '#lib/viewer/route.ts';
	import { view } from '#lib/view.svelte.ts';

	let { inset }: { inset: number } = $props();

	let track = $state<HTMLDivElement>();
	let hover = $state<number | null>(null); // the share of the way under the pointer
	let drag = $state<{ resume: boolean } | null>(null);

	let duration = $derived(view.route ? view.route.end - view.route.start : null);
	let at = $derived(view.reveal ?? 1);
	const label = (share: number) =>
		duration === null ? `${Math.round(share * 100)}%` : clock(share * duration);
	const pct = (share: number) => `${share * 100}%`;

	function shareAt(clientX: number) {
		const r = track!.getBoundingClientRect();
		return Math.min(1, Math.max(0, (clientX - r.left) / r.width));
	}

	// Like a video's: a drag while playing carries on playing from where it's let go.
	function grab(e: PointerEvent) {
		if (e.button !== 0) return;
		e.preventDefault();
		(e.currentTarget as Element).setPointerCapture(e.pointerId);
		drag = { resume: view.playing };
		view.scrub(shareAt(e.clientX));
	}

	function move(e: PointerEvent) {
		hover = shareAt(e.clientX);
		if (drag) view.scrub(hover);
	}

	function release() {
		if (drag?.resume) view.play();
		drag = null;
	}

	function key(e: KeyboardEvent) {
		const step = e.shiftKey ? 0.1 : 0.01;
		const moves: Record<string, number> = {
			ArrowRight: at + step,
			ArrowUp: at + step,
			ArrowLeft: at - step,
			ArrowDown: at - step,
			Home: 0,
			End: 1
		};
		if (!(e.key in moves)) return;
		e.preventDefault();
		view.scrub(Math.min(1, Math.max(0, moves[e.key])));
	}
</script>

<!-- On a phone a tool's buttons take its place (Viewport). -->
<div
	class="timeline"
	hidden={phone.on && tools.tool !== 'none'}
	style:left="{phone.on ? 16 : inset + 16}px"
>
	<button
		class="play"
		aria-label={view.playing ? 'Pause' : 'Play the scan'}
		title={tip(
			'play',
			view.route
				? 'Play the scan by the clock: the scanner walks its path, and the points appear as it scanned them, the newest brighter'
				: 'Play the scan: its points appear in the order they were recorded, the newest brighter'
		)}
		onclick={() => (view.playing ? view.pause() : view.play())}
	>
		<svg viewBox="0 0 10 10" aria-hidden="true">
			{#if view.playing}
				<rect x="1.5" y="1" width="2.5" height="8" rx="0.6" />
				<rect x="6" y="1" width="2.5" height="8" rx="0.6" />
			{:else}
				<path d="M2 1 L9 5 L2 9 Z" />
			{/if}
		</svg>
	</button>
	<span class="end start">{label(0)}</span>
	<div
		class="track"
		class:dragging={drag !== null}
		bind:this={track}
		role="presentation"
		title="Click or drag to go to that moment of the scan"
		onpointerdown={grab}
		onpointermove={move}
		onpointerleave={() => drag || (hover = null)}
		onpointerup={release}
		onpointercancel={release}
	>
		{#if view.reveal !== null}<div class="done" style:width={pct(at)}></div>{/if}
		{#if hover !== null && !drag}
			<div class="tick" style:left={pct(hover)}><span>{label(hover)}</span></div>
		{/if}
		<div
			class="handle"
			class:on={view.reveal !== null}
			style:left={pct(at)}
			role="slider"
			tabindex="0"
			aria-label={duration === null
				? 'How much of the scan is shown, in the order it was recorded'
				: 'How far into the recording'}
			aria-valuemin={0}
			aria-valuemax={1}
			aria-valuenow={at}
			aria-valuetext={view.reveal === null ? 'All of it' : label(at)}
			onkeydown={key}
		>
			{#if view.reveal !== null}<span class="value">{label(at)}</span>{/if}
		</div>
	</div>
	<span class="end" class:faded={view.reveal !== null}>{label(1)}</span>
</div>

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

	// Ends left of the scale bar (Viewport's .scale: 126 px from the right, at most ~125 px wide).
	.timeline {
		position: fixed;
		right: 268px;
		bottom: 16px;
		height: 22px;
		z-index: 8;
		display: flex;
		align-items: center;
		gap: 10px;
		user-select: none;
		touch-action: none;

		// The whole width, above the folded sheet; clear of the side bar's foot on the right.
		@include phone {
			right: 16px;
			bottom: calc(var(--peek) + 14px);
			height: 40px;
			gap: 12px;
		}
	}

	.play {
		flex: none;
		width: 24px;
		height: 24px;
		padding: 0;
		border-radius: 50%;
		display: grid;
		place-items: center;

		svg {
			width: 10px;
			height: 10px;
			fill: currentColor;
		}

		@include phone {
			width: 40px;
			height: 40px;
			background: $panel-solid;

			svg {
				width: 14px;
				height: 14px;
			}
		}
	}

	.end {
		font-size: 11.5px;
		color: $muted;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		text-shadow: 0 0 3px $bg;

		&.faded {
			opacity: 0.45;
		}

		// Room for the track: the handle says where it is while it's moved.
		&.start {
			@include phone {
				display: none;
			}
		}
	}

	.track {
		position: relative;
		flex: 1;
		min-width: 0;
		height: 8px;
		border-radius: 4px;
		background: linear-gradient(to right, #3d4654, #6b7686);
		box-shadow: 0 0 0 1px rgba(0, 0, 0, 0.6);
		cursor: pointer;

		&::before {
			// A wider target than the visible track.
			content: '';
			position: absolute;
			inset: -10px -6px;
		}

		&.dragging {
			cursor: ew-resize;
		}
	}

	.done {
		position: absolute;
		left: 0;
		top: 0;
		bottom: 0;
		border-radius: 4px;
		background: $accent;
		opacity: 0.55;
		pointer-events: none;
	}

	.tick {
		position: absolute;
		top: -5px;
		bottom: -5px;
		width: 0;
		border-left: 2px solid #fff;
		pointer-events: none;

		span {
			position: absolute;
			bottom: calc(100% + 8px);
			transform: translateX(-50%);
		}
	}

	.tick span,
	.value {
		font-size: 12px;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
		background: $panel-solid;
		border: 1px solid $line;
		border-radius: 4px;
		padding: 1px 6px;
		line-height: 16px;
	}

	.handle {
		position: absolute;
		top: 50%;
		width: 10px;
		height: 22px;
		margin: -11px 0 0 -5px;
		border-radius: 5px;
		background: $button-l;
		border: 2px solid $muted;
		cursor: ew-resize;
		z-index: 1;

		&.on {
			background: $accent;
			border-color: #fff;
		}

		// A finger-sized target around the slim handle.
		&::before {
			content: '';
			position: absolute;
			inset: -12px -16px;
		}

		&:focus-visible {
			outline: 2px solid $accent;
			outline-offset: 2px;
		}

		.value {
			position: absolute;
			bottom: calc(100% + 6px);
			left: 50%;
			transform: translateX(-50%);
			border-color: $accent;
		}
	}
</style>
