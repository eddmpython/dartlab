import { profileFor } from './companies';
import { periodLabel, yearOf, type Report, type Study } from './study';

// 회사 규모가 달라도 비교할 수 있게 모든 금액을 매출 100원당 금액으로 환산합니다. 화면의 점 하나는 1원입니다.
export type Mark = 'profit' | 'due' | 'cash' | 'lost';
export interface Row { name: string; value: number; amount: number; mark: Mark }
export interface Group { name: string; rows: Row[] }
export interface Part { name: string; value: number }
export interface Field { name: string; abroad: Part[]; home: Part; note?: string }
export interface Scene { question: string; answer: string; detail: string; sources: string[]; groups?: Group[]; fields?: Field[] }

const HOME = ['국내', '대한민국', '한국'];
const DUE = /^(매출채권|금융리스채권)/;

export const one = (value: number) => (value < 0 ? '−' : '') + Math.abs(value).toFixed(1);
export const eok = (amount: number) => `${amount < 0 ? '−' : ''}${Math.round(Math.abs(amount) / 1e8).toLocaleString('ko-KR')}억 원`;
/** 제목에 표시하는 금액입니다. 5원보다 작으면 반올림 차이가 커지므로 소수점 첫째 자리까지 표시합니다. */
export const plain = (value: number) => Math.abs(value).toFixed(Math.abs(value) < 5 ? 1 : 0);

/** 점의 크기 목록입니다. 1원 미만은 넓이를 금액에 비례해 축소한 점으로 표시합니다. */
export function dotSizes(value: number): number[] {
	const size = Math.abs(value);
	const whole = Math.floor(size + 1e-9);
	const part = size - whole;
	return [...Array<number>(whole).fill(1), ...(part > 0.02 ? [Math.max(Math.sqrt(part), 0.2)] : [])];
}

const nameOf = (report: Report) => profileFor(report.code)!.name;
/** 회사 이름에 '은' 또는 '는'을 연결합니다. */
const topic = (name: string) => name + ((name.charCodeAt(name.length - 1) - 0xac00) % 28 ? '은' : '는');
const moved = (from: number, to: number) => (to > from ? '증가' : '감소');

/** 이 기간에 증가한 매출채권과 금융리스채권입니다. 현금흐름표의 음수는 채권 증가를 의미합니다. */
function receivable(report: Report) {
	const items = [...report.operating, ...(report.trade ? [report.trade] : [])].filter(([name]) => DUE.test(name));
	const lease = items.some(([name]) => name.startsWith('금융리스채권'));
	return {
		amount: -items.reduce((sum, [, amount]) => sum + amount, 0),
		name: lease ? '매출채권·금융리스채권 증가' : '매출채권 증가',
		lease,
		sources: [...new Set(items.map(([, , source]) => source))]
	};
}

export function balance(report: Report) {
	const sales = report.stats.sales[0];
	const due = receivable(report);
	const profit = report.stats.op[0];
	const cash = report.stats.cash[0];
	const of = (amount: number) => (amount / sales) * 100;
	return { profit: of(profit), due: of(due.amount), cash: of(cash), rest: of(cash - profit + due.amount), receivable: due };
}

function balanceRows(report: Report): Row[] {
	const b = balance(report);
	return [
		{ name: '영업이익', value: b.profit, amount: report.stats.op[0], mark: 'profit' },
		{ name: b.receivable.name, value: b.due, amount: b.receivable.amount, mark: 'due' },
		{ name: '영업활동 현금흐름', value: b.cash, amount: report.stats.cash[0], mark: 'cash' }
	];
}

/** 세 항목의 관계를 확인하는 계산식입니다. 감가상각비와 법인세 납부 등은 그 밖의 항목으로 합산합니다. */
function balanceSum(report: Report): string {
	const { profit, due, cash, rest } = balance(report);
	return `${nameOf(report)} ${one(profit)} − ${one(due)} ${rest < 0 ? '−' : '+'} 그 밖의 항목 ${one(Math.abs(rest))} = ${one(cash)}원`;
}

const earlierOf = (study: Study, report: Report): Report | undefined => study.reports[report.code][`${yearOf(report) - 1}Q3`];

interface Point { year: number; amount: number; value: number }

