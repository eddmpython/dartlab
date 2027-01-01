// 터미널의 비율, 배수, 적정가, 신용이 산업지도 노드의 최신 기준 하나로 계산되는지 확인한다.
import { describe, expect, it } from 'vitest';
import { createEngine, fmtMoney } from './engine';
import type { EcoNode, RawData } from './types';

/** SK하이닉스 2026년 3분기 기준 공시 금액(최근 12개월 손익, 분기말 잔액). */
const HYNIX: EcoNode = {
	id: '000660', label: 'SK하이닉스', industry: 'semiconductor', industryName: '반도체',
	roe: 61.2, opMargin: 74.5, netMargin: 70.3, debtRatio: 26.8, currentRatio: 311.5,
	roeDelta: 25.5, opMarginDelta: 31.5, debtRatioDelta: -21.6, revenueYoyPct: 327.9,
	latest: {
		currency: 'KRW', asOf: '2026Q3',
		revenue: 269_337_169_000_000, operatingIncome: 200_656_283_000_000,
		netIncome: 189_290_048_000_000, ownersNetIncome: 188_904_587_000_000,
		operatingCashflow: 166_496_050_000_000, investingCashflow: -139_419_572_000_000, financingCashflow: 1_614_305_000_000,
		assets: 391_800_038_000_000, currentAssets: 195_941_926_000_000,
		liabilities: 82_712_457_000_000, currentLiabilities: 62_903_474_000_000,
		equity: 309_087_581_000_000, ownersEquity: 308_494_939_000_000
	}
};
const CAP = 800e12;
const peer = (id: string, per: number, pbr: number): EcoNode => ({
	id, label: id, industry: 'semiconductor', latest: { currency: 'KRW', asOf: '2026Q3', netIncome: 1e12 / per, equity: 1e12 / pbr }
});

function build(node: EcoNode, caps: Record<string, number> = {}) {
	const peers = [peer('000010', 8, 2), peer('000020', 10, 3), peer('000030', 12, 4), peer('000040', 14, 5)];
	const price = (marketCap: number) => ({ currentPrice: 1_000_000, marketCap, priceUpdated: '20261230' });
	const prices = Object.fromEntries([...peers.map((p) => [p.id, price(1e12)]), [node.id, price(CAP)], ...Object.entries(caps).map(([code, cap]) => [code, price(cap)])]);
	const raw = {
		finance: { years: ['2024', '2025'], companies: {} }, macro: null, meta: null, index: [], quarters: null, industryStats: null,
		prices: { data: prices }, eco: { nodes: [...peers, node] }
	} as unknown as RawData;
	return createEngine(raw).buildCompany(node.id)!;
}

describe('최신 기준 지표', () => {
	it('배수, ROE 분해, 적정가가 같은 최근 12개월 금액에서 나온다', () => {
		const co = build(HYNIX);
		expect(co.fundamentals).toMatchObject({ roe: 61.2, opm: 74.5, basis: '2026Q3 · 12개월' });
		expect(co.fundamentals.per).toBeCloseTo(CAP / 188_904_587_000_000, 6);
		expect(co.fundamentals.pbr).toBeCloseTo(CAP / 308_494_939_000_000, 6);
		const { netMargin, assetTurn, equityMult } = co.financials.dupont;
		expect(netMargin! * assetTurn! * equityMult!).toBeCloseTo(61.23, 1);
		// 업종 중앙값 PER 10.0, PBR 3.0 을 이 회사의 이익과 자본에 적용한다.
		expect(co.valuation!.fairMid).toBeCloseTo((1_000_000 * 10 / co.fundamentals.per! + 1_000_000 * 3 / co.fundamentals.pbr!) / 2, 0);
		expect(co.changes.map((c) => c.v)).toEqual([25.5, 31.5, -21.6, 327.9]);
	});

	it('우선주가 있는 회사의 배수는 우선주 시가총액을 포함한다', () => {
		const samsung = { ...HYNIX, id: '005930' };
		expect(build(samsung, { '005935': 100e12 }).fundamentals.per).toBeCloseTo(900e12 / 188_904_587_000_000, 6);
		expect(build(samsung, { '005940': 100e12 }).fundamentals.per).toBeCloseTo(CAP / 188_904_587_000_000, 6);
	});

	it('다섯 항목 중 하나라도 없으면 신용을 산출하지 않는다', () => {
		expect(build(HYNIX).credit).toMatchObject({ basis: { debtRatio: 26.8, opm: 74.5, asOf: '2026Q3 · 12개월' } });
		for (const key of ['roe', 'opMargin', 'debtRatio', 'currentRatio'] as const) expect(build({ ...HYNIX, [key]: null }).credit).toBeNull();
		const { operatingCashflow: _, ...latest } = HYNIX.latest!;
		expect(build({ ...HYNIX, latest }).credit).toBeNull();
	});

	it('적자 회사는 PBR 하나로 적정가를 만들지 않는다', () => {
		const loss = build({ ...HYNIX, latest: { ...HYNIX.latest!, netIncome: -1e12, ownersNetIncome: -1e12 } });
		expect(loss.valuation).toMatchObject({ per: null, fairMid: null, upside: null });
		expect(loss.valuation!.pbr).not.toBeNull();
	});

	it('외화로 공시하는 회사는 비율만 표시하고 금액과 배수는 표시하지 않는다', () => {
		const foreign = build({ ...HYNIX, latest: { ...HYNIX.latest!, currency: 'USD' } });
		expect(foreign.fundamentals).toMatchObject({ roe: 61.2, per: null, pbr: null, psr: null });
		expect(foreign.financials.cf).toEqual({ op: null, inv: null, fin: null });
	});
});

describe('금액 표기', () => {
	it.each([
		[166_496_050_000_000, 'KRW', '166.5조'], [-1_722_360_788_760, 'KRW', '-1.7조'], [-50_000_000_000, 'KRW', '-500억'],
		[4_940_700_000_000, 'USD', '$4.94T'], [-819_000_000, 'USD', '-$819M'], [null, 'KRW', '·']
	])('%s %s → %s', (value, currency, text) => expect(fmtMoney(value, currency)).toBe(text));
});
