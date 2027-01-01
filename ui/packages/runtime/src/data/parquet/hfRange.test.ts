/// <reference types="node" />
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { HfReadError, isHfNotFound, latestYearPath, readParquetRows } from './hfRange';

// 404(원천 미존재)와 그 밖의 실패를 호출측이 갈라야 안내 문구가 갈린다.
// 공시뷰어에서 정기보고서를 제출하지 않는 종목(집합투자기구 등)이 404 로 오는데,
// 이것을 "로드 실패" 로 뭉뚱그리면 원천 부재가 우리 버그로 읽힌다.
describe('HfReadError', () => {
	it('message 는 기존 포맷을 유지한다 (문자열 소비처 하위호환)', () => {
		const e = new HfReadError('dart/panel/088980.parquet', 404, 'range probe 실패');
		expect(e.message).toBe('dart/panel/088980.parquet range probe 실패: 404');
		expect(e.path).toBe('dart/panel/088980.parquet');
		expect(e.status).toBe(404);
		expect(e).toBeInstanceOf(Error);
	});
});

describe('isHfNotFound', () => {
	it('404 만 true', () => {
		expect(isHfNotFound(new HfReadError('a.parquet', 404, 'range probe 실패'))).toBe(true);
	});

	it('그 밖의 상태는 false (재시도 여지가 있는 실패)', () => {
		for (const status of [403, 429, 500, 502, 503]) {
			expect(isHfNotFound(new HfReadError('a.parquet', status, '전체 읽기 실패'))).toBe(false);
		}
	});

	it('HfReadError 가 아닌 값은 false', () => {
		expect(isHfNotFound(new Error('a.parquet range probe 실패: 404'))).toBe(false);
		expect(isHfNotFound('404')).toBe(false);
		expect(isHfNotFound(null)).toBe(false);
		expect(isHfNotFound(undefined)).toBe(false);
	});
});

describe('latestYearPath', () => {
	const template = 'gov/prices/date/{year}.parquet';
	const reply = (status: Record<string, number>): typeof fetch =>
		(async (url: RequestInfo | URL) => {
			const code = status[String(url).match(/(\d{4})\.parquet/)?.[1] ?? ''] ?? 404;
			return new Response('x', { status: code, headers: { 'content-range': 'bytes 0-0/1' } });
		}) as typeof fetch;

	it('올해 파일이 아직 발행되지 않았으면 직전 연도를 준다', async () => {
		expect(await latestYearPath(template, 2027, reply({ 2026: 206 }))).toBe('gov/prices/date/2026.parquet');
		expect(await latestYearPath(template, 2027, reply({ 2026: 206, 2027: 206 }))).toBe('gov/prices/date/2027.parquet');
		expect(await latestYearPath('dart/scan/changes.parquet', 2027, reply({}))).toBe('dart/scan/changes.parquet');
	});

	it('읽기 장애를 미발행으로 보지 않는다', async () => {
		await expect(latestYearPath(template, 2027, reply({ 2027: 400 }))).rejects.toThrow('400');
	});
});

describe('readParquetRows tailRows', () => {
	it('행 수를 몰라도 마지막 행들만 읽는다', async () => {
		const bytes = new Uint8Array(readFileSync(new URL('../../../../../../tests/fixtures/005930.report.parquet', import.meta.url)));
		const fetchFn = (async (_url: RequestInfo | URL, init?: RequestInit) =>
			new Headers(init?.headers).get('range')
				? new Response(bytes.slice(0, 1), { status: 206, headers: { 'content-range': `bytes 0-0/${bytes.length}` } })
				: new Response(bytes)) as typeof fetch;
		const { rows: all } = await readParquetRows('a.parquet', { fetchFn });
		const { rows: tail } = await readParquetRows('a.parquet', { fetchFn, tailRows: 3 });
		expect(all.length).toBeGreaterThan(3);
		expect(tail).toEqual(all.slice(-3));
		expect((await readParquetRows('a.parquet', { fetchFn, tailRows: all.length + 5 })).rows).toHaveLength(all.length);
	});
});
