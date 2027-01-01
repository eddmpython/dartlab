// 분기별 분석 화면의 자료 형식입니다. 분기 배열과 cells의 순서는 같고 최신 분기가 첫 번째입니다.
// 그래프는 회사 자료가 아니라 질문이 결정합니다(questions.json의 figure). 질문이 묻는 값을 표시하는 그래프만 사용합니다.
export const figures = ['change', 'share', 'flow', 'cover', 'promise', 'count'] as const;
export type Figure = (typeof figures)[number];
/** 그래프 항목: 이름, 그래프의 길이나 개수가 되는 값, 화면에 표시하는 값 */
export type Item = [name: string, amount: number, text: string];

export interface Cell {
	items: Item[];
	label?: string;
	answer: string;
	text: string;
	// 공시 원문입니다. ⟨ ⟩는 직전 보고서의 표기, ⟦ ⟧는 이 보고서의 새 표기입니다.
	origin: string;
	sources: string[];
}
// links는 보고서 목차의 항목 이름별 원문 주소입니다.
export interface Quarter { period: string; label: string; span: string; lead: string; receipt: string; links: Record<string, string> }
export interface QuarterFile {
	quarters: Quarter[];
	rows: { id: string; note: string; cells: Cell[] }[];
	// 보고서에 답이 되는 값이 없어 그래프를 그리지 않는 질문입니다.
	open: { id: string; reason: string }[];
}

type Asked = { area: string; title: string; figure: Figure };
export type QuarterRow = QuarterFile['rows'][number] & Asked;
export interface QuarterStudyData { quarters: Quarter[]; rows: QuarterRow[]; open: (QuarterFile['open'][number] & Asked)[] }
