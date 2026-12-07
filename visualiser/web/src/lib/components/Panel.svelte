<script lang="ts">
	// The side panel the map pages use: the way home, a button to hide it (H), in admin mode the
	// View / Edit / Publish tabs, the page's sections, and a footer kept at the bottom, if given.
	import type { Snippet } from 'svelte';
	import { tip } from '#lib/keys.ts';
	import type { TabIdT, TabT } from '#lib/tabs.ts';

	let {
		hidden = $bindable(false),
		width = $bindable(0),
		tabs = [],
		tab = $bindable('view'),
		children,
		footer
	}: {
		hidden?: boolean;
		width?: number;
		tabs?: TabT[]; // none: no tab bar (visitors, signed out)
		tab?: TabIdT;
		children: Snippet;
		footer?: Snippet; // stays at the bottom of the panel, over what scrolls
	} = $props();
</script>

<aside class:hidden class:with-footer={!!footer} bind:clientWidth={width}>
	<header>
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
