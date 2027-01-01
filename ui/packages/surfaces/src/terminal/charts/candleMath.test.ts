// 수익률과 52주 범위의 기간. 시세 요약(dartlab.pipeline.priceSnapshot)과 같은 값이 나와야 한다.
import { describe, expect, it } from 'vitest';
import type { Candle } from '@dartlab/ui-contracts';
import { lastYear, monthReturn } from './candleMath';

const bar = (t: string, c: number): Candle => ({ t, o: c, h: c, l: c, c, v: 1 });

describe('기간은 거래일 수가 아니라 달력으로 정한다', () => {
	// SK하이닉스 종가(천 원). 252거래일 전(2025-12-16)과 비교하면 1년 수익률이 113%가 된다.
	const hynix = [
		['20251216', 530], ['20251230', 651], ['20260102', 677], ['20260930', 1768], ['20261130', 1237], ['20261230', 1129]
	].map(([t, c]) => bar(t as string, c as number));

	it('1개월·3개월·1년 전 같은 날의 종가와 비교한다', () => {
		expect(monthReturn(hynix, 12)).toBeCloseTo(73.43, 2);
		expect(monthReturn(hynix, 3)).toBeCloseTo((1129 / 1768 - 1) * 100, 6);
		expect(monthReturn(hynix, 1)).toBeCloseTo((1129 / 1237 - 1) * 100, 6);
	});

	it('52주 범위는 1년 전 같은 날의 다음 거래일부터다', () => {
		expect(lastYear(hynix).map((k) => k.t)).toEqual(['20260102', '20260930', '20261130', '20261230']);
	});

	it('그 달에 없는 날은 말일로, 휴장일은 직전 거래일로 비교한다', () => {
		expect(monthReturn([bar('20270226', 100), bar('20270301', 200), bar('20270331', 300)], 1)).toBe(200);
		expect(monthReturn([bar('20240228', 100), bar('20250228', 110)], 12)).toBeCloseTo(10, 6);
	});

	it('비교할 종가가 없으면 계산하지 않는다', () => {
		expect(monthReturn(hynix.slice(1), 24)).toBeNull();
		expect([monthReturn([], 1), lastYear([])]).toEqual([null, []]);
		expect(lastYear(hynix.slice(-2))).toHaveLength(2);
	});
});
