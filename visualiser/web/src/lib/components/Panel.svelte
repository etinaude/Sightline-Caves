<script lang="ts">
	// The map pages' side panel: the way home, the scan's name over its tabs (it's the same
	// whichever is open), the page's sections and a footer.
	import type { Snippet } from 'svelte';
	import { tip } from '#lib/keys.ts';
	import type { TabIdT, TabT } from '#lib/tabs.ts';

	let {
		hidden = $bindable(false),
		width = $bindable(0),
		tabs = [],
		tab = $bindable('view'),
		heading,
		children,
		footer
	}: {
		hidden?: boolean;
		width?: number;
		tabs?: TabT[]; // none: no tab bar (visitors, signed out)
		tab?: TabIdT;
		heading?: Snippet; // the scan's name and what it is, over the tabs
		children: Snippet;
		footer?: Snippet; // stays at the bottom of the panel, over what scrolls
	} = $props();
</script>

<aside class:hidden class:with-footer={!!footer} bind:clientWidth={width}>
	<header class:tabbed={tabs.length > 0}>
		<div class="top">
			<a class="home" href="/" title="All the scans">‹ Cave scans</a>
			<button
				class="icon"
				title={tip('panel', 'Hide this panel')}
				aria-label="Hide panel"
				onclick={() => (hidden = true)}
			>
				&#x2039;
			</button>
		</div>
		{#if heading}
			<div class="heading">{@render heading()}</div>
		{/if}
		{#if tabs.length}
			<nav class="tabs" aria-label="Mode">
				{#each tabs as t (t.id)}
					{#if t.href && tab !== t.id && !t.disabled}
						<a href={t.href} title={t.title}>{t.label}</a>
					{:else}
						<button
							class:on={tab === t.id}
							aria-current={tab === t.id ? 'page' : undefined}
							disabled={t.disabled}
							title={t.title}
							onclick={() => (tab = t.id)}
						>
							{t.label}
						</button>
					{/if}
				{/each}
			</nav>
		{/if}
	</header>
	{@render children()}
	{#if footer}
		<footer>{@render footer()}</footer>
	{/if}
</aside>

{#if hidden}
	<button
		class="icon expand"
		title={tip('panel', 'Show the panel')}
		aria-label="Show panel"
		onclick={() => (hidden = false)}
	>
		&#x203A;
	</button>
{/if}

<style lang="scss">
	@use 'variables' as *;

	aside {
		position: fixed;
		top: 0;
		left: 0;
		bottom: 0;
		width: $panel-width;
		overflow-y: auto;
		scrollbar-gutter: stable;
		background: $panel;
		border-right: 1px solid $line;
		padding: 0 16px 16px;
		z-index: 10;

		&.hidden {
			display: none;
		}

		// A column, so the footer can sit at the bottom however short the rest is.
		&.with-footer:not(.hidden) {
			display: flex;
			flex-direction: column;
			padding-bottom: 0;

			> :global(*) {
				flex-shrink: 0;
			}
		}
	}

	header {
		position: sticky;
		top: 0;
		background: $panel-solid;
		margin: 0 -16px;
		padding: 0 16px;
		z-index: 1;
	}

	// Under the tabs' line, the first section needs no line of its own.
	header.tabbed + :global(section) {
		border-top: 0;
	}

	.heading {
		padding: 0 0 12px;

		:global(h1) {
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}

		:global(.hint) {
			margin: 4px 0 0;
		}
	}

	footer {
		position: sticky;
		bottom: 0;
		margin: auto -16px 0;
		padding: 12px 16px;
		background: $panel-solid;
		border-top: 1px solid $line;
		z-index: 1;
	}

	.top {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 12px 0 10px;
		margin: 0 -2px;
	}

	.home {
		color: $text;
		text-decoration: none;
		font-size: 16px;
		font-weight: 600;
		padding: 4px 2px;

		&:focus-visible {
			outline: 2px solid $accent;
			outline-offset: 1px;
		}
	}

	.tabs {
		display: grid;
		grid-auto-flow: column;
		grid-auto-columns: 1fr;
		margin: 0 -16px 4px;
		border-bottom: 1px solid $line;

		a,
		button {
			display: block;
			text-align: center;
			font: inherit;
			font-weight: 600;
			color: $muted;
			text-decoration: none;
			background: none;
			border: 0;
			border-bottom: 2px solid transparent;
			border-radius: 0;
			margin-bottom: -1px;
			padding: 9px 0 8px;
			cursor: pointer;

			&:hover:not(:disabled) {
				color: $text;
				background: none;
			}

			&:disabled {
				opacity: 0.45;
				cursor: default;
			}

			&:focus-visible {
				outline: 2px solid $accent;
				outline-offset: -2px;
			}
		}

		.on {
			color: $text;
			border-bottom-color: $accent;
		}
	}

	.expand {
		position: fixed;
		top: 12px;
		left: 12px;
		z-index: 10;
		background: $panel;
	}
</style>
