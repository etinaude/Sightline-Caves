<script lang="ts">
	// A scan on this computer's Info tab: a form for the owner, read-only otherwise. Changes save
	// themselves a moment after they're made (drafts.changed); putting them online for a published
	// scan is the panel's footer's (PublishBar).
	import { onDestroy, tick } from 'svelte';
	import { message, tokenUrl } from '#lib/api.ts';
	import EntranceMap from '#lib/components/EntranceMap.svelte';
	import InfoView from '#lib/components/InfoView.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import Tag from '#lib/components/Tag.svelte';
	import { fmtSize } from '#lib/files.ts';
	import {
		FILE_MAX,
		fileName,
		freeName,
		hasLocalInfo,
		MAX_FILES,
		roughly,
		sortTags,
		TAG_GROUPS,
		TAGS,
		type ShareT
	} from '#lib/info.ts';
	import { drafts, makePhoto } from '#lib/info.svelte.ts';
	import type { InfoAnswerT, ScanDetailT } from '#lib/types/types.ts';

	let {
		detail,
		editable,
		onchange
	}: {
		detail: ScanDetailT;
		editable: boolean;
		onchange: (state: InfoAnswerT) => void; // what's saved now
	} = $props();

	const SHARES: { value: ShareT; label: string; title: string }[] = [
		{ value: 'exact', label: 'Exact spot', title: 'Visitors see exactly where it is' },
		{ value: 'approximate', label: 'Rough area', title: 'Visitors see a circle about 2 km across' },
		{ value: 'none', label: 'Nothing', title: 'Visitors don’t see where it is' }
	];

	let busy = $state<'photo' | null>(null);
	let error = $state<string | null>(null);
	let over = $state(false); // a file dragged over the photo
	let overFiles = $state(false); // files dragged over the list
	let entranceMap = $state<ReturnType<typeof EntranceMap>>();

	let d = $derived(drafts.all[detail.id]);
	let saved = $derived(drafts.saves[detail.id]);
	let disabled = $derived(!detail.info_writable);
	let savedPhoto = $derived(
		detail.info_photo
			? tokenUrl(`library/${detail.id}/info/photo?v=${detail.info_photo.modified}`)
			: null
	);
	let photo = $derived(d?.photo === undefined ? savedPhoto : (d.photo?.url ?? null));
	let savedFiles = $derived(
		detail.info_files.map((f) => ({ name: f.name, size: f.size, href: fileUrl(f.name) }))
	);

	// The draft begins from what's saved (or carries on from before: another tab, say).
	$effect.pre(() => {
		if (editable && !drafts.all[detail.id]) drafts.get(detail.id, detail);
	});

	// Leaving the tab saves what's waiting to be.
	onDestroy(() => {
		if (editable) drafts.flush(detail.id);
	});

	const fileUrl = (name: string) =>
		tokenUrl(`library/${detail.id}/info/files/${encodeURIComponent(name)}`);

	const changed = () => drafts.changed(detail.id, onchange);

	function toggle(id: string) {
		if (!d) return;
		d.tags = d.tags.includes(id) ? d.tags.filter((t) => t !== id) : sortTags([...d.tags, id]);
		changed();
	}

	function place(lat: number, lon: number) {
		if (!d || disabled) return;
		d.entrance = { lat: round(lat), lon: round(lon), alt: d.entrance?.alt ?? null };
		changed();
	}

	const round = (v: number) => Math.round(v * 1e6) / 1e6; // 0.1 m, finer than a click

	function setAlt(value: string) {
		if (!d?.entrance) return;
		const v = value.trim() === '' ? null : Number(value);
		d.entrance = { ...d.entrance, alt: v === null || !Number.isFinite(v) ? null : v };
		changed();
	}

	function clearEntrance() {
		if (!d) return;
		d.entrance = null;
		changed();
	}

	async function choosePhoto(file: File | undefined) {
		if (!file || !d || disabled) return;
		busy = 'photo';
		error = null;
		try {
			const p = await makePhoto(file);
			if (d.photo) URL.revokeObjectURL(d.photo.url);
			d.photo = p;
			changed();
		} catch (err) {
			error = `Can’t use that photo: ${message(err)}`;
		} finally {
			busy = null;
		}
	}

	function removePhoto() {
		if (!d) return;
		if (d.photo) URL.revokeObjectURL(d.photo.url);
		d.photo = savedPhoto ? null : undefined;
		changed();
	}

	// Each file goes in under a name every system can save, and not one the list has already.
	function addFiles(list: FileList | null | undefined) {
		if (!d || disabled || !list?.length) return;
		const big: string[] = [];
		let full = false;
		for (const file of list) {
			if (file.size > FILE_MAX) {
				big.push(file.name);
				continue;
			}
			if (d.files.length >= MAX_FILES) {
				full = true;
				break;
			}
			const name = freeName(
				fileName(file.name),
				d.files.map((f) => f.name)
			);
			d.files = [...d.files, { name, size: file.size, file }];
		}
		error =
			big.length || full
				? [
						big.length &&
							`Not added: ${big.join(', ')}, larger than ${FILE_MAX / 2 ** 20} MB, the most a file can be.`,
						full && `Not added: the Info takes ${MAX_FILES} files at most.`
					]
						.filter(Boolean)
						.join(' ')
				: null;
		changed();
	}

	function removeFile(name: string) {
		if (!d) return;
		d.files = d.files.filter((f) => f.name !== name);
		changed();
	}
