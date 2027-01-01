// 분기별 분석 화면의 자료 형식입니다. quarters와 cells의 순서는 같고 최신 분기가 첫 번째입니다. 그래프의 시간축(axis)은 과거부터 최신 순서입니다.
// 그래프는 회사 자료가 아니라 질문이 결정합니다(questions.json의 figure). 질문이 묻는 값을 표시하는 그래프만 사용합니다.
/** area: 구성 비중의 이동, pair: 규모와 이익, gap: 두 값의 차이와 원인, climb: 기간마다 늘어난 양과 원인, fill: 필요한 금액 대비 확보한 금액,
 *  inout: 늘린 양과 줄인 양, grid: 대상별 손익, lane: 발표와 이행, waterfall: 합계를 구성하는 항목 */
export const figures = ['area', 'pair', 'gap', 'climb', 'fill', 'inout', 'grid', 'lane', 'waterfall'] as const;
export type Figure = (typeof figures)[number];

/** axis와 같은 순서의 값입니다. more는 최신 분기의 값과 함께 표시하는 참고 값입니다. */
export interface Series { name: string; values: number[]; more?: string }
/** 약속 하나의 발표(said), 이행(kept), 예정(plan)입니다. at은 axis의 첫 분기부터 센 분기 수입니다. */
export interface Lane { name: string; done: string; events: [at: number, kind: 'said' | 'kept' | 'plan', text: string][] }
/** 선택한 분기만 표시하는 그래프의 항목: 이름, 값, 화면에 표시하는 값 */
export type Item = [name: string, amount: number, text: string];

export interface Cell {
	items?: Item[];
	// 분기마다 다른 그래프의 흐름입니다. 시간축 그래프의 흐름은 질문(row)의 see입니다.
	see?: string;
	answer: string;
	// 그래프 아래에 모든 분기를 표시하는 한 줄입니다.
	brief: string;
	text: string;
	// 공시 원문입니다. 줄마다 항목 하나이며 ⟨ ⟩는 이전 표기, ⟦ ⟧는 이 보고서의 표기입니다.
	origin: string;
	sources: string[];
}
export interface Row {
	id: string;
	see?: string;
	note: string;
	unit?: string;
	digits?: number;
	// 첫 분기 직전의 수량이나 비율과 그 이름입니다. 두 값을 비교하는 그래프에서는 기준값입니다.
	start?: number;
	level?: string;
	// 보고서 제출 후 예정된 변동입니다.
	plan?: number;
	// 규모를 구성하는 series의 수입니다(기본값 1). 나머지는 이익입니다.
	stack?: number;
	series?: Series[];
	lanes?: Lane[];
	cells: Cell[];
}
// links는 보고서 목차의 항목 이름별 원문 주소입니다.
export interface Quarter { period: string; label: string; lead: string; receipt: string; links: Record<string, string> }
export interface QuarterFile {
	axis: string[];
	quarters: Quarter[];
	rows: Row[];
	// 보고서에 답이 되는 값이 없어 그래프를 그리지 않는 질문입니다.
	open: { id: string; reason: string }[];
}

type Asked = { area: string; title: string; figure: Figure };
export type QuarterRow = Row & Asked;
export interface QuarterStudyData { axis: string[]; quarters: Quarter[]; rows: QuarterRow[]; open: (QuarterFile['open'][number] & Asked)[] }

/** 금액은 1조 이상이면 조와 억으로 표시합니다. */
export function show(value: number, unit = '', digits = 0) {
	const size = Math.abs(value);
	const text = unit === '억' && size >= 10000
		? [`${Math.floor(size / 10000)}조`, size % 10000 ? `${(size % 10000).toLocaleString('ko-KR')}억` : ''].join(' ').trim()
		: size.toLocaleString('ko-KR', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + unit;
	return (value < 0 ? '−' : '') + text;
}
