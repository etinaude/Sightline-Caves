<script lang="ts">
	// The side panel the map pages use: the editor's page tabs and sign-in (the website's name
	// there), a button to hide it (H), and the page's sections.
	import type { Snippet } from 'svelte';
	import Nav from '#lib/components/Nav.svelte';
	import SignIn from '#lib/components/SignIn.svelte';
	import { tip } from '#lib/keys.ts';
	import { EDITOR } from '#lib/mode.ts';

	let {
		hidden = $bindable(false),
		width = $bindable(0),
		children
	}: { hidden?: boolean; width?: number; children: Snippet } = $props();
</script>

<aside class:hidden bind:clientWidth={width}>
	<header>
		{#if EDITOR}
			<Nav />
			<SignIn compact />
		{:else}
			<a class="home" href="/">Cave scans</a>
		{/if}
		<button
			class="icon"
			title={tip('panel', 'Hide this panel')}
			aria-label="Hide panel"
			onclick={() => (hidden = true)}
		>
			&#x2039;
		</button>
	</header>
	{@render children()}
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
		background: $panel-solid;
		padding: 12px 0 10px;
		margin: 0 -2px;
		z-index: 1;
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

	.expand {
		position: fixed;
		top: 12px;
		left: 12px;
		z-index: 10;
		background: $panel;
	}
</style>
