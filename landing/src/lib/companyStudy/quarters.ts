// 분기별 분석 화면의 자료 형식입니다. quarters와 cells의 순서는 같고 최신 분기가 첫 번째입니다. 그래프의 시간축(axis)은 과거부터 최신 순서입니다.
// 그래프는 회사 자료가 아니라 질문이 결정합니다(questions.json의 figure). 질문이 묻는 값을 표시하는 그래프만 사용합니다.
import { josa, openingOf, won, type Gauge, type Opening } from './opening';
import { ITEMS, type Item as Account, type Ledger } from './statement';

/** area: 구성 비중의 이동, pair: 규모와 이익, gap: 두 값의 차이와 원인, climb: 기간마다 늘어난 양과 원인, fill: 필요한 금액 대비 확보한 금액,
 *  inout: 늘린 양과 줄인 양, grid: 대상별 손익, lane: 발표와 이행, waterfall: 합계를 구성하는 항목 */
export const figures = ['area', 'pair', 'gap', 'climb', 'fill', 'inout', 'grid', 'lane', 'waterfall'] as const;
/** duel은 질문의 그래프가 아니라 두 회사의 비교 수치를 선 두 개로 표시하는 그래프입니다. */
export type Figure = (typeof figures)[number] | 'duel';

/** axis와 같은 순서의 값입니다. 보고서에 값이 없는 분기는 null이며 회사를 비교하는 수치에만 있습니다. */
export interface Series { name: string; values: number[] }
/** 약속 하나의 발표(said), 이행(kept), 예정(plan)입니다. at은 axis의 첫 분기부터 센 분기 수입니다. */
export interface Lane { name: string; done: string; events: [at: number, kind: 'said' | 'kept' | 'plan', text: string][] }
/** 두 회사를 비교하는 수치입니다. 질문마다 하나이며 수치로 답할 수 없는 질문에는 없습니다. sum은 연초부터 그 분기까지의 금액이나 평균으로 계산한 질문입니다. */
export interface Key { name: string; unit: string; digits?: number; sum?: boolean; values: (number | null)[] }
/** 선택한 분기만 표시하는 그래프의 항목: 이름, 값, 화면에 표시하는 값 */
export type Item = [name: string, amount: number, text: string];
/** 공시한 금액이나 수량 한 줄입니다. 기간마다 공시한 값을 표시하고, 단위가 없으면 백만 원입니다. */
export interface Amounts { name: string; unit?: string; at: [when: string, value: string][] }

export interface Cell {
	items?: Item[];
	answer: string;
	// 직전 분기와 비교한 답입니다. 답이 1년 전과 비교하는 질문에만 있습니다.
	last?: string;
	// 그래프에서 보이는 흐름이 분기마다 다른 질문에만 있습니다. 나머지는 질문(row)의 see입니다.
	see?: string;
	// 답의 이유입니다.
	text?: string;
	// 공시 원문과 함께 작은 글자로 표시하는 그 밖의 사실입니다.
	more?: string;
	// 공시 원문입니다. 문장의 ⟨ ⟩는 이전 표기, ⟦ ⟧는 이 보고서의 표기입니다.
	origin: (string | Amounts)[];
	sources: string[];
}
export interface Row {
	id: string;
	// 그래프에서 보이는 전체 기간의 흐름입니다.
	see?: string;
	// 이유에 사용하는 용어의 뜻입니다. 회사를 비교할 때 한 번만 표시합니다.
	term?: string;
	// 그래프의 표시 방법입니다. 회사를 비교하는 그래프에는 표시하지 않습니다.
	guide?: string;
	// 계산 기준입니다.
	note?: string;
	unit?: string;
	digits?: number;
	// start는 첫 분기 직전의 수량이나 비율, level은 그 이름입니다. 두 값이나 두 회사를 비교하는 그래프에서 start는 기준값, level은 비교하는 수치의 이름입니다.
	start?: number;
	level?: string;
	// 보고서 제출 후 예정된 변동입니다.
	plan?: number;
	// 규모를 구성하는 series의 수입니다(기본값 1). 나머지는 이익입니다.
	stack?: number;
	series?: Series[];
	lanes?: Lane[];
	key?: Key;
	cells: Cell[];
}
// links는 보고서 목차의 항목 이름별 원문 주소입니다.
export interface Quarter {
	period: string;
	label: string;
	receipt: string;
	links: Record<string, string>;
	// 1년 전보다 순이익이 줄어든 가장 큰 원인과 금액입니다. 보고서에서 확인한 분기에만 있습니다.
	cause?: { name: string; amount: string };
	// 영업활동에서 현금이 나간 분기에 가장 크게 차감된 운전자본 항목입니다.
	outflow?: string;
	// 1년 전 금액과 회계 기준이 다른 분기에만 있으며 첫 화면에서 대신 비교하는 분기입니다.
	against?: string;
}
export interface QuarterFile {
	axis: string[];
	// 분기 매출(억 원)입니다. 회사를 비교할 때 금액을 매출 대비 비율로 환산하는 기준입니다.
	sales: number[];
	quarters: Quarter[];
	rows: Row[];
	// 보고서에 답이 되는 값이 없어 그래프를 그리지 않는 질문입니다.
	open: { id: string; reason: string }[];
}

