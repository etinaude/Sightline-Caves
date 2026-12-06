<script lang="ts">
	// Every page: the global styles, and the avatar in the top right corner (sign in to edit).
	import './app.scss';
	import Account from '#lib/components/Account.svelte';

	let { children } = $props();
</script>

{@render children()}
<Account />
