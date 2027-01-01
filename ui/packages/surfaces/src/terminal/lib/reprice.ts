import type { Valuation } from './types';

/**
 * 평가 칸을 화면 머리의 현재가로 다시 계산한다.
 *
 * 머리는 차트 마지막 봉을, 평가 칸은 시세 요약의 가격을 써서 같은 화면에 현재가가 둘이었다. 적정가와 업종 중앙값은
 * 그 회사의 가격과 무관하므로 그대로 둔다.
 */
export function repriceValuation(v: Valuation, price: number): Valuation {
	if (!(v.last > 0) || !(price > 0)) return v;
	const k = price / v.last;
	const per = v.per == null ? null : v.per * k;
	return {
		...v,
		last: price,
		per,
		pbr: v.pbr == null ? null : v.pbr * k,
		upside: v.fairMid == null ? null : (v.fairMid / price - 1) * 100,
		perPos: per == null || !v.perMed ? null : per <= v.perMed ? 'cheap' : 'rich'
	};
}
