import { describe, expect, test } from 'bun:test';
import {
	aboutText,
	emptyInfo,
	fileName,
	fmtCoords,
	freeName,
	hasInfo,
	hasLocalInfo,
	hasOnlineInfo,
	knownTags,
	parseCoords,
	roughly,
	sameCloud,
	sortTags,
	TAG_GROUPS,
	TAGS,
	toCloud,
	typeOf,
	type InfoT
} from './info.ts';
import type { CloudScanT, ScanDetailT } from './types/types.ts';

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

	test('each in a group shown, and each group with tags; the cave itself first', () => {
		const groups = TAG_GROUPS.map((g) => g.id);
		for (const t of TAGS) expect(groups).toContain(t.group);
		for (const g of groups) expect(TAGS.some((t) => t.group === g)).toBe(true);
		expect(groups[0]).toBe('cave');
		expect(TAGS.filter((t) => t.group === 'cave').map((t) => t.id)).toContain('through-trip');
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

describe('whether the Info tab has anything', () => {
	const none = { description: '', tags: [], entrance: null };
	const online = (over: Partial<CloudScanT> = {}) =>
		({ info: none, notes: '', attachments: null, files: {}, ...over }) as CloudScanT;
	const local = (over: Partial<ScanDetailT> = {}) =>
		({ info: none, notes: '', info_photo: null, info_files: [], ...over }) as ScanDetailT;

	test('online: the Info, the entrance photo, the notes or a file', () => {
		expect(hasOnlineInfo(online())).toBe(false);
		expect(hasOnlineInfo(online({ info: null }))).toBe(false);
		expect(hasOnlineInfo(online({ notes: 'Wet' }))).toBe(true);
		expect(hasOnlineInfo(online({ attachments: [] }))).toBe(false);
		const f = { name: 'a.pdf', size: 1, contentType: '', path: '', url: '' };
		expect(hasOnlineInfo(online({ attachments: [f] }))).toBe(true);
		expect(hasOnlineInfo(online({ files: { entrance: f } as CloudScanT['files'] }))).toBe(true);
		expect(hasOnlineInfo(online({ info: { ...none, tags: ['bats'] } }))).toBe(true);
	});

	test('here: the Info, its photo, the notes or a file', () => {
		expect(hasLocalInfo(local())).toBe(false);
		expect(hasLocalInfo(local({ notes: 'Wet' }))).toBe(true);
		const f = { name: 'a.pdf', size: 1, modified: 0 };
		expect(hasLocalInfo(local({ info_photo: { ...f, name: 'photo.jpg' } }))).toBe(true);
		expect(hasLocalInfo(local({ info_files: [f] }))).toBe(true);
	});
});

describe('files added to the Info', () => {
	test('names any system can save, as info.py checks them', () => {
		expect(fileName('Survey 2026.pdf')).toBe('Survey 2026.pdf');
		expect(fileName('a/b\\c:d?.txt')).toBe('a_b_c_d_.txt');
		expect(fileName('.hidden')).toBe('hidden');
		expect(fileName('notes. ')).toBe('notes');
		expect(fileName('...')).toBe('file');
		expect(fileName('con.txt')).toBe('_con.txt');
		expect(fileName('Con')).toBe('_Con');
		expect(fileName('console.txt')).toBe('console.txt');
		expect(fileName('Cafe\u0301.txt')).toBe('Caf\u00e9.txt'); // as one character
	});

	test('a long name is cut from its end, keeping the extension', () => {
		const long = fileName(`${'x'.repeat(200)}.pdf`);
		expect([...long].length).toBe(120);
		expect(long).toEndWith('x.pdf');
		expect([...fileName('🦇'.repeat(130))].length).toBe(120); // characters, not UTF-16 units
	});

	test('a name taken already gets a number, ignoring case', () => {
		expect(freeName('a.pdf', [])).toBe('a.pdf');
		expect(freeName('a.pdf', ['A.PDF'])).toBe('a (2).pdf');
		expect(freeName('a.pdf', ['a.pdf', 'a (2).pdf'])).toBe('a (3).pdf');
		expect(freeName('notes', ['notes'])).toBe('notes (2)');
		const long = `${'x'.repeat(116)}.pdf`;
		const next = freeName(long, [long]);
		expect(next).toEndWith(' (2).pdf');
		expect([...next].length).toBeLessThanOrEqual(120);
	});

	test('what a file is, for Storage', () => {
		expect(typeOf('Survey.PDF')).toBe('application/pdf');
		expect(typeOf('a.tar.gz')).toBe('application/octet-stream');
		expect(typeOf('README')).toBe('application/octet-stream');
	});
});

test('the description and the notes read as one text', () => {
	expect(aboutText(' Shakehole by the wall. ', ' Trip 4, wet. ')).toBe(
		'Shakehole by the wall.\n\nTrip 4, wet.'
	);
	expect(aboutText('', 'Trip 4, wet.')).toBe('Trip 4, wet.');
	expect(aboutText('Shakehole.', null)).toBe('Shakehole.');
	expect(aboutText(undefined, '  ')).toBe('');
});