/** 해당 보고서의 당기·전년 동기에 이전 보고서의 전년 동기를 추가해 최대 세 해를 연결합니다. */
function history(study: Study, report: Report, pick: (r: Report) => [number, number] | undefined): Point[] {
	const year = yearOf(report);
	const earlier = earlierOf(study, report);
	const points: Point[] = [];
	const add = (at: number, amount: number | undefined, sales: number) => {
		if (amount !== undefined) points.push({ year: at, amount, value: (amount / sales) * 100 });
	};
	if (earlier) add(year - 2, pick(earlier)?.[1], earlier.stats.sales[1]);
	add(year - 1, pick(report)?.[1], report.stats.sales[1]);
	add(year, pick(report)?.[0], report.stats.sales[0]);
	return points;
}

const historyRows = (points: Point[], mark: Mark): Row[] =>
	points.map(({ year, amount, value }) => ({ name: periodLabel(`${year}Q3`), value, amount, mark }));
const steady = (points: Point[], direction: 1 | -1) =>
	points.length > 2 && points.every((point, i) => !i || (point.amount - points[i - 1].amount) * direction > 0);

function cashScene(study: Study, reports: Report[]): Scene {
	const series = reports.map((report) => history(study, report, (r) => r.stats.cash));
	const [main, other] = series;
	const now = main[main.length - 1];
	const before = main[main.length - 2];
	const oldest = main[0];
	const answer = now.value < 0 && oldest.value > 0
		? `${now.year - oldest.year}년 전에는 ${one(oldest.value)}원이 들어왔습니다`
		: `${one(before.value)}원에서 ${one(now.value)}원으로 ${moved(before.value, now.value)}했습니다`;
	const detail = other && series.every((points) => steady(points, -1))
		? '두 회사 모두 영업활동 현금흐름이 2년 연속 감소했습니다.'
		: other
			? `${topic(nameOf(reports[1]))} ${one(other[0].value)}원에서 ${one(other[other.length - 1].value)}원으로 ${moved(other[0].value, other[other.length - 1].value)}했습니다.`
			: '영업활동 현금흐름을 매출 100원당 금액으로 환산했습니다.';
	return {
		question: now.value < 0 ? '작년에도 현금이 나갔습니까?' : '작년에도 현금이 들어왔습니까?',
		answer, detail,
		groups: reports.map((report, i) => ({ name: nameOf(report), rows: historyRows(series[i], 'cash') })),
		sources: reports.flatMap((report) => [report, earlierOf(study, report)]).flatMap((report) => (report ? [`${report.id}/cf`] : []))
	};
}

/** 영업활동과 투자활동의 합계가 부족하면 조달 방법을, 남으면 사용처를 설명합니다. */
function funding(report: Report) {
	const per = (amount: number) => (amount / report.stats.sales[0]) * 100;
	const cash = per(report.stats.cash[0]);
	const invest = per(report.flows.invest[0]);
	const finance = per(report.flows.finance[0]);
	const change = per(report.flows.change[0]);
	const free = cash + invest;
	const text = free >= 0
		? `투자에 ${one(-invest)}원을 사용하고 ${one(free)}원이 남았습니다`
		: finance > 0
			? `재무활동으로 ${one(finance)}원을 조달했습니다`
			: `보유하던 현금 ${one(-change)}원을 사용했습니다`;
	const rows: Row[] = [
		{ name: '영업활동 현금흐름', value: cash, amount: report.stats.cash[0], mark: 'cash' },
		{ name: '투자활동 현금흐름', value: invest, amount: report.flows.invest[0], mark: 'cash' },
		{ name: '재무활동 현금흐름', value: finance, amount: report.flows.finance[0], mark: 'cash' }
	];
	return { free, text, rows };
}

function fundingScene(reports: Report[]): Scene {
	const [main, other] = reports.map(funding);
	return {
		question: main.free < 0 ? '부족한 현금은 어떻게 마련했습니까?' : '들어온 현금은 어디에 사용했습니까?',
		answer: main.text,
		detail: other ? `${topic(nameOf(reports[1]))} ${other.text}.` : '영업활동과 투자활동의 합계를 재무활동과 비교했습니다.',
		groups: reports.map((report, i) => ({ name: nameOf(report), rows: [main, other][i].rows })),
		sources: reports.map((report) => `${report.id}/cf`)
	};
}

function lossScene(study: Study, reports: Report[]): Scene | null {
	if (reports.some((report) => !report.loss)) return null;
	const series = reports.map((report) => history(study, report, (r) => r.loss && [r.loss[1], r.loss[2]]));
	const main = series[0];
	const both = reports.length > 1 && series.every((points) => points.every((point, i) => !i || point.value > points[i - 1].value));
	return {
		question: '아직 받지 않은 대금은 모두 받을 수 있습니까?',
		answer: `${one(main[main.length - 1].value)}원은 받지 못할 것으로 예상했습니다`,
		detail: both && main.length > 2
			? '매출 100원당 손상차손은 두 회사 모두 2년 연속 증가했습니다.'
			: `전년 동기에는 매출 100원당 ${one(main[main.length - 2].value)}원이었습니다.`,
		groups: reports.map((report, i) => ({ name: nameOf(report), rows: historyRows(series[i], 'lost') })),
		sources: reports.flatMap((report) => [report, earlierOf(study, report)]).flatMap((report) => (report?.loss ? [report.loss[3]] : []))
	};
}

