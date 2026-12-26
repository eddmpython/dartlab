// 회사 카드와 비교표가 공유하는 발행 JSON 해석. 등급은 industry/calcs/concentration.py가 판정한다.
interface SupplyInsights {
	hhi?: number | null;
	hhiRisk?: string;
	preciseEdgeCount?: number;
	top1Ratio?: number | null;
	top3Ratio?: number | null;
}

export interface SupplyConcentration {
	label: string;
	color: string;
	hhi: number;
	top1Ratio: number | null;
	top3Ratio: number | null;
}

function ratio(value: number | null | undefined): number | null {
	return typeof value === 'number' && value >= 0 && value <= 100 ? value : null;
}

/** 금액 미확인은 HHI, 비율, 순위에서 모두 제외한다. */
export function supplyConcentration(source?: SupplyInsights | null): SupplyConcentration | null {
	const hhi = source?.hhi;
	if (!source || typeof hhi !== 'number' || !(hhi > 0 && hhi <= 10000)) return null;
	if (source.preciseEdgeCount === 0 || source.hhiRisk === '데이터 부족') return null;
	const risk = source.hhiRisk;
	const label = risk === '중간' ? '주의' : risk === '분산' || risk === '집중' ? risk : '';
	const color = risk === '집중' ? 'var(--cc-bad)' : risk === '중간' ? 'var(--cc-warn)'
		: risk === '분산' ? 'var(--cc-good)' : 'var(--cc-info)';
	return { hhi, label, color, top1Ratio: ratio(source.top1Ratio), top3Ratio: ratio(source.top3Ratio) };
}

/** 산업별 공급 관계는 거래금액과 무관한 [산업 코드, 건수]다. */
export function supplyIndustryCounts(rows: unknown, industries: { id: string; name: string }[] = []) {
	if (!Array.isArray(rows)) return [];
	return rows.flatMap((row) => {
		if (!Array.isArray(row)) return [];
		const [id, count] = row;
		if (typeof id !== 'string' || !id || !Number.isInteger(count) || count <= 0) return [];
		return [{ name: industries.find((industry) => industry.id === id)?.name || id, count }];
	}).slice(0, 5);
}
