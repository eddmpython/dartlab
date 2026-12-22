// 공급 집중도 표시 판정 시험. 입력값은 calcSupplyInsights(concentration.py)가 내는 값 그대로다
// (같은 두 사례의 계산 시험은 tests/industry/test_l2_pure_functions.py).
import { describe, expect, it } from 'vitest';
import { supplyConcentration } from './supplyConcentration';

describe('supplyConcentration', () => {
	it('양수 거래금액이 없는 HHI 0 은 분산이 아니라 자료 부족이다', () => {
		expect(supplyConcentration(0)).toBeNull();
	});

	it('HHI 가 없거나 숫자가 아니면 자료 부족이다', () => {
		expect(supplyConcentration(null)).toBeNull();
		expect(supplyConcentration(undefined)).toBeNull();
		expect(supplyConcentration(NaN)).toBeNull();
	});

	it('금액 60/30/10 의 HHI 4600 은 집중으로 표시한다', () => {
		expect(supplyConcentration(4600)).toMatchObject({ label: '집중', hhi: 4600 });
	});

	it('금액이 확인된 낮은 집중도는 분산을 유지하고 기준값 1500, 2500 에서 등급이 바뀐다', () => {
		expect(supplyConcentration(1000)?.label).toBe('분산');
		expect(supplyConcentration(1499)?.label).toBe('분산');
		expect(supplyConcentration(1500)?.label).toBe('주의');
		expect(supplyConcentration(2499)?.label).toBe('주의');
		expect(supplyConcentration(2500)?.label).toBe('집중');
		expect(supplyConcentration(10000)?.label).toBe('집중');
	});
});