function regionField(report: Report): Field & { now: number; before: number } {
	const [sales, prior] = report.stats.sales;
	const home = report.regions.find(([name]) => HOME.includes(name))!;
	const away = report.regions.filter((region) => region !== home).sort((a, b) => b[1] - a[1]);
	const shown = away.length > 5 ? away.slice(0, 4) : away;
	const abroad = shown.map(([name, amount]) => ({ name, value: (amount / sales) * 100 }));
	const rest = away.slice(shown.length).reduce((sum, [, amount]) => sum + amount, 0);
	if (rest) abroad.push({ name: '그 밖의 국가', value: (rest / sales) * 100 });
	return {
		name: nameOf(report), abroad, home: { name: home[0], value: (home[1] / sales) * 100 }, note: report.regionNote,
		now: 100 - (home[1] / sales) * 100, before: 100 - (home[2] / prior) * 100
	};
}

function regionScene(reports: Report[]): Scene {
	const fields = reports.map(regionField);
	const [main, other] = fields;
	return {
		question: '매출은 어디에서 발생합니까?',
		answer: `100원 중 ${plain(main.now)}원이 해외에서 발생했습니다`,
		detail: `전년 동기 ${one(main.before)}원에서 ${one(main.now)}원으로 ${moved(main.before, main.now)}했습니다.`
			+ (other ? ` ${topic(other.name)} ${one(other.before)}원에서 ${one(other.now)}원으로 ${moved(other.before, other.now)}했습니다.` : ''),
		fields,
		sources: reports.map((report) => report.regionSource)
	};
}

/** 첫 문장에서 마지막 근거까지 같은 기준으로 연결한 장면 목록입니다. 첫 장면은 화면의 제목입니다. */
export function wonStory(study: Study, report: Report, peer?: Report) {
	const reports = peer ? [report, peer] : [report];
	const b = balance(report);
	const gap = b.cash - b.profit;
	const lead = {
		title: [
			`100원을 팔아 ${plain(b.profit)}원을 ${b.cash < 0 ? '남겼지만' : '남겼고'}`,
			`영업에서 현금 ${plain(b.cash)}원이 ${b.cash < 0 ? '나갔습니다' : '들어왔습니다'}`
		],
		detail: b.cash < 0 && b.receivable.lease
			? '가장 큰 원인은 금융리스 렌탈입니다. 설치할 때 매출을 기록하고 대금은 계약 기간에 나누어 받습니다.'
			: `영업활동 현금흐름은 영업이익보다 ${one(Math.abs(gap))}원 ${gap > 0 ? '많습니다' : '적습니다'}. 아직 받지 않은 대금은 ${one(b.due)}원 증가했습니다.`,
		groups: reports.map((item) => ({ name: nameOf(item), rows: balanceRows(item) })),
		sums: reports.map(balanceSum),
		sources: reports.flatMap((item) => [`${item.id}/isheet`, `${item.id}/cf`, ...balance(item).receivable.sources])
			.filter((key, i, all) => all.indexOf(key) === i)
	};
	const scenes = [fundingScene(reports), cashScene(study, reports), lossScene(study, reports), regionScene(reports)].filter((scene): scene is Scene => !!scene);
	// 모든 그래프가 같은 점 크기를 사용하도록 가장 긴 그래프를 기준으로 칸 수를 정합니다.
	const spans = [lead, ...scenes].flatMap((scene) => (scene.groups ? [span(scene.groups)] : []));
	return {
		lead, scenes,
		left: Math.max(...spans.map((item) => item.left)),
		right: Math.max(...spans.map((item) => item.right)),
		width: Math.max(...spans.map((item) => item.left + item.right))
	};
}

/** 0원 선의 왼쪽과 오른쪽에 필요한 점의 칸 수입니다. */
export function span(groups: Group[]) {
	const values = groups.flatMap((group) => group.rows.map((row) => row.value));
	return { left: Math.ceil(Math.max(0, ...values.map((value) => -value))), right: Math.ceil(Math.max(0, ...values)) };
}
