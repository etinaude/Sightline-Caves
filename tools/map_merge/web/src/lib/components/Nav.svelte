<script lang="ts">
	// The two parts: the scans (online, and on this computer), and merging new ones.
	import { page } from '$app/state';

	let merge = $derived(page.url.pathname.startsWith('/merge'));
</script>

<nav aria-label="Pages">
	<a href="/" class:on={!merge} aria-current={merge ? undefined : 'page'}>Scans</a>
	<a href="/merge" class:on={merge} aria-current={merge ? 'page' : undefined}>Merge</a>
</nav>

<style lang="scss">
	@use 'variables' as *;

	nav {
		display: flex;
		gap: 4px;
	}

	a {
		color: $muted;
		text-decoration: none;
		font-size: 16px;
		font-weight: 600;
		padding: 4px 10px;
		border-radius: $radius;

		&:hover {
			color: $text;
		}

		&.on {
			color: $text;
			background: $item;
		}

		&:focus-visible {
			outline: 2px solid $accent;
			outline-offset: 1px;
		}
	}
</style>
