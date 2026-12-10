// 기간 키(2026Q3)를 화면 글자(2026 3분기)로 변환한다. 2분기는 반기보고서라 "2026 반기",
// 사업보고서 기간(periodKind annual)은 "2025 사업"으로 쓴다.
// 연·분기 꼴이 아니면(EDGAR 등) 키를 그대로 돌려준다. 원래 키는 title 로 남겨 둔다.
const QUARTER_RE = /^(\d{4})Q([1-4])$/;

export function periodLabel(period: string, kind?: 'annual' | 'quarter'): string {
	const m = QUARTER_RE.exec(period);
	if (!m) return period;
	if (kind === 'annual') return `${m[1]} 사업`;
	return m[2] === '2' ? `${m[1]} 반기` : `${m[1]} ${m[2]}분기`;
}
