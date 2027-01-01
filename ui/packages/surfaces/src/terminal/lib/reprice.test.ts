// 같은 화면에 현재가가 1,129,000원(차트)과 1,253,000원(평가 칸)으로 갈리던 SK하이닉스의 값이다.
import { describe, expect, it } from 'vitest';
import { repriceValuation } from './reprice';
import type { Valuation } from './types';

const shown: Valuation = {
	per: 10, pbr: 2, perMed: 9.5, pbrMed: 1.5, fairLow: 1000000, fairHigh: 1400000, fairMid: 1200000,
	upside: ((1200000 - 1253000) / 1253000) * 100, last: 1253000, perPos: 'rich'
};

describe('repriceValuation', () => {
	it('가격에 따라 움직이는 값만 머리 현재가로 옮긴다', () => {
		const v = repriceValuation(shown, 1129000);
		expect(v.last).toBe(1129000);
		expect(v.per).toBeCloseTo((10 * 1129) / 1253, 6);
		expect(v.pbr).toBeCloseTo((2 * 1129) / 1253, 6);
		expect(v.upside).toBeCloseTo(6.29, 2); // 적정가보다 비싸던 종목이 싼 쪽으로 바뀐다
		expect(v.perPos).toBe('cheap');
		expect([v.fairLow, v.fairMid, v.fairHigh, v.perMed, v.pbrMed]).toEqual([1000000, 1200000, 1400000, 9.5, 1.5]);
	});

	it('같은 가격이면 엔진 값과 같고 없는 값은 만들지 않는다', () => {
		const same = repriceValuation(shown, shown.last);
		expect(same.upside).toBeCloseTo(shown.upside!, 9);
		expect(same.perPos).toBe('rich');
		const empty = repriceValuation({ ...shown, per: null, pbr: null, fairMid: null, upside: null, perPos: null }, 1129000);
		expect([empty.per, empty.pbr, empty.upside, empty.perPos]).toEqual([null, null, null, null]);
	});
});
