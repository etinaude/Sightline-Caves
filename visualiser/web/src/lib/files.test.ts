import { describe, expect, test } from 'bun:test';
import { disposition, fmtSize } from './files.ts';

describe('disposition', () => {
	test('saves under the scan name, with the file type', () => {
		expect(disposition('Cave 1', 'raw.laz')).toBe(
			`attachment; filename="Cave 1.laz"; filename*=UTF-8''Cave%201.laz`
		);
	});

	test('keeps .bin.gz-style double extensions', () => {
		expect(disposition('a', 'view.bin.gz')).toStartWith('attachment; filename="a.bin.gz"');
	});

	test('names that are not plain ASCII get a safe fallback and the exact name', () => {
		const d = disposition('Jama "Črna" (small)', 'small.ply');
		expect(d).toContain('filename="Jama __rna_ (small).ply"');
		expect(d).toContain(`filename*=UTF-8''${encodeURIComponent('Jama "Črna" (small).ply')}`);
		expect(d.match(/"/g)?.length).toBe(2); // quotes in the name can't end the filename early
	});
});

test('fmtSize', () => {
	expect(fmtSize(0)).toBeString();
	expect(fmtSize(1536 * 1024)).toContain('MB');
});
