import { describe, expect, test } from 'bun:test';
import {
	emptyInfo,
	fmtCoords,
	hasInfo,
	knownTags,
	parseCoords,
	roughly,
	sameCloud,
	sortTags,
	TAGS,
	toCloud,
	type InfoT
} from './info.ts';

const at = (text: string) => {
	const p = parseCoords(text);
	return 'error' in p ? p.error : [p.lat, p.lon];
};

describe('parseCoords', () => {
	test('decimal degrees, latitude first', () => {
		expect(at('51.23456, -2.34567')).toEqual([51.23456, -2.34567]);
		expect(at('  51.23456 -2.34567 ')).toEqual([51.23456, -2.34567]);
		expect(at('-33.9;18.4')).toEqual([-33.9, 18.4]);
	});

	test('hemisphere letters, before or after, in either order', () => {
		expect(at('51.5 N, 2.25 W')).toEqual([51.5, -2.25]);
		expect(at('N51.5 W2.25')).toEqual([51.5, -2.25]);
		expect(at('2.25W 51.5N')).toEqual([51.5, -2.25]);
		expect(at('s 33.9 e 18.4')).toEqual([-33.9, 18.4]);
	});

	test('degrees, minutes and seconds', () => {
		expect(at(`51°14'4"N 2°20'44"W`)).toEqual([51.2344444, -2.3455556]);
		expect(at(`51° 30.5' N, 0° 7.25' W`)).toEqual([51.5083333, -0.1208333]);
		expect(at('51°14′4″N 2°20′44″W')).toEqual([51.2344444, -2.3455556]);
		expect(at('46.5°N 13.7°E')).toEqual([46.5, 13.7]);
	});

	test('map links', () => {
		expect(at('https://www.google.com/maps/@51.2345,-2.3456,15z')).toEqual([51.2345, -2.3456]);
		expect(at('https://www.openstreetmap.org/#map=16/51.2345/-2.3456')).toEqual([51.2345, -2.3456]);
		expect(at('https://www.openstreetmap.org/?mlat=51.2&mlon=-2.3#map=15/51.2/-2.3')).toEqual([
			51.2, -2.3
		]);
		expect(at('https://maps.google.com/?q=51.2%2C-2.3')).toEqual([51.2, -2.3]);
		expect(at('geo:51.2,-2.3?z=15')).toEqual([51.2, -2.3]);
		expect(at('https://example.org/cave')).toContain('no position');
	});

	test('refuses what is not a position', () => {
		for (const bad of ['', 'Mendip', '51.2', '51.2, -2.3, 300', '51 12 30 N', 'N51.2 N2.3x'])
			expect(at(bad)).toBeString();
		expect(at('91, 0')).toContain('Latitude');
		expect(at('0, 181')).toContain('Longitude');
		expect(at(`51°61'N 2°W`)).toContain('Minutes');
	});
});

describe('tags', () => {
	test('ids are unique slugs, and each tag has a label, a tip and an icon', () => {
		const ids = TAGS.map((t) => t.id);
		expect(new Set(ids).size).toBe(ids.length);
		expect(TAGS.length).toBeGreaterThanOrEqual(10);
		for (const t of TAGS) {
			expect(t.id).toMatch(/^[a-z0-9][a-z0-9-]{0,31}$/); // as the server checks them
			expect(t.label && t.tip && t.icon).toBeTruthy();
			expect(t.icon).toMatch(/^M[\d\s.,MmLlHhVvCcSsQqTtAaZz-]+$/);
		}
	});

	test('sorted in the list order, unknown ones kept at the end', () => {
		expect(sortTags(['starter', 'zzz', 'wet', 'zzz'])).toEqual(['wet', 'starter', 'zzz']);
		expect(knownTags(['starter', 'zzz', 'wet']).map((t) => t.id)).toEqual(['wet', 'starter']);
	});
});

describe('online info', () => {
	const info = (over: Partial<InfoT> = {}): InfoT => ({
		...emptyInfo(),
		description: ' A wet one ',
		tags: ['squeeze', 'wet'],
		entrance: { lat: 51.234567, lon: -2.345678, alt: 312 },
		...over
	});

	test('the entrance about a kilometre out by default', () => {
		expect(emptyInfo().entrance_online).toBe('approximate');
		expect(toCloud(info())).toEqual({
			description: 'A wet one',
			tags: ['wet', 'squeeze'],
			entrance: { lat: 51.23, lon: -2.35, alt: null },
			entranceApprox: true
		});
		expect(roughly({ lat: -0.004, lon: 179.996, alt: 5 })).toEqual({
			lat: -0,
			lon: 180,
			alt: null
		});
	});

	test('exactly, or not at all', () => {
		expect(toCloud(info({ entrance_online: 'exact' })).entrance).toEqual({
			lat: 51.234567,
			lon: -2.345678,
			alt: 312
		});
		const none = toCloud(info({ entrance_online: 'none' }));
		expect([none.entrance, none.entranceApprox]).toEqual([null, false]);
		expect(toCloud(info({ entrance: null })).entranceApprox).toBe(false);
	});

	test('compared by what they say', () => {
		expect(sameCloud(toCloud(info()), toCloud(info({ tags: ['wet', 'squeeze'] })))).toBe(true);
		expect(sameCloud(toCloud(info()), toCloud(info({ entrance_online: 'exact' })))).toBe(false);
		expect(sameCloud(undefined, toCloud(emptyInfo()))).toBe(true);
		expect(sameCloud(null, toCloud(info()))).toBe(false);
	});

	test('whether there is anything to show', () => {
		expect(hasInfo(null)).toBe(false);
		expect(hasInfo(toCloud(emptyInfo()))).toBe(false);
		expect(hasInfo(toCloud(emptyInfo()), true)).toBe(true);
		expect(hasInfo({ description: '', tags: ['not-a-tag'], entrance: null })).toBe(false);
		expect(hasInfo({ description: '', tags: ['bats'], entrance: null })).toBe(true);
	});

	test('formats coordinates', () => {
		expect(fmtCoords({ lat: 51.2, lon: -2.3456789 })).toBe('51.20000, -2.34568');
	});
});
