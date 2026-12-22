// 공급 집중도 표시 판정. 회사 카드가 쓰는 순수 함수(Svelte 비의존).
// 계산 정본은 src/dartlab/industry/calcs/concentration.py 다. 양수 거래금액이 하나도 없으면
// calcHHI·calcTopNRatio 가 0 을 반환하고 riskLabel 은 "데이터 부족" 으로 분류한다. 양수 금액이 하나라도
// 있으면 HHI 는 항상 0 보다 크므로, 0 은 낮은 집중도가 아니라 거래금액 미확인이다.

export interface SupplyConcentration {
	label: '집중' | '주의' | '분산';
	color: string;
	hhi: number;
}

/** 거래금액이 확인된 공급 집중도. 양수 금액이 없으면 null (화면은 자료 부족으로 표시한다). */
export function supplyConcentration(hhi: number | null | undefined): SupplyConcentration | null {
	if (typeof hhi !== 'number' || !(hhi > 0)) return null;
	// HHI 0~10000. 1500 미만 분산, 2500 이상 집중
	if (hhi >= 2500) return { label: '집중', color: 'var(--cc-bad)', hhi };
	if (hhi >= 1500) return { label: '주의', color: 'var(--cc-warn)', hhi };
	return { label: '분산', color: 'var(--cc-good)', hhi };
}