</script>

{#if !editable}
	{#if hasLocalInfo(detail)}
		<InfoView
			info={detail.info}
			photo={savedPhoto}
			notes={detail.notes}
			files={savedFiles}
			noEntrance="Not set."
		/>
	{/if}
{:else if detail.info_problem}
	<section>
		<p class="hint">{detail.info_problem}</p>
	</section>
{:else if d}
	{#if !detail.info_writable}
		<section>
			<p class="note warn">This scan’s folder is read-only, so its info can’t be saved.</p>
		</section>
	{/if}

	<p class="status" class:failed={saved?.failed} role="status">
		{saved?.busy || saved?.failed
			? saved.text
			: drafts.dirty(detail.id)
				? 'Saving…'
				: saved
					? 'Saved'
					: 'Changes save by themselves'}
	</p>
	{#if error}<p class="error" role="alert">{error}</p>{/if}

	<section>
		<label class="field">
			Cave
			<input
				type="text"
				maxlength="200"
				placeholder={detail.saved_name}
				{disabled}
				bind:value={d.cave}
				oninput={changed}
			/>
		</label>
		<label class="field">
			Description
			<textarea
				rows="6"
				maxlength="5000"
				placeholder="How to find the entrance, what's inside, the trip…"
				{disabled}
				bind:value={d.description}
				oninput={changed}></textarea>
		</label>
	</section>

	<section>
		<h2>Entrance</h2>
		<EntranceMap
			bind:this={entranceMap}
			pin={d.entrance}
			area={d.entrance && d.share === 'approximate' ? roughly(d.entrance) : null}
			editable={!disabled}
			onpick={place}
			onclear={clearEntrance}
		/>
		<div class="photo">
			<label
				class="drop"
				class:over
				class:empty={!photo}
				class:off={disabled || busy === 'photo'}
				title={photo ? 'Click or drop a photo to change it' : undefined}
				ondragover={(e) => {
					if (disabled) return;
					e.preventDefault();
					over = true;
				}}
				ondragleave={() => (over = false)}
				ondrop={(e) => {
					e.preventDefault();
					e.stopPropagation();
					over = false;
					choosePhoto(e.dataTransfer?.files[0]);
				}}
			>
				{#if photo}
					<img src={photo} alt="The cave's entrance" />
				{:else}
					<span>
						{busy === 'photo' ? 'Making it smaller…' : 'Drop a photo here, or click to choose'}
					</span>
				{/if}
				<input
					type="file"
					accept="image/*"
					aria-label="Photo of the entrance"
					disabled={disabled || busy === 'photo'}
					onchange={(e) => {
						const f = e.currentTarget.files?.[0];
						e.currentTarget.value = '';
						choosePhoto(f);
					}}
				/>
			</label>
			{#if photo}<button class="remove" {disabled} onclick={removePhoto}>Remove</button>{/if}
		</div>
		<h3>Visitors see</h3>
		<Segmented
			label="What visitors see of the entrance"
			options={SHARES.map((s) => ({ ...s, disabled: disabled || !d.entrance }))}
			value={d.share}
			onselect={(v) => {
				d.share = v;
				changed();
				if (v === 'approximate') tick().then(() => entranceMap?.fit()); // the circle visitors see
			}}
		/>
		{#if d.entrance}
			<label class="alt">
				Altitude
				<input
					type="number"
					step="1"
					placeholder="optional"
					{disabled}
					value={d.entrance.alt ?? ''}
					oninput={(e) => setAlt(e.currentTarget.value)}
				/>
				m
			</label>
		{/if}
	</section>

	<section>
		<h2>Tags</h2>
		{#each TAG_GROUPS as g (g.id)}
			<h3>{g.label}</h3>
			<div class="tags" role="group" aria-label={g.label}>
				{#each TAGS.filter((t) => t.group === g.id) as t (t.id)}
					<Tag id={t.id} pressed={d.tags.includes(t.id)} {disabled} onclick={() => toggle(t.id)} />
				{/each}
			</div>
		{/each}
	</section>

	<section
		class="files-drop"
		class:over={overFiles}
		aria-labelledby="info-files"
		ondragover={(e) => {
			if (disabled || !e.dataTransfer?.types.includes('Files')) return;
			e.preventDefault();
			overFiles = true;
		}}
		ondragleave={() => (overFiles = false)}
		ondrop={(e) => {
			if (disabled) return;
			e.preventDefault();
			e.stopPropagation();
			overFiles = false;
			addFiles(e.dataTransfer?.files);
		}}
	>
		<h2 id="info-files">Files</h2>
		{#if d.files.length}
			<ul class="files">
				{#each d.files as f (f.name)}
					<li>
						{#if f.file}
							<span class="name" title={f.name}>{f.name}</span>
							<span class="new">saving…</span>
						{:else}
							<a class="name" href={fileUrl(f.name)} download={f.name} title="Download {f.name}">
								{f.name}
							</a>
						{/if}
						<span class="size">{fmtSize(f.size)}</span>
						<button
							class="del"
							{disabled}
							aria-label="Remove {f.name}"
							title="Remove it"
							onclick={() => removeFile(f.name)}
						>
							×
						</button>
					</li>
				{/each}
			</ul>
		{/if}
		<div class="buttons">
			<label class="button pick" class:disabled>
				Add files…
				<input
					type="file"
					multiple
					{disabled}
					onchange={(e) => {
						addFiles(e.currentTarget.files);
						e.currentTarget.value = '';
					}}
				/>
			</label>
		</div>
	</section>
{/if}

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

	.warn {
		color: $warn;
	}

	.photo {
		position: relative;
		margin-top: 10px;
	}

	// The photo, or room for one: click it to choose one, or drop one on it.
	.drop {
		display: block;
		border: 1px solid $line;
		border-radius: $radius;
		overflow: hidden;
		cursor: pointer;
		transition: border-color 0.15s;

		&.empty {
			border: 1.5px dashed #4a5464;
			height: 96px;
			display: flex;
			align-items: center;
			justify-content: center;
			padding: 0 12px;
			color: $muted;
			font-size: 13px;
			text-align: center;
		}

		&.over,
		&:hover:not(.off) {
			border-color: $accent;
		}

		&.off {
			cursor: default;
		}

		&:focus-within {
			@include focus-ring;
		}

		input {
			@include visually-hidden;
		}

		img {
			display: block;
			width: 100%;
			max-height: 260px;
			object-fit: cover;
		}
	}

	.remove {
		position: absolute;
		top: 8px;
		right: 8px;
		padding: 3px 10px;
		font-size: 12px;
		background: rgba(13, 16, 20, 0.88);
	}

	.alt {
		display: flex;
		align-items: center;
		gap: 8px;
		margin-top: 10px;
		font-size: 13px;
		color: $muted;

		input {
			width: 92px;
			padding: 6px 8px;
			color: $text;
		}
	}

	.tags {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}

	h2 + h3 {
		margin-top: 0;
	}

	.field {
		display: flex;
		flex-direction: column;
		gap: 4px;
		font-size: 13px;
		color: $muted;

		input,
		textarea {
			color: $text;
		}

		textarea {
			resize: vertical;
			line-height: 1.45;
		}

		& + .field {
			margin-top: 10px;
		}
	}

	.files-drop {
		transition: background 0.15s;

		&.over {
			background: $accent-t;
		}
	}

	ul.files {
		list-style: none;
		padding: 0;
		margin: 0;

		li {
			display: flex;
			align-items: center;
			gap: 8px;
			min-height: 28px;
			font-size: 13px;
		}

		.name {
			flex: 1;
			min-width: 0;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
		}

		a {
			color: $accent;
		}

		.new {
			color: $warn;
			font-size: 12px;
			flex: none;
		}

		.size {
			color: $muted;
			flex: none;
		}

		.del {
			flex: none;
			padding: 0 8px;
			line-height: 22px;
		}
	}

	.status {
		margin: 0 0 12px;
		font-size: 12.5px;
		color: $muted;

		&.failed {
			color: $error;
		}
	}

	.error {
		@include footer-error;
		margin: 0 0 12px;
	}
</style>
