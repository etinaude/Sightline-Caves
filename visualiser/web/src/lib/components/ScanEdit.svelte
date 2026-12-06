<script lang="ts">
	// The owner's changes to a published scan: who sees it, what it's called (and the scans it was
	// merged from), its files, and deleting it. Each change is saved to the online library at once
	// (the security rules let only the owner).
	import { goto } from '$app/navigation';
	import { isLocal } from '#lib/api.ts';
	import { cloud } from '#lib/cloud.svelte.ts';
	import Alert from '#lib/components/Alert.svelte';
	import Progress from '#lib/components/Progress.svelte';
	import Segmented from '#lib/components/Segmented.svelte';
	import { disposition, extOf, fmtSize } from '#lib/files.ts';
	import { fbMessage, fileStore, firebase } from '#lib/firebase.ts';
	import { library } from '#lib/library.svelte.ts';
	import type { CloudFileT, CloudScanT } from '#lib/types/types.ts';

	let { scan, onchange }: { scan: CloudScanT; onchange: (s: CloudScanT) => void } = $props();

	const RAW_TYPES: Record<string, string> = {
		'.laz': 'application/vnd.laszip',
		'.las': 'application/vnd.las',
		'.pcd': 'application/octet-stream',
		'.ply': 'application/octet-stream'
	};
	const FILES: { part: keyof CloudScanT['files']; label: string }[] = [
		{ part: 'small', label: 'Small copy (download)' },
		{ part: 'raw', label: 'Every point (download)' },
		{ part: 'view', label: 'Points for the viewer' },
		{ part: 'mesh', label: 'Walls for the viewer' },
		{ part: 'thumb', label: 'Picture from above' }
	];

	let form = $state({ name: '', cave: '', notes: '', labels: [] as string[] });
	let formFor = ''; // the scan the form was filled from
	let busy = $state<string | null>(null); // what's being saved
	let error = $state<string | null>(null);
	let saved = $state(false);
	let rawProgress = $state<number | null>(null);
	let rawTask: { cancel(): boolean } | null = null;

	$effect(() => {
		if (isLocal() && !library.loaded) library.refresh();
	});

	$effect.pre(() => {
		if (scan.id !== formFor) {
			formFor = scan.id;
			reset();
		}
	});

	function reset() {
		form = {
			name: scan.name,
			cave: scan.cave ?? '',
			notes: scan.notes ?? '',
			labels: [...scan.labels]
		};
		error = null;
	}

	let edits = $derived({
		name: form.name.trim(),
		cave: form.cave.trim() || null,
		notes: form.notes.trim() || null,
		labels: form.labels.map((l, i) => l.trim() || scan.labels[i])
	});
	let dirty = $derived(
		edits.name !== scan.name ||
			edits.cave !== scan.cave ||
			edits.notes !== scan.notes ||
			edits.labels.join('\n') !== scan.labels.join('\n')
	);
	// The local scan it was published from, when it's on this computer.
	let source = $derived(
		isLocal() && scan.source
			? library.scans.find((s) => s.folder === scan.source?.folder)
			: undefined
	);

	async function run(what: string, job: () => Promise<void>) {
		busy = what;
		error = null;
		saved = false;
		try {
			await job();
		} catch (err) {
			error = fbMessage(err);
		} finally {
			busy = null;
		}
	}

	const setPublic = (value: boolean) =>
		run('visibility', async () => {
			await cloud.update(scan.id, { public: value });
			onchange({ ...scan, public: value });
		});

	const save = () =>
		run('details', async () => {
			if (!edits.name) throw new Error('It needs a name.');
			await cloud.update(scan.id, edits);
			onchange({ ...scan, ...edits });
			saved = true;
		});

	const remove = () => {
		const ok = confirm(
			`Delete "${scan.name}" from the online library? Its files there are deleted too. Copies on computers aren't touched.`
		);
		if (!ok) return;
		return run('delete', async () => {
			await cloud.remove(scan.id);
			goto('/');
		});
	};

	// Put another file in place of the full-resolution copy (say one processed elsewhere). It goes
	// in a folder of its own, so links to the old one never give the new.
	async function replaceRaw(e: Event & { currentTarget: HTMLInputElement }) {
		const file = e.currentTarget.files?.[0];
		e.currentTarget.value = '';
		if (!file) return;
		const ext = extOf(file.name);
		if (!RAW_TYPES[ext]) {
			error = 'That kind of file can’t be the full copy: use LAZ, LAS, PCD or PLY.';
			return;
		}
		await run('raw', async () => {
			const { storage, st } = await fileStore();
			const { db, fs } = await firebase();
			const name = `raw${ext}`;
			const path = `scans/${scan.id}/${Date.now().toString(36)}/${name}`;
			const ref = st.ref(storage, path);
			const task = st.uploadBytesResumable(ref, file, {
				contentType: RAW_TYPES[ext],
				cacheControl: 'public, max-age=31536000, immutable',
				contentDisposition: disposition(scan.name, name)
			});
			rawTask = task;
			rawProgress = 0;
			try {
				await new Promise<void>((resolve, reject) =>
					task.on(
						'state_changed',
						(s) => (rawProgress = s.bytesTransferred / Math.max(1, s.totalBytes)),
						reject,
						resolve
					)
				);
			} finally {
				rawTask = null;
				rawProgress = null;
			}
			const raw: CloudFileT = {
				name,
				size: file.size,
				contentType: RAW_TYPES[ext],
				path,
				url: await st.getDownloadURL(ref)
			};
			await fs.updateDoc(fs.doc(db, 'scans', scan.id), {
				'files.raw': raw,
				updatedAt: fs.serverTimestamp()
			});
			const old = scan.files.raw?.path;
			onchange({ ...scan, files: { ...scan.files, raw } });
			if (old && old !== path) await st.deleteObject(st.ref(storage, old)).catch(() => {});
		});
	}
