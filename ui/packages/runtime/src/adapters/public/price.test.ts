// 주가 포트가 발행 파일과 네이버 최근 시세를 이어 붙이고 실제 원천을 알려 주는지 확인한다.
import { beforeAll, describe, expect, it, vi } from 'vitest';
import { priceSourceText, type Candle, type PricePort } from '@dartlab/ui-contracts';
import type { DataCore } from '../../data/fetch/request';

type Row = Record<string, unknown>;
const bar = (date: string, close: number): Row => ({ date, open: close, high: close, low: close, close, volume: 10 });
const candle = (t: string, c: number): Candle => ({ t, o: c, h: c, l: c, c, v: 10 });

/** 경로별로 정해 둔 행을 돌려주는 작업대. 없는 파일은 통파일 null, 범위 읽기 오류다. */
function core(files: Record<string, Row[]>, naver: Candle[] = []): DataCore {
	return {
		request: async () => ({ candles: naver }),
		requestParquetWholeFile: async ({ path }: { path: string }) => files[path] ?? null,
		requestParquetRows: async ({ path, filter }: { path: string; filter?: { ticker?: { $eq: string } } }) => {
			const rows = files[path];
			if (!rows) throw new Error(`${path} 404`);
			return rows.filter((r) => r.ticker === filter?.ticker?.$eq);
		},
		requestBytes: async () => new ArrayBuffer(0),
		clear: () => {}
	} as unknown as DataCore;
}

describe('publicPricePort.initial', () => {
	let publicPricePort: (core?: DataCore) => PricePort;
	beforeAll(async () => {
		vi.stubGlobal('window', {}); // 시세 원천은 브라우저에서만 읽는다
		({ publicPricePort } = await import('./createPublicRuntime'));
	});

	it('국내: 정부 시세가 멈춘 뒤의 봉은 네이버 구간으로 알려 준다', async () => {
		const files = {
			'gov/prices/company/000660.parquet': [bar('20261203', 1200000), bar('20261204', 1253000)],
			'gov/prices/recent.parquet': [{ stockCode: '000660', ...bar('20261204', 1253000) }]
		};
		const naver = [candle('20261204', 1253000), candle('20261229', 1150000), candle('20261230', 1129000)];
		const prices = await publicPricePort(core(files, naver)).initial('000660', 2026);
		expect(prices?.candles.at(-1)?.c).toBe(1129000);
		expect(prices?.segments).toEqual([
			{ source: 'gov', from: '20261203' },
			{ source: 'naver', from: '20261229' }
		]);
		expect(priceSourceText(prices!.segments, 'kr')).toBe(
			'금융위원회·한국거래소 (공공데이터포털), 2026-12-29부터 네이버 금융'
		);
	});

	it('미국: 회사별 이력에 전 종목 최근 이력의 그 종목만 잇고 원천을 구분한다', async () => {
		const files = {
			'edgar/prices/company/AAPL.parquet': [bar('20251126', 270), bar('20251128', 272), bar('20260626', 283.78)],
			'edgar/prices/daily.parquet': [
				{ ticker: 'AAPL', ...bar('20251128', 272) },
				{ ticker: 'AAPL', ...bar('20261230', 339.98) },
				{ ticker: 'MSFT', ...bar('20261231', 500) }
			]
		};
		const prices = await publicPricePort(core(files)).initial('AAPL', 2026);
		expect(prices?.candles.map((k) => [k.t, k.c])).toEqual([
			['20251126', 270],
			['20251128', 272],
			['20261230', 339.98]
		]);
		expect(priceSourceText(prices!.segments, 'en')).toBe('Yahoo Finance · Naver Finance, Polygon from 2025-11-28');
	});

	it('미국: 전 종목 이력이 아직 발행되지 않았으면 회사별 이력만 보인다', async () => {
		const files = { 'edgar/prices/company/KO.parquet': [bar('20260626', 70)] };
		const prices = await publicPricePort(core(files)).initial('KO', 2026);
		expect(prices?.segments).toEqual([{ source: 'usHistory', from: '20260626' }]);
		expect(await publicPricePort(core({})).initial('ZZZZ', 2026)).toBeNull();
	});
});
