<script lang="ts">
	import './app.scss';
	import type { Snippet } from 'svelte';
	import Account from '#lib/components/Account.svelte';
	import { phone } from '#lib/phone.svelte.ts';

	let { children }: { children: Snippet } = $props();

	$effect.pre(() => {
		document.documentElement.classList.toggle('mobile', phone.on);
	});
</script>

{@render children()}
<!-- Signing in is only for changing scans, which phones don't. -->
{#if !phone.on}<Account />{/if}
