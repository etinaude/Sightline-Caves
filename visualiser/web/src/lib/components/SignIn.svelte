<script lang="ts">
	// Sign in with Google, or who is signed in and Sign out. Only the owner gains anything by it
	// (publishing, editing, hidden scans), so others are told so.
	import { onMount } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { configured } from '#lib/firebase.ts';

	let {
		full = false,
		compact = false
	}: {
		full?: boolean; // with a line saying what it's for
		compact?: boolean; // just a picture for who's signed in (the panel's header)
	} = $props();

	onMount(() => account.start());

	let who = $derived(account.user?.name || account.user?.email || 'someone');
	let role = $derived(account.owner ? `${who} (the owner)` : `${who}: not the owner`);
</script>

{#if configured}
	<div class="account" class:compact>
		<div class="row">
			{#if !account.ready}
				<span class="muted" aria-label="Checking sign-in">…</span>
			{:else if account.user}
				<span class="who" title={role}>
					{#if account.user.photo}
						<img src={account.user.photo} alt="" referrerpolicy="no-referrer" />
					{:else}
						<span class="initial" aria-hidden="true">{who.slice(0, 1).toUpperCase()}</span>
					{/if}
					<span class="name" class:sr-only={compact}>
						{account.owner ? who : `${who} (not the owner)`}
					</span>
				</span>
				<button class="compact" onclick={() => account.signOut()}>Sign out</button>
			{:else}
				<button
					class="compact"
					title="The owner signs in to publish and change scans"
					disabled={account.busy}
					onclick={() => account.signIn()}
				>
					{account.busy ? 'Signing in…' : 'Sign in'}
				</button>
			{/if}
		</div>
		{#if full && account.ready}
			<p class="hint">
				{#if account.owner}
					Signed in as the owner: you can publish scans, and see and change the hidden ones.
				{:else if account.user}
					Only the owner can publish or change scans; everyone can view the public ones.
				{:else}
					The owner signs in to publish scans to the online library.
				{/if}
			</p>
		{/if}
		{#if account.error}<p class="error" role="alert">{account.error}</p>{/if}
	</div>
{/if}

<style lang="scss">
	@use 'variables' as *;

	.account {
		min-width: 0;

		&.compact {
			margin-left: auto;
			margin-right: 6px;

			.error {
				position: absolute;
				left: 0;
				right: 0;
				top: 100%;
				background: $panel-solid;
				padding: 4px 0;
			}
		}
	}

	.row {
		display: flex;
		align-items: center;
		justify-content: flex-end;
		gap: 8px;
		min-width: 0;
	}

	.initial {
		width: 22px;
		height: 22px;
		border-radius: 50%;
		flex: none;
		background: $accent-t;
		color: $accent;
		display: grid;
		place-items: center;
		font-size: 12px;
		font-weight: 600;
	}

	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip-path: inset(50%);
		white-space: nowrap;
	}

	.who {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
		font-size: 13px;
		color: $muted;

		.name {
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}
	}

	img {
		width: 22px;
		height: 22px;
		border-radius: 50%;
		flex: none;
	}

	.compact {
		padding: 3px 10px;
		font-size: 13px;
		flex: none;
	}

	.muted {
		color: $muted;
	}

	.hint {
		margin: 6px 0 0;
	}

	.error {
		color: $error;
		font-size: 12.5px;
		margin: 6px 0 0;
	}
</style>
