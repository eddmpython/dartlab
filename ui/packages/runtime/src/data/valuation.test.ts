// 정부 시세와 네이버 시세 가운데 더 최신인 가격을 고르는 규칙. 값은 2026-12 발행본에서 가져왔다.
import { describe, expect, it, vi } from 'vitest';
import { loadKrPrices, multiplesFrom, valueBase, withLatestQuote, type PriceFields, type ValuationRuntimeMetrics } from './valuation';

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
		const naver = { current: 1129000n, marketCap: 797976200000000, per: 4.32, pbr: 2.6, dividendYield: 1.96, snapshotAt };
		parquet.rows = [{ stockCode: '000660', ...naver }, { stockCode: '0001A0', ...naver }, { stockCode: '999990', ...naver, current: 0 }];
		const fetchFn = async () => Response.json({ count: 2, data: { '000660': hynix, '005930': { ...hynix, currentPrice: 188800 } } });
		const file = await loadKrPrices<{ count: number; data: Record<string, PriceFields> }>(fetchFn as typeof fetch);
		expect(file?.data['000660']).toMatchObject({ currentPrice: 1129000, priceQuotedAt: '2026-12-31 16:31', dividendYield: 1.96 });
		expect(file?.data['005930']).toMatchObject({ currentPrice: 188800, priceUpdated: '20261204', dividendYield: null });
		expect(file?.data['0001A0']).toMatchObject({ currentPrice: 1129000 }); // 요약에 없고 네이버에만 있는 종목
		expect(file?.data['999990']).toBeUndefined(); // 가격이 없는 종목
	});
});

describe('multiplesFrom', () => {
	// 삼성전자 2026년 3분기 기준 공시 금액(최근 12개월 손익, 분기말 잔액).
	const samsung = {
		currency: 'KRW', revenue: 594_463_494_000_000, netIncome: 213_627_616_000_000, ownersNetIncome: 212_870_846_000_000,
		equity: 614_111_577_000_000, ownersEquity: 605_443_984_000_000
	};
	const multiplesOf = multiplesFrom({ '005930': { marketCap: 1_100e12 }, '005935': { marketCap: 120e12 }, '005940': { marketCap: 9e12 } });

	it('우선주를 포함한 시가총액을 지배주주 몫으로 나눈다', () => {
		const { per, pbr, psr } = multiplesOf('005930', valueBase(samsung));
		expect(per).toBeCloseTo(1_220 / 212.870846, 6);
		expect(pbr).toBeCloseTo(1_220 / 605.443984, 6);
		expect(psr).toBeCloseTo(1_220 / 594.463494, 6);
	});

	it('적자와 자본잠식, 외화 공시, 시세 없음은 계산하지 않는다', () => {
		const none = { per: null, pbr: null, psr: null };
		expect(multiplesOf('005930', valueBase({ ...samsung, ownersNetIncome: -1, ownersEquity: -1 }))).toMatchObject({ per: null, pbr: null });
		expect(multiplesOf('005930', valueBase({ ...samsung, currency: 'USD' }))).toEqual(none);
		expect(multiplesOf('000660', valueBase(samsung))).toEqual(none);
		expect(multiplesOf('005930', valueBase(undefined))).toEqual(none);
	});

	it('지배주주를 구분하지 않는 회사는 전체 금액을 사용한다', () => {
		expect(valueBase({ currency: 'KRW', netIncome: 5, equity: 50 })).toEqual({ revenue: null, income: 5, equity: 50 });
	});
});
