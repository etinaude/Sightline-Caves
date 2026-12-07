<script lang="ts">
	// A scan on this computer's Info tab. Signed in to edit, a form: its name, cave and notes; the
	// entrance photo, the tags, the description, the entrance (on the map, or typed or pasted) with
	// how precisely it goes online; and files added to it (only kept, to download). Nothing is
	// written until Save info, which writes info.json, the photo and the files into the scan's own
	// folder. When the scan is published, its online info can then be brought up to date without
	// uploading the points again. Otherwise, read-only, as on the website.
	import { tick } from 'svelte';
	import { account } from '#lib/account.svelte.ts';
	import { apiJson, message, tokenUrl } from '#lib/api.ts';
	import Alert from '#lib/components/Alert.svelte';
	import EntranceMap from '#lib/components/EntranceMap.svelte';
	import InfoView from '#lib/components/InfoView.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import Tag from '#lib/components/Tag.svelte';
	import { fmtSize } from '#lib/files.ts';
	import {
		COORDS_HELP,
		FILE_MAX,
		fileName,
		fmtCoords,
		freeName,
		hasLocalInfo,
		MAX_FILES,
		parseCoords,
		roughly,
		sortTags,
		TAG_GROUPS,
		TAGS,
		type ShareT
	} from '#lib/info.ts';
	import { drafts, isDirty, makePhoto, onlineMatches, updateOnline } from '#lib/info.svelte.ts';
	import type { CloudScanT, InfoAnswerT, ScanDetailT } from '#lib/types/types.ts';

	let {
		detail,
		editable,
		published,
		onchange
	}: {
		detail: ScanDetailT;
		editable: boolean;
		published?: CloudScanT; // the online scan published from it, if any
		onchange: (state: InfoAnswerT) => void;
	} = $props();

	const SHARES: { value: ShareT; label: string; title: string }[] = [
		{ value: 'exact', label: 'Exact', title: 'Visitors see exactly where it is' },
		{ value: 'approximate', label: 'About 1 km', title: 'Visitors see a circle about 2 km across' },
		{ value: 'none', label: 'Not online', title: 'Visitors don’t see where it is' }
	];

	let busy = $state<'save' | 'photo' | 'online' | null>(null);
	let saving = $state(''); // the file being saved
	let error = $state<{ title: string; text: string } | null>(null);
	let coordsError = $state<string | null>(null);
	let justSaved = $state(false);
	let over = $state(false); // a file dragged over the photo
	let overFiles = $state(false); // files dragged over the list
	let coordsBox = $state<HTMLInputElement>();
	let entranceMap = $state<ReturnType<typeof EntranceMap>>();

	let d = $derived(drafts.all[detail.id]);
	let dirty = $derived(d ? isDirty(d) : false);
	let disabled = $derived(!detail.info_writable || busy === 'save');
	let savedPhoto = $derived(
		detail.info_photo
			? tokenUrl(`library/${detail.id}/info/photo?v=${detail.info_photo.modified}`)
			: null
	);
	let photo = $derived(d?.photo === undefined ? savedPhoto : (d.photo?.url ?? null));
	let shareHint = $derived.by(() => {
		if (!d?.entrance) return 'Set the entrance first.';
		if (d.share === 'exact') return 'Online, visitors see exactly where the entrance is.';
		if (d.share === 'none') return 'Online, visitors don’t see where it is. It’s kept here.';
		return `Online, visitors see the dashed circle (about 2 km across, around ${fmtCoords(roughly(d.entrance), 2)}). The exact spot is kept here.`;
	});
	let inSync = $derived(published ? onlineMatches(published, detail) : true);
	let savedFiles = $derived(
		detail.info_files.map((f) => ({ name: f.name, size: f.size, href: fileUrl(f.name) }))
	);

	// The draft begins from what's saved (or carries on from before: another tab, say).
	$effect.pre(() => {
		if (editable && !drafts.all[detail.id]) drafts.get(detail.id, detail);
	});

	const fileUrl = (name: string) =>
		tokenUrl(`library/${detail.id}/info/files/${encodeURIComponent(name)}`);

	const changed = () => (justSaved = false);

	function toggle(id: string) {
		if (!d) return;
		d.tags = d.tags.includes(id) ? d.tags.filter((t) => t !== id) : sortTags([...d.tags, id]);
		changed();
	}

	function place(lat: number, lon: number) {
		if (!d || disabled) return;
		d.entrance = { lat: round(lat), lon: round(lon), alt: d.entrance?.alt ?? null };
		d.coords = fmtCoords(d.entrance);
		coordsError = null;
		changed();
	}

	const round = (v: number) => Math.round(v * 1e6) / 1e6; // 0.1 m, finer than a click

	// What's typed or pasted in the position box, once it's finished (Enter, leaving the box, or a
	// paste).
	function applyCoords() {
		if (!d) return;
		const text = d.coords.trim();
		if (!text) {
			d.entrance = null;
			coordsError = null;
			return;
		}
		if (d.entrance && text === fmtCoords(d.entrance)) {
			coordsError = null;
			return; // as shown: nothing typed since
		}
		const p = parseCoords(text);
		if ('error' in p) {
			coordsError = p.error;
			return;
		}
		place(p.lat, p.lon);
		entranceMap?.show(p);
	}

	function setAlt(value: string) {
		if (!d?.entrance) return;
		const v = value.trim() === '' ? null : Number(value);
		d.entrance = { ...d.entrance, alt: v === null || !Number.isFinite(v) ? null : v };
		changed();
	}

	function clearEntrance() {
		if (!d) return;
		d.entrance = null;
		d.coords = '';
		coordsError = null;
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
			error = { title: 'Can’t use that photo', text: message(err) };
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

	// Files chosen or dropped: added to the list (saved with the rest), each under a name every
	// system can save, and not one the list has already.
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
				? {
						title: 'Not added',
						text: [
							big.length &&
								`${big.join(', ')}: larger than ${FILE_MAX / 2 ** 20} MB, the most a file can be.`,
							full && `The Info takes ${MAX_FILES} files at most.`
						]
							.filter(Boolean)
							.join(' ')
					}
				: null;
		changed();
	}

	function removeFile(name: string) {
		if (!d) return;
		d.files = d.files.filter((f) => f.name !== name);
		changed();
	}

	function undo() {
		drafts.reset(detail.id, detail);
		coordsError = null;
		error = null;
	}

	async function save() {
		if (!d || !dirty) return;
		applyCoords();
		if (coordsError) {
			coordsBox?.focus(); // the box says what's wrong, maybe out of sight
			return;
		}
		busy = 'save';
		error = null;
		try {
			const state = await drafts.save(detail.id, d, (what) => (saving = what));
			onchange(state);
			drafts.reset(detail.id, { ...detail, ...state });
			justSaved = true;
		} catch (err) {
			error = { title: 'Not saved', text: message(err) };
			// Some of it may be saved (the files before the one that failed): that's what the
			// changes are now from, so saving again does only the rest.
			try {
				const state = await apiJson<InfoAnswerT>(`library/${detail.id}/info`);
				onchange(state);
				d.base = { ...detail, ...state };
			} catch {
				// Not reachable: the message above says why.
			}
		} finally {
			busy = null;
			saving = '';
		}
	}

	async function putOnline() {
		if (!published) return;
		busy = 'online';
		error = null;
		try {
			await updateOnline(published, detail.id, detail);
		} catch (err) {
			error = { title: 'Not updated online', text: message(err) };
		} finally {
			busy = null;
		}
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
	{:else}
		<section><p class="hint">Nothing about the cave yet.</p></section>
	{/if}
{:else if detail.info_problem}
	<section>
		<p class="hint">{detail.info_problem}</p>
	</section>
{:else if d}
	{#if !detail.info_writable}
		<section>
			<p class="note warn">
				This scan’s folder is read-only, so its info can’t be saved there. Copy the scan somewhere
				you can write to, or change the folder’s permissions.
			</p>
		</section>
	{/if}

	<section>
		<h2>Details</h2>
		<label class="field">
			Name
			<input
				type="text"
				maxlength="200"
				placeholder={detail.saved_name}
				{disabled}
				bind:value={d.name}
				oninput={changed}
			/>
		</label>
		<label class="field">
			Cave
			<input
				type="text"
				maxlength="200"
				placeholder="optional"
				{disabled}
				bind:value={d.cave}
				oninput={changed}
			/>
		</label>
		<label class="field">
			Notes
			<textarea
				rows="3"
				maxlength="5000"
				placeholder="optional: about this scan (the trip, who, the kit…)"
				{disabled}
				bind:value={d.notes}
				oninput={changed}></textarea>
		</label>
		<p class="hint">
			The list groups scans by cave. Left empty, the name is the one it was saved as ({detail.saved_name}).
		</p>
	</section>

	<section>
		<h2>Photo of the entrance</h2>
		<div
			class="drop"
			class:over
			class:empty={!photo}
			role="group"
			aria-label="Photo of the entrance"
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
				<p>{busy === 'photo' ? 'Making it smaller…' : 'Drop a photo here'}</p>
			{/if}
		</div>
		<div class="buttons">
			<label class="button pick" class:disabled={disabled || busy === 'photo'}>
				{photo ? 'Choose another…' : 'Choose a photo…'}
				<input
					type="file"
					accept="image/*"
					disabled={disabled || busy === 'photo'}
					onchange={(e) => {
						const f = e.currentTarget.files?.[0];
						e.currentTarget.value = '';
						choosePhoto(f);
					}}
				/>
			</label>
			{#if photo}<button {disabled} onclick={removePhoto}>Remove</button>{/if}
		</div>
		<p class="hint">Kept at most 1600 px across, without the camera’s details (GPS included).</p>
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

	<section>
		<h2 id="info-description">Description</h2>
		<textarea
			class="description"
			rows="6"
			maxlength="5000"
			placeholder="How to find the entrance, what's inside, who to ask…"
			aria-labelledby="info-description"
			{disabled}
			bind:value={d.description}
			oninput={changed}></textarea>
		<p class="hint">About the cave. The notes, under Details, are about this scan.</p>
	</section>

	<section>
		<h2>Entrance</h2>
		<EntranceMap
			bind:this={entranceMap}
			pin={d.entrance}
			area={d.entrance && d.share === 'approximate' ? roughly(d.entrance) : null}
			editable={!disabled}
			onpick={place}
		/>
		<p class="hint">Click the map to put the entrance there, or drag the pin.</p>
		<div class="where">
			<label class="field grow">
				Latitude, longitude
				<input
					type="text"
					placeholder="51.23456, -2.34567"
					title={COORDS_HELP + ', or paste a map link'}
					aria-invalid={coordsError ? 'true' : undefined}
					{disabled}
					bind:this={coordsBox}
					bind:value={d.coords}
					onkeydown={(e) => e.key === 'Enter' && applyCoords()}
					onblur={applyCoords}
					onpaste={() => setTimeout(applyCoords)}
				/>
			</label>
			<label class="field alt">
				Altitude (m)
				<input
					type="number"
					step="1"
					placeholder="optional"
					disabled={disabled || !d.entrance}
					value={d.entrance?.alt ?? ''}
					oninput={(e) => setAlt(e.currentTarget.value)}
				/>
			</label>
		</div>
		{#if coordsError}<p class="error" role="alert">{coordsError}</p>{/if}
		{#if d.entrance}
			<div class="buttons">
				<button {disabled} onclick={clearEntrance}>Clear the entrance</button>
			</div>
		{/if}
		<h3>Shown online</h3>
		<Segmented
			label="How the entrance shows online"
			options={SHARES.map((s) => ({ ...s, disabled: disabled || !d.entrance }))}
			value={d.share}
			onselect={(v) => {
				d.share = v;
				changed();
				if (v === 'approximate') tick().then(() => entranceMap?.fit()); // the circle visitors see
			}}
		/>
		<p class="hint">{shareHint}</p>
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
							<span class="new">not saved</span>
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
							title="Remove it (when the info is saved)"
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
		<p class="hint">
			A survey, a PDF, a trip report: kept with the scan, as they are, for anyone to download
			(online too, once published). Or drop them here.
		</p>
	</section>

	{#if published && account.owner}
		<section>
			<h2>Published</h2>
			{#if inSync}
				<p class="note">
					<span class="ok">✓</span> <a href="/scans/{published.id}#tab=info">{published.name}</a> online
					shows this info.
				</p>
			{:else}
				<p class="note">
					<a href="/scans/{published.id}#tab=info">{published.name}</a> online shows older info.
					{dirty ? 'Save first: what’s saved here goes online.' : ''}
				</p>
				<div class="buttons">
					<button disabled={dirty || busy !== null} onclick={putOnline}>
						{busy === 'online' ? 'Updating…' : 'Update online info'}
					</button>
				</div>
			{/if}
		</section>
	{/if}

	{#if error}<Alert title={error.title} text={error.text} small scroll />{/if}

	<div class="savebar">
		<button
			class="primary"
			disabled={!dirty || busy !== null || !detail.info_writable}
			onclick={save}
		>
			{busy === 'save' ? 'Saving…' : 'Save info'}
		</button>
		<button disabled={!dirty || busy !== null} onclick={undo}>Undo changes</button>
		<span class="status" class:warn={dirty && !saving} class:ok={!dirty && justSaved}>
			{saving ? `Saving ${saving}…` : dirty ? 'Unsaved changes' : justSaved ? 'Saved' : ''}
		</span>
	</div>
{/if}

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

	.note {
		margin: 0;
		font-size: 13px;
		line-height: 1.45;

		a {
			color: $accent;
		}
	}

	.warn {
		color: $warn;
	}

	.ok {
		color: $ok;
	}

	.drop {
		border: 1px solid $line;
		border-radius: $radius;
		overflow: hidden;
		transition: border-color 0.15s;

		&.empty {
			border: 1.5px dashed #4a5464;
			height: 120px;
			display: flex;
			align-items: center;
			justify-content: center;
			color: $muted;
			font-size: 13px;
		}

		&.over {
			border-color: $accent;
		}

		img {
			display: block;
			width: 100%;
			max-height: 260px;
			object-fit: cover;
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

	.description {
		display: block;
		width: 100%;
		resize: vertical;
		line-height: 1.45;
	}

	.where {
		display: flex;
		gap: 8px;
		margin-top: 10px;

		.grow {
			flex: 1;
			min-width: 0;
		}

		input {
			padding: 6px 8px; // the same height as the position box
		}

		.alt input {
			width: 92px;
		}

		input[aria-invalid] {
			border-color: $error;
		}
	}

	.error {
		color: $error;
		font-size: 12.5px;
		line-height: 1.45;
		margin: 6px 0 0;
	}

	// Files dragged over the section: it takes them.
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

	// A file input that looks like the other buttons (as on ScanEdit's picture).
	.pick {
		@include button-look;
		display: inline-block;
		font-size: 14px;
		position: relative;

		&.disabled {
			opacity: 0.45;
			pointer-events: none;
		}

		input {
			position: absolute;
			width: 1px;
			height: 1px;
			opacity: 0;
		}

		&:focus-within {
			@include focus-ring;
		}
	}

	// Saving stays in reach however far the form is scrolled.
	.savebar {
		position: sticky;
		bottom: -16px; // over the panel's own padding, which sticking leaves out
		display: flex;
		align-items: center;
		gap: 8px;
		margin: 12px -16px -16px;
		padding: 10px 16px 12px;
		background: $panel-solid;
		border-top: 1px solid $line;
		z-index: 1;

		button {
			flex: none;
			white-space: nowrap;
		}

		.status {
			font-size: 13px;
			margin-left: auto;
			text-align: right;
			overflow: hidden;
			text-overflow: ellipsis;
			white-space: nowrap;
			min-width: 0;
		}
	}
</style>
