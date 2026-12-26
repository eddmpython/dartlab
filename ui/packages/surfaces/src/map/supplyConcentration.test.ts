// 공급 집중도 표시 판정 시험. 입력값은 calcSupplyInsights(concentration.py)가 내는 값 그대로다
// (같은 두 사례의 계산 시험은 tests/industry/test_l2_pure_functions.py).
import { describe, expect, it } from 'vitest';
import { supplyConcentration, supplyIndustryCounts } from './supplyConcentration';

describe('supplyConcentration', () => {
	it('양수 거래금액이 없는 HHI 0 은 분산이 아니라 자료 부족이다', () => {
		const data = { supplierCount: 1, preciseEdgeCount: 0, hhi: 0, hhiRisk: '데이터 부족', top1Ratio: 0, top3Ratio: 0 };
		expect(supplyConcentration(data)).toBeNull();
		expect(supplyConcentration({ hhi: 100, preciseEdgeCount: 0 })).toBeNull();
		expect(supplyConcentration({ hhi: 100, hhiRisk: '데이터 부족' })).toBeNull();
	});

	it('HHI 가 없거나 숫자가 아니면 자료 부족이다', () => {
		expect(supplyConcentration(null)).toBeNull();
		expect(supplyConcentration(undefined)).toBeNull();
		for (const hhi of [NaN, Infinity, -1, 0, 10001]) expect(supplyConcentration({ hhi })).toBeNull();
	});

	it('금액 60/30/10 의 HHI 4600 은 집중으로 표시한다', () => {
		const data = { supplierCount: 4, preciseEdgeCount: 3, hhi: 4600, hhiRisk: '집중', top1Ratio: 60, top3Ratio: 100 };
		expect(supplyConcentration(data)).toMatchObject({ label: '집중', hhi: 4600, top1Ratio: 60, top3Ratio: 100 });
	});

	it('위험 등급은 발행 자료에서 읽고 표시할 때만 중간을 주의로 바꾼다', () => {
		expect(supplyConcentration({ hhi: 1499, hhiRisk: '분산' })?.label).toBe('분산');
		expect(supplyConcentration({ hhi: 1500, hhiRisk: '중간' })?.label).toBe('주의');
		expect(supplyConcentration({ hhi: 2499, hhiRisk: '중간' })?.label).toBe('주의');
		expect(supplyConcentration({ hhi: 2500, hhiRisk: '집중' })?.label).toBe('집중');
		expect(supplyConcentration({ hhi: 10000 })?.label).toBe('');
	});

	it('산업 코드는 산업명과 공급 관계 건수로 표시한다', () => {
		const industries = [{ id: 'chemical', name: '화학' }];
		expect(supplyIndustryCounts([['chemical', 4], ['new', 1]], industries)).toEqual([
			{ name: '화학', count: 4 }, { name: 'new', count: 1 }
		]);
		expect(supplyIndustryCounts([null, { name: '화학', amount: 12 }, ['chemical', -1]])).toEqual([]);
	});
});
