<script lang="ts">
	// One scan in the Scans page's lists. Its children (the owner's actions) go below it.
	import type { Snippet } from 'svelte';
	import Tag from '#lib/components/Tag.svelte';
	import { knownTags } from '#lib/info.ts';

	let {
		href,
		thumb,
		sharp = null,
		photo = false,
		first = false,
		placeholder = '',
		name,
		title,
		when,
		facts,
		badges,
		tags = [],
		flag,
		problem,
		foot = true,
		plus = false,
		children
	}: {
		href?: string;
		thumb?: string | null;
		sharp?: string | null; // a sharper copy of thumb, shown over it once loaded
		photo?: boolean; // thumb is a photo (the cover), which fills the card, not the view from above
		first?: boolean; // among the first cards, seen without scrolling: its picture is asked for first
		placeholder?: string; // in place of the picture while there's none
		name: string;
		title?: string;
		when: string;
		facts: string;
		badges: string[];
		tags?: string[]; // the Info tab's
		flag?: string | null; // a badge that stands out (Hidden)
		problem?: string | null;
		foot?: boolean; // whether to show children, below the card
		plus?: boolean; // the card for making a new scan: a plus for its picture
		children?: Snippet;
	} = $props();

	let known = $derived(knownTags(tags));
	let sharpLoaded = $state(false);
	let alt = $derived(photo ? name : `${name} from above`);
</script>

<li class:plus>
	<svelte:element this={href ? 'a' : 'div'} class="card" {href}>
		<div class="thumb">
			{#if plus}
				<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14" /></svg>
			{:else if thumb}
				<!-- Later cards' pictures wait until scrolled near, so the first come sooner. -->
				<img
					src={thumb}
					{alt}
					class:photo
					loading={first ? 'eager' : 'lazy'}
					fetchpriority={first ? 'high' : 'auto'}
					decoding="async"
				/>
				{#if sharp}
					<img
						src={sharp}
						alt=""
						class="sharp"
						class:photo
						class:loaded={sharpLoaded}
						loading="lazy"
						decoding="async"
						onload={() => (sharpLoaded = true)}
					/>
				{/if}
			{:else}
				<span>{placeholder}</span>
			{/if}
		</div>
		<div class="text">
			<h3 {title}>{name}</h3>
			<p class="when">{when}</p>
			{#if facts}<p class="facts">{facts}</p>{/if}
			{#if badges.length || flag}
				<p class="badges">
					{#if flag}<span class="badge flag">{flag}</span>{/if}
					{#each badges as b (b)}<span class="badge">{b}</span>{/each}
				</p>
			{/if}
			{#if known.length}
				<p class="tags">
					{#each known as t (t.id)}<Tag id={t.id} compact />{/each}
				</p>
			{/if}
			{#if problem}<p class="problem">{problem}</p>{/if}
		</div>
	</svelte:element>
	{#if children && foot}<div class="foot">{@render children()}</div>{/if}
</li>

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

	li {
		display: flex;
		flex-direction: column;
		background: $item;
		border: 1px solid $line;
		border-radius: 10px;
		overflow: hidden;

		&:has(a.card:hover) {
			border-color: $button-line;
		}

		&.plus {
			background: transparent;
			border: 1.5px dashed #4a5464;

			.thumb {
				background: transparent;
			}

			svg {
				width: 44px;
				height: 44px;
				fill: none;
				stroke: $muted;
				stroke-width: 1.5;
				stroke-linecap: round;
				transition: stroke 0.15s;
			}

			&:has(a.card:hover) {
				border-color: $accent;

				svg {
					stroke: $accent;
				}
			}
		}
	}

	.card {
		display: flex;
		flex-direction: column;
		flex: 1;
		color: $text;
		text-decoration: none;
	}

	a.card {
		&:hover {
			background: $button;
		}

		&:focus-visible {
			@include focus-ring;
		}
	}

	.thumb {
		position: relative;
		aspect-ratio: 16 / 10;
		overflow: hidden; // else a square picture's own height overrides the ratio
		background: $field;
		display: flex;
		align-items: center;
		justify-content: center;
		color: $muted;
		font-size: 12.5px;

		img {
			width: 100%;
			height: 100%;
			object-fit: contain;

			&.photo {
				object-fit: cover;
			}

			&.sharp {
				position: absolute;
				inset: 0;
				opacity: 0;
				transition: opacity 0.2s;

				&.loaded {
					opacity: 1;
				}
			}
		}
	}

	.text {
		padding: 10px 12px 12px;

		h3 {
			margin: 0;
			font-size: 15px;
			color: $text;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}

		p {
			margin: 3px 0 0;
			font-size: 12.5px;
		}
	}

	.when,
	.facts {
		color: $muted;
	}

	.badges {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-top: 8px !important;

		&:empty {
			display: none;
		}
	}

	.badge {
		background: $track;
		border-radius: 4px;
		padding: 1px 6px;
		font-size: 11.5px;

		&.flag {
			background: transparent;
			border: 1px solid $warn;
			color: $warn;
			padding: 0 5px;
		}
	}

	.tags {
		display: flex;
		flex-wrap: wrap;
		gap: 7px;
		margin-top: 8px !important;
	}

	.problem {
		color: $warn;
	}

	.foot {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 8px 12px;
		border-top: 1px solid $line;
		font-size: 12.5px;
	}
</style>
