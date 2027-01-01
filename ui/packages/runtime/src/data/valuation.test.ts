// 배수의 계산 기준. 금액은 2026년 3분기 공시에서 가져왔다.
import { describe, expect, it } from 'vitest';
import { multiplesFrom, valueBase } from './valuation';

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
