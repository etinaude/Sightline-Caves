<script lang="ts">
	// The two pages: merging scans, and the scans saved before (view-only).
	import { page } from '$app/state';

	let scans = $derived(page.url.pathname.startsWith('/scans'));
</script>

<nav aria-label="Pages">
	<a href="/" class:on={!scans} aria-current={scans ? undefined : 'page'}>Merge</a>
	<a href="/scans" class:on={scans} aria-current={scans ? 'page' : undefined}>Scans</a>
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
