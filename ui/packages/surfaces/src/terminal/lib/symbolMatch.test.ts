import { describe, expect, it } from 'vitest';
import { createEngine } from './engine';
import { symbolNotice } from './symbolNotice';
import type { RawData } from './types';

const price = { currentPrice: 1000, marketCap: 1_000_000_000_000, priceUpdated: '20261230' };
const eng = createEngine({
	finance: { years: ['2024', '2025'], companies: {} },
	macro: null,
	meta: null,
	prices: { data: { '005930': price, '005935': price, '330590': price, FDXF: price, SPY: price } },
	index: [
		{ stockCode: 'FDXF', corpName: 'FedEx Freight', industry: 'manufacturing', market: 'US', revenue: 0.0088 },
		{ stockCode: 'BRK-B', corpName: 'Berkshire Hathaway', industry: 'insurance', market: 'US', revenue: 0.37 }
	],
	eco: {
		nodes: [
			{ id: '000660', label: 'SK하이닉스', industry: 'semiconductor', market: '유가증권' },
			{ id: '005930', label: '삼성전자', industry: 'semiconductor', market: '유가증권' },
			{ id: '034730', label: 'SK', industry: 'misc', market: '유가증권' },
			{ id: '0155E0', label: '해치텍', industry: 'semiconductor', market: '코스닥' }
		]
	},
	quarters: null,
	industryStats: null
} as unknown as RawData);

describe('요청한 종목과 표시하는 회사', () => {
	it('회사 목록에 있는 종목은 안내 없이 표시한다', () => {
		expect(eng.matchSymbol('005930')).toEqual({ requested: '005930', shown: '005930', gap: null });
		expect(eng.matchSymbol(' 0155e0 ').shown).toBe('0155E0');
		expect(eng.matchSymbol('fdxf').shown).toBe('FDXF');
		expect(eng.matchSymbol('BRK.B').shown).toBe('BRK-B');
	});

	it('우선주는 보통주를 표시하고, 그 밖의 종목은 다른 회사로 대체하지 않는다', () => {
		expect(eng.matchSymbol('005935')).toEqual({ requested: '005935', shown: '005930', gap: 'preferred' });
		expect(eng.matchSymbol('03473K').shown).toBe('034730');
		expect(eng.matchSymbol('330590')).toEqual({ requested: '330590', shown: null, gap: 'noFinance' });
		expect(eng.matchSymbol('SPY')).toEqual({ requested: 'SPY', shown: null, gap: 'noFinance' });
		expect(eng.matchSymbol('999999')).toEqual({ requested: '999999', shown: null, gap: 'unknown' });
		expect(eng.matchSymbol('005931').shown).toBeNull();
	});

	it('안내는 요청한 종목과 표시하는 회사를 모두 적는다', () => {
		const samsung = { code: '005930', name: '삼성전자' };
		expect(symbolNotice(eng.matchSymbol('005930'), samsung, 'kr')).toBe('');
		for (const requested of ['005935', '330590', '999999']) {
			const notice = symbolNotice(eng.matchSymbol(requested), samsung, 'kr');
			expect(notice).toContain(requested);
			expect(notice).toContain('삼성전자(005930)');
		}
		expect(symbolNotice(eng.matchSymbol('330590'), null, 'kr')).toContain('다른 회사를 선택');
	});

	it('검색은 이름이 완전히 일치하는 회사를 먼저 선택하고, 없는 종목코드는 안내할 수 있게 그대로 반환한다', () => {
		expect(eng.search('SK')).toBe('034730');
		expect(eng.search('fdxf')).toBe('FDXF');
		expect(eng.search('005935')).toBe('005935');
		expect(eng.search('330590')).toBe('330590');
		expect(eng.search('없는회사')).toBeNull();
	});
});

it('재무 자료가 없는 미국 회사도 시장은 US, 금액은 달러로 표시한다', () => {
	expect(eng.buildCompany('FDXF')).toMatchObject({ marketLabel: 'US', currency: 'USD', price: { mktcap: '$1T' } });
	expect(eng.buildCompany('005930')).toMatchObject({ marketLabel: 'KOSPI', currency: 'KRW', price: { mktcap: '1조' } });
});

it('업종 미분류 회사는 업종을 기준으로 한 값을 표시하지 않고 업종 통계에도 포함하지 않는다', () => {
	const grades = { opMargin: 5, profGrade: '양호', revCagr: 3 };
	const latest = { currency: 'KRW', asOf: '2026Q3', revenue: 1e11, netIncome: 1e10, equity: 1e11, assets: 2e11 };
	const nodes = [
		{ id: '000001', label: '가', industry: 'misc', industryName: '기타', latest, ...grades },
		{ id: '000002', label: '나', industry: 'misc', industryName: '기타', latest, ...grades },
		{ id: '0155E0', label: '다', industry: '', industryName: '업종 미분류', source: 'listing', latest, ...grades },
		{ id: '0156T0', label: '라', industry: '', industryName: '업종 미분류', source: 'listing', latest, ...grades }
	];
	const unclassified = createEngine({
		finance: { years: ['2025'], companies: {} }, macro: null, meta: null, index: [], quarters: null, industryStats: null,
		prices: { data: Object.fromEntries(nodes.map((node) => [node.id, { ...price, return1m: 1 }])) }, eco: { nodes }
	} as unknown as RawData);
	const company = unclassified.buildCompany('0155E0')!;

	expect(company).toMatchObject({ industry: '', sector: { kr: '업종 미분류' }, percentile: null, peers: [], price: { last: 1000 } });
	expect(company.valuation).toMatchObject({ per: 100, perMed: null, pbrMed: null, fairMid: null });
	expect(company.grades.every((grade) => grade.topPct === null && grade.peerN === 0)).toBe(true);
	expect(unclassified.buildCompany('000001')!.peers.map((peer) => peer.code).sort()).toEqual(['000001', '000002']);
	expect(unclassified.industryMacro('misc')!.count).toBe(2);
	expect(unclassified.industryMacro('')).toBeNull();
	expect(unclassified.suggest('다', 1)[0].industry).toBe('업종 미분류');
});
