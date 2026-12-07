<script lang="ts">
	// One of the Info tab's tags: its icon and label, coloured by its group (the cave violet,
	// hazards amber, access blue, good to know green), with its tip on hover. A toggle when
	// `onclick` is given (the form); `compact` is the icon alone, for the Scans page's cards.
	import { TAG_BY_ID } from '#lib/info.ts';

	let {
		id,
		pressed = false,
		disabled = false,
		compact = false,
		onclick
	}: {
		id: string;
		pressed?: boolean;
		disabled?: boolean;
		compact?: boolean;
		onclick?: () => void;
	} = $props();

	let tag = $derived(TAG_BY_ID.get(id));
</script>

{#snippet icon(size: number)}
	<svg
		viewBox="0 0 24 24"
		width={size}
		height={size}
		fill="none"
		stroke="currentColor"
		stroke-width="1.8"
		stroke-linecap="round"
		stroke-linejoin="round"
		aria-hidden="true"
	>
		<path d={tag?.icon} />
	</svg>
{/snippet}

{#if tag}
	{#if onclick}
		<button
			type="button"
			class="tag {tag.group}"
			class:on={pressed}
			aria-pressed={pressed}
			{disabled}
			title={tag.tip}
			{onclick}
		>
			{@render icon(17)}{tag.label}
		</button>
	{:else if compact}
		<span class="mini {tag.group}" title="{tag.label}: {tag.tip}">
			{@render icon(16)}<span class="label">{tag.label}</span>
		</span>
	{:else}
		<span class="tag {tag.group} on" title={tag.tip}>{@render icon(17)}{tag.label}</span>
	{/if}
{/if}

<style lang="scss">
	@use 'variables' as *;

	.cave {
		--c: #c3a6ff;
	}

	.hazard {
		--c: #{$warn};
	}

	.access {
		--c: #8fb4ff;
	}

	.good {
		--c: #{$ok};
	}

	.tag {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		font: inherit;
		font-size: 12.5px;
		line-height: 1.2;
		padding: 4px 9px 4px 6px;
		border-radius: 14px;
		border: 1px solid $button-line;
		background: $button;
		color: $muted;

		svg {
			flex: none;
		}

		&.on {
			color: $text;
			border-color: color-mix(in srgb, var(--c) 55%, transparent);
			background: color-mix(in srgb, var(--c) 13%, transparent);

			svg {
				color: var(--c);
			}
		}
	}

	button.tag {
		cursor: pointer;

		&:hover:not(:disabled) {
			color: $text;
			background: $button-l;
		}

		&.on:hover:not(:disabled) {
			background: color-mix(in srgb, var(--c) 22%, transparent);
		}
	}

	.mini {
		display: inline-flex;
		color: var(--c);

		.label {
			position: absolute;
			width: 1px;
			height: 1px;
			overflow: hidden;
			clip-path: inset(50%);
			white-space: nowrap;
		}
	}
</style>
