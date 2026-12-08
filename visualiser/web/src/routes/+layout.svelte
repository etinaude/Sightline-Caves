<script lang="ts">
	import './app.scss';
	import type { Snippet } from 'svelte';
	import Account from '#lib/components/Account.svelte';

	let { children }: { children: Snippet } = $props();
</script>

{@render children()}
<Account />
