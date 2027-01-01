// 분기별 분석 화면의 자료 형식입니다. values와 cells의 순서는 quarters와 같고 최신 분기가 첫 번째입니다.
// links는 보고서 목차의 항목 이름별 원문 주소입니다.
export interface Quarter { period: string; label: string; span: string; receipt: string; links: Record<string, string> }
export interface QuarterRow {
	id: string;
	area: string;
	title: string;
	figure: 'stack' | 'units' | 'dots' | 'pair' | 'year' | 'flow' | 'due' | 'promise' | 'hold';
	note: string;
	names?: string[];
	values: unknown[];
	cells: [text: string, sources: string[]][];
	// 최신 보고서에서 달라진 원문입니다. ⟨ ⟩는 직전 보고서의 표기, ⟦ ⟧는 새 표기입니다.
	origin?: string;
}
export interface QuarterStudyData {
	quarters: Quarter[];
	lead: string;
	rows: QuarterRow[];
	next: { id: string; title: string; items: [name: string, detail: string][] };
}