// topic은 목차에 표시하는 짧은 이름입니다.
type Asked = { title: string; topic: string; figure: Figure };
export type QuarterRow = Row & Asked;
export interface QuarterStudyData extends Omit<QuarterFile, 'rows' | 'open'> { rows: QuarterRow[]; open: (QuarterFile['open'][number] & Asked)[] }
/** ledger는 재무제표 전체의 분기별 금액입니다. 없으면 질문의 답에 사용한 금액만 사용합니다. */
export interface StudyCompany { code: string; name: string; study: QuarterStudyData; ledger?: Ledger | null }

/** 금액은 1조 이상이면 조와 억으로 표시합니다. */
export function show(value: number, unit = '', digits = 0) {
	const size = Math.abs(value);
	const text = unit === '억' && size >= 10000
		? [`${Math.floor(size / 10000)}조`, size % 10000 ? `${(size % 10000).toLocaleString('ko-KR')}억` : ''].join(' ').trim()
		: size.toLocaleString('ko-KR', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + unit;
	return (value < 0 ? '−' : '') + text;
}
export const amount = (value: number, { unit, digits }: { unit: string; digits?: number }) => (value || unit === '%' ? show(value, unit, digits) + (unit === '억' ? ' 원' : '') : `0${unit === '억' ? '원' : unit.replace('만 ', '')}`);

/** 분기 이름입니다. 연초부터 누적한 값에는 분기 대신 누적한 기간을 사용합니다. */
export const quarterName = (period: string, sum?: boolean) => (sum ? `1~${Number(period.slice(5)) * 3}월` : `${period.slice(5)}분기`);

const ofRow = ({ rows }: QuarterStudyData, id: string) => rows.find((row) => row.id === id)!;
const ofSeries = (study: QuarterStudyData, id: string, name: string) => ofRow(study, id).series!.find((item) => item.name === name)!.values;
const margins = (study: QuarterStudyData) => ofRow(study, '55').key!.values as number[];
const cover = (study: QuarterStudyData) => ofRow(study, '25').key!.values as number[];
/** 첫 화면에서 회사의 상태를 판단하는 다섯 수치입니다. 회사를 비교하면(relative) 규모가 다르므로 이익과 현금흐름은 금액 대신 비율을 사용합니다. */
export function gauges(study: QuarterStudyData, relative = false): Gauge[] {
	const [sale, profit, net] = ['매출', '영업이익', '순이익'].map((name) => ofSeries(study, '55', name));
	const flow = ofSeries(study, '21', '영업활동 현금흐름');
	const share = (values: number[]) => values.map((value, i) => Math.round((value / study.sales[i]) * 1000) / 10);
	const money = (name: string, values: number[]): Gauge => ({ name, unit: '억', values });
	const ratio = (name: string, values: number[]): Gauge => ({ name, unit: '%', digits: 1, values });
	return [
		money('매출', sale),
		relative ? ratio('영업이익률', margins(study)) : money('영업이익', profit),
		relative ? ratio('순이익률', share(net)) : money('순이익', net),
		{ ...(relative ? ratio('매출 대비 영업활동 현금흐름', share(flow)) : money('영업활동 현금흐름', flow)), state: (value) => (value < 0 ? ['현금 유출', false] : ['현금 유입', true]) },
		{ name: '1년 안에 갚을 차입금 대비 현금', unit: '%', values: cover(study), state: (value) => (value < 100 ? ['현금이 더 적음', false] : ['현금이 더 많음', true]) }
	];
}
/** 비교하는 두 분기의 순서(from, at)와 이전 분기의 이름(when)입니다. */
export interface Span { from: number; at: number; when: string }
const turned = (values: number[], { from, at }: Pick<Span, 'from' | 'at'>) => (values[at] / values[from] - 1) * 100;
const percent = (rate: number) => `${Math.abs(rate).toFixed(1)}%`;

/** 질문의 답에 사용한 금액(억 원)을 모든 회사와 같은 결론 규칙에 전달합니다. */
function ledgerFrom(study: QuarterStudyData): Ledger {
	const filed: Partial<Record<Account, number[]>> = {
		revenue: ofSeries(study, '55', '매출'), operatingIncome: ofSeries(study, '55', '영업이익'), netIncome: ofSeries(study, '55', '순이익'),
		cfOperating: ofSeries(study, '21', '영업활동 현금흐름'), cash: ofSeries(study, '25', '현금'), currentAssets: ofSeries(study, '25', '현금')
	};
	const each = <T>(read: (values: (number | null)[], i: number) => T) => Object.fromEntries(ITEMS.map((item) => {
		const values = study.axis.map((_, i) => filed[item]?.[i] ?? null).map((value) => value && value * 1e8);
		return [item, values.map((_, i) => read(values, i))];
	})) as Record<Account, T[]>;
	return {
		axis: study.axis, receipts: [], scopes: study.axis.map(() => 'CFS'), names: {},
		values: each((values, i) => values[i]!),
		yearly: each((values, i) => (values[i] == null || values[i - 4] == null ? null : [values[i], values[i - 4]!]))
	};
}
/** 재무제표의 금액으로 작성한 결론과 이유입니다. 보고서에서 확인한 원인이 있는 분기에는 그 원인을 설명합니다. */
export function opening({ study, ledger }: StudyCompany, { from, at, when }: Span, { cause, outflow }: Pick<Quarter, 'cause' | 'outflow'> = {}): Opening {
	const shown = ledgerFrom(study);
	// 회계 기준을 변경해 과거 금액을 다시 작성한 회사가 있으므로, 화면에 표시하는 매출과 이익이 재무제표와 같은 분기에만 재무제표 전체를 사용합니다.
	const same = (i: number) => (['revenue', 'operatingIncome', 'netIncome'] as const).every((item) => {
		const [filed, amount] = [ledger?.values[item][ledger.axis.indexOf(study.axis[i])], shown.values[item][i]!];
		return filed != null && Math.abs(filed - amount) <= Math.abs(amount) * 0.01;
	});
	const whole = same(from) && same(at) ? ledger! : shown;
	const { title, reasons: [why, ...rest] } = openingOf(whole, whole.axis.indexOf(study.axis[at]), whole.axis.indexOf(study.axis[from]), when)!;
	return { title, reasons: [
		cause ? `순이익은 ${cause.name} ${cause.amount}의 영향으로 줄었습니다.` : why,
		...(outflow ? [`${outflow} 영업활동에서 현금 ${josa(won(ofSeries(study, '21', '영업활동 현금흐름')[at] * 1e8), ['이', '가'])} 나갔습니다.`] : rest)
	].filter((text) => text !== undefined) };
}
/** 두 회사의 증감을 한 문장으로 설명합니다. 방향이 같으면 동사를 한 번만 사용합니다. 금액은 늘거나 줄고 단가는 오르거나 내립니다. */
function turns(name: string, rates: number[], firms: string[], price?: boolean) {
	const [and, end] = price ? [['오르고', '내리고'], ['올랐습니다.', '내렸습니다.']] : [['늘고', '줄고'], ['늘었습니다.', '줄었습니다.']];
	const parts = rates.map((rate, i) => `${josa(firms[i], ['이', '가'])}\u00a0${percent(rate)}${!i && rates[0] > 0 === rates[1] > 0 ? ',' : ` ${(i ? end : and)[rate > 0 ? 0 : 1]}`}`);
	return `${josa(name, ['은', '는'])} ${parts.join(' ')}`;
}
/** 회사를 비교하는 첫 화면입니다. 이익률과 현금이 높은 회사를 먼저 표시하고 매출과 순이익의 증감을 이어서 설명합니다. causes는 회사마다 순이익이 줄어든 원인이며, 두 회사의 원인이 같으면 한 번만 설명합니다. */
export function leaders(companies: StudyCompany[], span: Span, causes: Quarter['cause'][] = []): Opening {
	const firms = companies.map(({ name }) => name);
	const [margin, cash] = [margins, cover].map((of) => { const [a, b] = companies.map(({ study }) => of(study)[span.at]); return a === b ? '' : firms[a > b ? 0 : 1]; });
	const title = margin && margin === cash ? `${josa(cash, ['이', '가'])} 영업이익률과 차입금 대비 현금이 모두 높습니다.` : `영업이익률은 ${margin || '두 회사가 같고'}${margin ? ',' : ''} 차입금\u00a0대비\u00a0현금은 ${cash ? `${josa(cash, ['이', '가'])} 높` : '두 회사가 같'}습니다.`;
	const [sale, net] = ['매출', '순이익'].map((name) => turns(name, companies.map(({ study }) => turned(ofSeries(study, '55', name), span)), firms));
	const [one, two] = causes;
	return { title, reasons: [`${span.when}보다 ${sale}`, `${net}${one && one.name === two?.name ? ` 두 회사 모두 ${one.name}의 영향입니다.` : ''}`] };
}

/** 회사를 비교하는 수치의 이름과 단위입니다. 두 회사는 규모가 다르므로 금액은 그 분기 매출 대비 비율로 환산하고, 단가는 첫 분기를 100으로 표시합니다. */
const scaled = ({ name, unit, digits = 0, sum }: Key) => (unit === '억' ? { level: `매출 대비 ${name}`, unit: '%', digits: 1 } : { level: name + (unit === '원' ? '(2024년 1분기를 100으로 표시)' : sum ? '(연초부터 누적)' : ''), unit: unit === '원' ? '' : unit, digits: unit === '원' ? 1 : digits });
/** 두 회사의 비교 수치를 모든 분기에 표시하는 그래프입니다. 수치가 없는 질문은 두 회사의 약속을 차례로 표시합니다. */
export function duel(rows: QuarterRow[], companies: StudyCompany[]): QuarterRow {
	const [{ key, figure }] = rows;
	if (!key) return { ...rows[0], lanes: rows.flatMap(({ lanes = [] }, s) => lanes.map((lane) => ({ ...lane, name: `${companies[s].name} · ${lane.name}` }))) };
	const series = rows.map(({ key }, s) => ({
		name: companies[s].name,
		values: key!.values.map((value, i) => (value === null ? null : key!.unit === '억' ? (value / companies[s].study.sales[i]) * 100 : key!.unit === '원' ? (value / key!.values[0]!) * 100 : value)) as number[]
	}));
	// 현금 비율의 기준선은 갚을 차입금과 같은 금액인 100%입니다.
	return { ...rows[0], ...scaled(key), figure: 'duel', series, start: key.unit === '원' || figure === 'fill' ? 100 : 0 };
}
/** 두 회사를 한 문장으로 비교해 질문에 답합니다. */
export function versus(rows: QuarterRow[], companies: StudyCompany[], at: number) {
	const firms = companies.map(({ name }) => name);
	const [{ key, figure }] = rows;
	if (!key) return '두 회사 모두 발표한 약속을 이행했습니다.';
	if (key.unit === '원') return `1년 전보다 ${turns(key.name, rows.map(({ key }) => turned(key!.values as number[], { from: at - 4, at })), firms, true)}`;
	const { unit, digits } = scaled(key);
	const name = unit === key.unit ? key.name : `매출 대비 ${key.name}`;
	const [a, b] = duel(rows, companies).series!.map(({ values }) => Number(values[at].toFixed(digits)));
	if (figure === 'fill') {
		const [x, y] = [a >= 100, b >= 100];
		if (x === y) return `두 회사 모두 현금만으로${x ? ' 갚을 수 있습니다.' : '는 부족합니다.'}`;
		return `${josa(firms[0], ['은', '는'])} 현금만으로 ${x ? '모두 갚을 수 있고' : '부족하고'} ${josa(firms[1], ['은', '는'])} ${y ? '모두 갚을 수 있습니다.' : '부족합니다.'}`;
	}
	const say = (value: number) => amount(value, { unit, digits });
	if (a === b) return `두 회사의 ${josa(name, ['이', '가'])} ${josa(say(a), ['으로', '로'])} 같습니다.`;
	// 두 값이 모두 음수이면 더 나쁜 회사를 먼저 설명합니다.
	const worse = a < 0 && b < 0;
	const [one, two] = [a, b].map((value, s) => ({ firm: firms[s], value })).sort((x, y) => (worse ? x.value - y.value : y.value - x.value));
	return `${josa(name, ['은', '는'])} ${worse ? '두 회사 모두 마이너스이며 ' : ''}${one.firm}(${say(one.value)})${josa(one.firm, ['이', '가']).slice(one.firm.length)} ${two.firm}(${say(two.value)})보다 ${worse ? '낮' : unit === '%' ? '높' : '많'}습니다.`;
}

/** 날짜, 숫자와 단위, 기호와 조사가 줄 끝에서 나뉘지 않게 줄바꿈 없는 붙임표와 공백을 사용합니다. */
export const keep = (text: string) => text.replace(/(\d)-(?=\d)/g, '$1\u2011').replace(/([%)])(?=[가-힣])/g, '$1\u2060')
	.replace(/(\d[조억만천]?|\([억만]|⟧|백만|천) (?=[원주개]|백만 원|천 원)|(\d[조억만천]) (?=\d)|([세석]) (?=[번달])|((?:^|[\s⟦])[약연]) (?=\d)/g, '$1$2$3$4\u00a0');
/** ⟨이전 표기⟩와 ⟦새 표기⟧를 기준으로 문장을 나눕니다. */
export const pieces = (text: string) => keep(text).split(/(⟨[^⟩]*⟩|⟦[^⟧]*⟧)/).filter(Boolean)
	.map((part) => ({ kind: part.charAt(0), text: part.replace(/[⟨⟩⟦⟧]/g, '') }));
