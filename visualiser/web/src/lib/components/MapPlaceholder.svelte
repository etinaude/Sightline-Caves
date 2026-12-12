<script lang="ts">
	// What a map page shows in place of the 3D view until there's a map.
	import { view } from '#lib/view.svelte.ts';

	let { text, full }: { text: string; full: boolean } = $props(); // full: the panel is hidden
</script>

<div class="placeholder" class:full>
	<p class="big">{view.unsupported ? "This browser can't show 3D (WebGL)" : text}</p>
</div>

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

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

		@include phone {
			inset: 0 0 var(--peek) 0;
		}

		.big {
			font-size: 22px;
		}
	}
</style>
