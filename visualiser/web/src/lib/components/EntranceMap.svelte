<script lang="ts">
	// The Info tab's small map of the entrance: a pin where it is exactly, or a 1 km circle where it
	// is roughly, on OpenStreetMap (or OpenTopoMap, with contours) tiles. Leaflet and the tiles load
	// only once a map is shown. Editable, a click puts the pin there and dragging moves it. When the
	// tiles can't load (offline) it says so over the map; the position still works without them.
	import { onMount, untrack } from 'svelte';
	import type * as Leaflet from 'leaflet';

	type PointT = { lat: number; lon: number };

	let {
		pin = null,
		area = null,
		editable = false,
		onpick
	}: {
		pin?: PointT | null; // the entrance, exactly
		area?: PointT | null; // the centre of a 1 km circle: where it is roughly
		editable?: boolean;
		onpick?: (lat: number, lon: number) => void;
	} = $props();

	const AREA_M = 1000;
	const OSM = '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';
	const PIN =
		'<svg viewBox="0 0 26 34" width="26" height="34" aria-hidden="true">' +
		'<path d="M13 33s11-12.4 11-20.5a11 11 0 0 0-22 0C2 20.6 13 33 13 33z" fill="#3fb6a8" stroke="#06231f" stroke-width="1.5"/>' +
		'<circle cx="13" cy="12.5" r="4.2" fill="#06231f"/></svg>';

	let box: HTMLDivElement;
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let offline = $state(false);
	let L: typeof Leaflet | null = null;
	let map: Leaflet.Map | null = null;
	let marker: Leaflet.Marker | null = null;
	let circle: Leaflet.Circle | null = null;

	const wrap = (lon: number) => ((((lon + 180) % 360) + 360) % 360) - 180;

	onMount(() => {
		let gone = false;
		let resize: ResizeObserver | undefined;
		import('#lib/leaflet.ts').then(
			(m) => {
				if (gone) return;
				L = m.L;
				create();
				status = 'ready';
				// The panel can be hidden and shown again, which Leaflet doesn't notice by itself.
				resize = new ResizeObserver(() => map?.invalidateSize());
				resize.observe(box);
			},
			() => !gone && (status = 'failed')
		);
		return () => {
			gone = true;
			resize?.disconnect();
			map?.remove();
			map = marker = circle = null;
		};
	});

	$effect(() => {
		const [p, a] = [pin, area];
		if (status === 'ready') untrack(() => draw(p, a));
	});

	// Tiles that never load, on any layer shown so far: offline, or the tile server is down.
	function tiles(url: string, attribution: string, maxZoom: number) {
		const layer = L!.tileLayer(url, { attribution, maxZoom, subdomains: 'abc' });
		let loaded = 0;
		layer.on('tileload', () => {
			loaded++;
			offline = false;
		});
		layer.on('tileerror', () => {
			if (!loaded) offline = true;
		});
		return layer;
	}

	function create() {
		const l = L!;
		const street = tiles('https://tile.openstreetmap.org/{z}/{x}/{y}.png', OSM, 19);
		const topo = tiles(
			'https://{s}.tile.opentopomap.org/{z}/{x}/{y}.png',
			`${OSM}, SRTM | &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)`,
			17
		);
		map = l.map(box, {
			center: [20, 0],
			zoom: 1,
			layers: [street],
			worldCopyJump: true,
			// Scrolling the panel mustn't zoom the map: the wheel zooms once the map is clicked.
			scrollWheelZoom: false
		});
		map.attributionControl.setPrefix(false);
		l.control.layers({ Map: street, Topo: topo }, undefined, { position: 'topright' }).addTo(map);
		l.control.scale({ imperial: false }).addTo(map);
		map.on('focus', () => map?.scrollWheelZoom.enable());
		map.on('blur', () => map?.scrollWheelZoom.disable());
		map.on('baselayerchange', () => (offline = false));
		if (editable) map.on('click', (e) => onpick?.(e.latlng.lat, wrap(e.latlng.lng)));
		draw(pin, area, true);
	}

	// Show a position typed in, close enough to check it (a click leaves the view where it is).
	export function show(p: PointT) {
		if (map && L) map.setView(L.latLng(p.lat, p.lon), Math.max(map.getZoom(), 14));
	}

	// Show all of the circle, and the pin with it.
	export function fit() {
		if (!map || !circle) return;
		const b = circle.getBounds();
		if (marker) b.extend(marker.getLatLng());
		map.fitBounds(b, { padding: [8, 8] });
	}

	function draw(p: PointT | null, a: PointT | null, first = false) {
		const l = L;
		if (!map || !l) return;
		if (p) {
			const at = l.latLng(p.lat, p.lon);
			if (marker) marker.setLatLng(at);
			else {
				marker = l
					.marker(at, {
						icon: l.divIcon({
							className: 'entrance-pin',
							html: PIN,
							iconSize: [26, 34],
							iconAnchor: [13, 33]
						}),
						draggable: editable,
						keyboard: false,
						alt: 'The entrance'
					})
					.addTo(map);
				marker.on('dragend', () => {
					const q = marker!.getLatLng();
					onpick?.(q.lat, wrap(q.lng));
				});
			}
		} else {
			marker?.remove();
			marker = null;
		}
		if (a) {
			const at = l.latLng(a.lat, a.lon);
			const style = { dashArray: p ? '5 5' : undefined, fillOpacity: p ? 0.06 : 0.14 };
			if (circle) circle.setLatLng(at).setStyle(style);
			else
				circle = l
					.circle(at, { radius: AREA_M, color: '#3fb6a8', weight: 2, interactive: false, ...style })
					.addTo(map);
		} else {
			circle?.remove();
			circle = null;
		}
		// Into view at first, and when it moves out of sight (typed in, say).
		const target = p ?? a;
		if (!target) {
			if (first) map.setView([20, 0], 1);
			return;
		}
		const at = l.latLng(target.lat, target.lon);
		if (first || !map.getBounds().contains(at)) {
			if (circle && (first || !p)) fit();
			else map.setView(at, first ? 14 : Math.max(map.getZoom(), 13));
		}
	}
</script>

<div class="wrap" class:editable>
	<div class="map" bind:this={box}></div>
	{#if status === 'failed'}
		<p class="over">The map couldn't load: are you online?</p>
	{:else if offline}
		<p class="over">Map tiles couldn't load: are you online?</p>
	{/if}
</div>

<style lang="scss">
	@use 'variables' as *;

	.wrap {
		position: relative;
		// Its own stacking context, so Leaflet's layers stay under the panel's sticky tab bar.
		z-index: 0;
		isolation: isolate;
		border: 1px solid $line;
		border-radius: $radius;
		overflow: hidden;
	}

	.map {
		height: 220px;
		background: $field;
		font: inherit;
		font-size: 12px;
	}

	.editable :global(.leaflet-grab) {
		cursor: crosshair;
	}

	.editable :global(.leaflet-dragging .leaflet-grab) {
		cursor: move;
	}

	.map :global(.entrance-pin) {
		background: none;
		border: 0;
	}

	.over {
		position: absolute;
		left: 8px;
		right: 8px;
		bottom: 26px;
		margin: 0;
		padding: 6px 10px;
		border-radius: $radius;
		background: rgba(13, 16, 20, 0.88);
		color: $text;
		font-size: 12.5px;
		text-align: center;
		z-index: 1000;
		pointer-events: none;
	}
</style>
