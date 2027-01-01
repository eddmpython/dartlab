// 정부 시세와 네이버 시세 가운데 더 최신인 가격을 고르는 규칙. 값은 2026-12 발행본에서 가져왔다.
import { describe, expect, it, vi } from 'vitest';
import { loadKrPrices, withLatestQuote, type PriceFields, type ValuationRuntimeMetrics } from './valuation';

const parquet = vi.hoisted(() => ({ rows: [] as Record<string, unknown>[] }));
vi.mock('./parquet/hfRange', async (original) => ({
	...(await original<typeof import('./parquet/hfRange')>()),
	readParquetRows: async () => ({ rows: parquet.rows, requests: [] })
}));

// SK하이닉스. 정부 시세는 12월 4일 종가에서 멈췄다.
const hynix = {
	currentPrice: 1253000, marketCap: 885619263529000, return1m: -0.87, return3m: -22.32, return1y: 140.96,
	week52High: 2987000, week52Low: 501000, volumeAvg30d: 3989172, priceUpdated: '20261204'
};
const quote = (currentPrice: number, marketCap: number, quotedAt = '2026-12-31 16:31'): ValuationRuntimeMetrics => ({
	currentPrice, marketCap, per: 4.32, pbr: 2.6, dividendYield: 1.96, quotedAt
});

describe('withLatestQuote', () => {
	it('네이버가 더 최신이면 가격, 시총, 수익률, 기준일을 함께 옮긴다', () => {
		const row = withLatestQuote(hynix, quote(1129000, 797976200000000));
		expect(row).toMatchObject({
			currentPrice: 1129000, marketCap: 797976200000000, priceUpdated: '20261231', priceQuotedAt: '2026-12-31 16:31',
			return1m: -10.68, return1y: 117.11, week52High: 2987000, week52Low: 501000, volumeAvg30d: 3989172
		});
	});

	it('정부 시세가 같은 날이거나 더 최신이면 그대로 둔다', () => {
		const official = { ...hynix, priceUpdated: '20261231' };
		expect(withLatestQuote(official, quote(1129000, 797976200000000))).toBe(official);
		expect(withLatestQuote(hynix, undefined)).toBe(hynix);
	});

	it('52주 범위는 새 가격을 포함한다', () => {
		expect(withLatestQuote(hynix, quote(3100000, (885619263529000 / 1253000) * 3100000)).week52High).toBe(3100000);
	});

	it('5대 1 병합 뒤에는 이전 가격에서 이어지는 수익률과 범위를 비운다', () => {
		const before = { ...hynix, currentPrice: 334, marketCap: 33400000000, return1y: -40, week52High: 900, week52Low: 300 };
		const row = withLatestQuote(before, quote(1680, 33600000000));
		expect(row).toMatchObject({ currentPrice: 1680, return1m: null, return1y: null, week52High: null, week52Low: null });
	});

	it('요약에 없던 종목은 네이버 가격을 쓴다', () => {
		const row: PriceFields = withLatestQuote({}, quote(5000, 1e11));
		expect(row).toMatchObject({ currentPrice: 5000, marketCap: 1e11, return1m: null, week52High: null });
	});
});

describe('loadKrPrices', () => {
	it('발행된 요약과 네이버 파일을 읽어 회사마다 최신 가격 하나만 남긴다', async () => {
		// 파일의 조회 시각은 시간대 표시가 없는 UTC 다. 07:31 은 한국 시각 16:31이다.
		const snapshotAt = new Date('2026-12-31T07:31:25.147Z');
		parquet.rows = [{ stockCode: '000660', current: 1129000n, marketCap: 797976200000000, per: 4.32, pbr: 2.6, dividendYield: 1.96, snapshotAt }];
		const fetchFn = async () => Response.json({ count: 2, data: { '000660': hynix, '005930': { ...hynix, currentPrice: 188800 } } });
		const file = await loadKrPrices<{ count: number; data: Record<string, PriceFields> }>(fetchFn as typeof fetch);
		expect(file?.data['000660']).toMatchObject({ currentPrice: 1129000, priceQuotedAt: '2026-12-31 16:31' });
		expect(file?.data['005930']).toMatchObject({ currentPrice: 188800, priceUpdated: '20261204' });
	});
});
