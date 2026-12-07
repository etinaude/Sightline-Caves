<script lang="ts">
	// A scan's Info as everyone sees it (the website, and the editor signed out): the notes, the
	// entrance photo, the tags, the description, the entrance on a small map with its coordinates,
	// and the files added, to download. (Its name and cave are the panel's title.)
	import EntranceMap from '#lib/components/EntranceMap.svelte';
	import Tag from '#lib/components/Tag.svelte';
	import { fmtSize } from '#lib/files.ts';
	import { fmtCoords, knownTags, osmLink, type CloudInfoT } from '#lib/info.ts';

	let {
		info,
		photo = null,
		approx = false,
		notes = null,
		files = [],
		noEntrance
	}: {
		info: Pick<CloudInfoT, 'description' | 'tags' | 'entrance'> | null | undefined;
		photo?: string | null; // its link
		approx?: boolean; // the entrance is only roughly there (to about a kilometre)
		notes?: string | null; // about the scan
		files?: { name: string; size: number; href: string }[];
		noEntrance: string; // what to say when there's no entrance to show
	} = $props();

	let tags = $derived(knownTags(info?.tags));
	let entrance = $derived(info?.entrance ?? null);
	let copied = $state(false);

	async function copy() {
		if (!entrance) return;
		try {
			await navigator.clipboard.writeText(fmtCoords(entrance));
			copied = true;
			setTimeout(() => (copied = false), 1500);
		} catch {
			// No clipboard (an insecure page): the text can still be selected.
		}
	}
</script>

{#if notes}
	<section>
		<h2>Notes</h2>
		<p class="text">{notes}</p>
	</section>
{/if}

{#if photo}
	<section class="photo">
		<a href={photo} target="_blank" rel="noopener" title="The photo at full size">
			<img src={photo} alt="The cave's entrance" />
		</a>
	</section>
{/if}

{#if tags.length}
	<section>
		<ul class="tags" aria-label="Tags">
			{#each tags as t (t.id)}<li><Tag id={t.id} /></li>{/each}
		</ul>
	</section>
{/if}

{#if info?.description}
	<section>
		<h2>Description</h2>
		<p class="text">{info.description}</p>
	</section>
{/if}

<section>
	<h2>Entrance</h2>
	{#if entrance}
		<EntranceMap pin={approx ? null : entrance} area={approx ? entrance : null} />
		<p class="where">
			{#if approx}
				Within about 1 km of {fmtCoords(entrance, 2)}
			{:else}
				<button class="coords" title="Copy the coordinates" onclick={copy}>
					{fmtCoords(entrance)}
				</button>
				{#if entrance.alt !== null}<span class="alt">{Math.round(entrance.alt)} m</span>{/if}
				{#if copied}<span class="ok">Copied</span>{/if}
			{/if}
			<a href={osmLink(entrance, approx ? 13 : 16)} target="_blank" rel="noopener">
				OpenStreetMap ↗
			</a>
		</p>
	{:else}
		<p class="hint">{noEntrance}</p>
	{/if}
</section>

{#if files.length}
	<section>
		<h2>Files</h2>
		<ul class="files">
			{#each files as f (f.name)}
				<li>
					<a href={f.href} download={f.name} title="Download {f.name}">{f.name}</a>
					<span>{fmtSize(f.size)}</span>
				</li>
			{/each}
		</ul>
	</section>
{/if}

<style lang="scss">
	@use 'variables' as *;

	ul.files {
		list-style: none;
		padding: 0;
		margin: 0;

		li {
			display: flex;
			justify-content: space-between;
			gap: 8px;
			padding: 2px 0;
			font-size: 13px;
		}

		a {
			color: $accent;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}

		span {
			color: $muted;
			flex: none;
		}
	}

	.photo {
		a {
			display: block;
			border-radius: $radius;
			overflow: hidden;
			border: 1px solid $line;

			&:focus-visible {
				outline: 2px solid $accent;
				outline-offset: 2px;
			}
		}

		img {
			display: block;
			width: 100%;
			max-height: 260px;
			object-fit: cover;
		}
	}

	.tags {
		list-style: none;
		margin: 0;
		padding: 0;
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}

	.text {
		margin: 0;
		white-space: pre-wrap;
		line-height: 1.5;
		overflow-wrap: anywhere;
	}

	.where {
		display: flex;
		flex-wrap: wrap;
		align-items: baseline;
		gap: 4px 10px;
		margin: 8px 0 0;
		font-size: 13px;

		a {
			color: $accent;
			margin-left: auto;
		}
	}

	.coords {
		font: 12.5px $mono;
		padding: 0;
		border: 0;
		background: none;
		color: $text;
		cursor: copy;

		&:hover:not(:disabled) {
			background: none;
			color: $accent-l;
		}
	}

	.alt {
		color: $muted;
	}

	.ok {
		color: $ok;
		font-size: 12.5px;
	}
</style>
