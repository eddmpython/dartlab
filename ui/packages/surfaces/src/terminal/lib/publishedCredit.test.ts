import { describe, expect, it } from 'vitest';
import type { LensProduct, LensProductBundle } from '@dartlab/ui-contracts';
import { creditScores, creditUnavailable, publishedCredit } from './publishedCredit';

const bundle = (credit: Partial<LensProduct>): LensProductBundle =>
	({ products: { credit: { status: 'usable', gaps: [], payload: {}, time: { asOf: '2027-01-03', period: '2026Q3' }, ...credit } } }) as unknown as LensProductBundle;

describe('발행된 신용등급', () => {
	it('엔진이 발행한 등급, 건전도, 부도확률, 축별 점수와 기준 기간을 표시한다', () => {
		const credit = publishedCredit(
			bundle({
				conclusion: { label: 'dCR-AA', summary: '' },
				payload: { healthScore: 92.19, pdEstimate: 0.02, axes: [{ name: '채무상환능력', score: 3.59, weight: 30 }, { name: '유동성', score: 33.67, weight: 15 }] }
			})
		)!;
		expect(credit).toMatchObject({ grade: 'dCR-AA', healthScore: 92.19, pd: 0.02, basis: { kr: '2026Q3 · 12개월 기준, 2027-01-03 산출' } });
		expect(credit.tracks.map((t) => [t.kr, t.en, t.score])).toEqual([['채무상환능력', 'Debt service', 96], ['유동성', 'Liquidity', 66]]);
		expect(creditScores(credit).kr).toBe('건전도 92/100 · 부도확률 0.02%');
	});

	it('발행되지 않은 점수는 표시하지 않는다', () => {
		const credit = publishedCredit(bundle({ conclusion: { label: 'dCR-AA', summary: '' }, payload: { pdEstimate: 0 }, time: { asOf: '2026-12-27', period: '2025' } as LensProduct['time'] }))!;
		expect(credit).toMatchObject({ healthScore: null, tracks: [], basis: { kr: 'FY2025 기준, 2026-12-27 산출' } });
		expect(creditScores(credit).kr).toBe('부도확률 0.00%');
	});

	it('엔진이 등급 발행을 보류한 회사는 등급 대신 이유를 표시한다', () => {
		const reason = '금융업은 dCR 등급과 PD를 발행하지 않습니다.';
		const withheld = bundle({ status: 'blocked', conclusion: { label: '등급 산출 불가', summary: '' }, gaps: [{ id: 'credit.calibration', status: 'blocked', reason }] });
		expect(publishedCredit(withheld)).toBeNull();
		expect(creditUnavailable(withheld).kr).toBe(reason);
	});

	it('lens 가 없거나 신용 결과가 없는 회사는 서로 다른 이유를 표시한다', () => {
		const missing = { products: {}, gaps: [{ engine: 'credit', status: 'blocked', reason: "ValueError: 'IS' topic" }] } as unknown as LensProductBundle;
		expect([publishedCredit(null), publishedCredit(missing)]).toEqual([null, null]);
		expect(creditUnavailable(null).kr).toContain('발행된 신용등급이 없습니다');
		expect(creditUnavailable(missing).kr).toBe('등급에 필요한 재무제표가 부족하여 신용등급을 산출하지 못했습니다.');
	});
});