</script>

<section id="edit">
	<h2>Owner</h2>
	<Segmented
		label="Who sees it"
		options={[
			{ value: 'public', label: 'Public', title: 'Listed for everyone' },
			{ value: 'hidden', label: 'Hidden', title: 'Only you see it' }
		]}
		value={scan.public ? 'public' : 'hidden'}
		onselect={(v) => setPublic(v === 'public')}
	/>
	<p class="hint">
		{scan.public
			? 'Anyone can find and open it.'
			: 'Only you see it. (Anyone already given its download links can still use them.)'}
	</p>

	<label class="field">
		Name
		<input type="text" maxlength="200" bind:value={form.name} />
	</label>
	<label class="field">
		Cave
		<input type="text" maxlength="200" placeholder="optional" bind:value={form.cave} />
	</label>
	<label class="field">
		Notes
		<textarea rows="3" maxlength="5000" placeholder="optional" bind:value={form.notes}></textarea>
	</label>
	{#if form.labels.length > 1}
		<p class="sub">The scans it was merged from (the legend's names)</p>
		{#each form.labels as _, i (i)}
			<input
				type="text"
				class="label"
				maxlength="120"
				aria-label="Name of scan {i + 1}"
				bind:value={form.labels[i]}
			/>
		{/each}
	{/if}
	<div class="buttons">
		<button class="primary" disabled={!dirty || busy !== null} onclick={save}>
			{busy === 'details' ? 'Saving…' : 'Save changes'}
		</button>
		<button disabled={!dirty || busy !== null} onclick={reset}>Undo changes</button>
		{#if saved && !dirty}<span class="ok">Saved</span>{/if}
	</div>

	<h3>Files</h3>
	<ul class="files">
		{#each FILES as f (f.part)}
			{@const file = scan.files[f.part]}
			{#if file}
				<li>
					<a href={file.url} target="_blank" rel="noopener">{f.label}</a>
					<span>{fmtSize(file.size)}</span>
				</li>
			{/if}
		{/each}
	</ul>
	{#if rawProgress !== null}
		<Progress progress={rawProgress} message="Uploading the new full copy…" />
		<div class="buttons"><button onclick={() => rawTask?.cancel()}>Cancel</button></div>
	{:else}
		<label class="button replace">
			Replace the full copy…
			<input
				type="file"
				accept=".laz,.las,.pcd,.ply"
				disabled={busy !== null}
				onchange={replaceRaw}
			/>
		</label>
	{/if}
	{#if scan.source}
		<p class="hint">
			Published from {scan.source.folder}{source ? ', on this computer' : ''}{scan.percent
				? `, with ${scan.percent}% of the points in the small copy`
				: ''}.
		</p>
		{#if source}
			<div class="buttons">
				<a class="button" href="/local/{source.id}">Open the copy here</a>
				<a class="button" href="/publish/{source.id}">Publish again…</a>
			</div>
		{/if}
	{/if}

	{#if error}<Alert title="Not saved" text={error} small scroll />{/if}

	<h3>Delete</h3>
	<button class="danger" disabled={busy !== null} onclick={remove}>
		{busy === 'delete' ? 'Deleting…' : 'Delete from the online library'}
	</button>
</section>

<style lang="scss">
	@use 'variables' as *;
	@use 'mixins' as *;

	.field {
		display: flex;
		flex-direction: column;
		gap: 4px;
		margin-top: 10px;
		font-size: 13px;
		color: $muted;

		input,
		textarea {
			color: $text;
		}
	}

	.sub {
		margin: 12px 0 4px;
		font-size: 13px;
		color: $muted;
	}

	input.label {
		display: block;
		width: 100%;
		margin-top: 4px;
	}

	.ok {
		color: $ok;
		align-self: center;
		font-size: 13px;
	}

	ul.files {
		list-style: none;
		padding: 0;
		margin: 0 0 8px;

		li {
			display: flex;
			justify-content: space-between;
			gap: 8px;
			padding: 2px 0;
			font-size: 13px;
		}

		a {
			color: $accent;
		}

		span {
			color: $muted;
		}
	}

	.replace {
		@include button-look;
		display: inline-block;
		font-size: 14px;

		position: relative;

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

	.danger {
		border-color: $error;
		color: $error;
	}
</style>
