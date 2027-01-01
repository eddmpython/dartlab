import { profileFor } from './companies';
import { periodLabel, yearOf, type Report, type Study } from './study';

// 회사 규모가 달라도 비교할 수 있게 모든 금액을 매출 100원당 금액으로 환산합니다. 화면의 점 하나는 1원입니다.
export type Mark = 'profit' | 'due' | 'cash';
export interface Row { name: string; value: number; amount: number; mark: Mark }
export interface Group { name: string; rows: Row[] }
export interface Part { name: string; value: number }
export interface Field { name: string; abroad: Part[]; home: Part; now: number; before: number }
export interface Scene { question: string; answer: string; detail: string; sources: string[]; groups?: Group[]; fields?: Field[]; notes?: string[] }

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

/** 0원 선의 왼쪽과 오른쪽에 필요한 점의 칸 수입니다. */
export function span(groups: Group[]) {
	const values = groups.flatMap((group) => group.rows.map((row) => row.value));
	return { left: Math.ceil(Math.max(0, ...values.map((value) => -value))), right: Math.ceil(Math.max(0, ...values)) };
}

const nameOf = (report: Report) => profileFor(report.code)!.name;
/** 회사 이름에 '은' 또는 '는'을 연결합니다. */
const topic = (name: string) => name + ((name.charCodeAt(name.length - 1) - 0xac00) % 28 ? '은' : '는');
const moved = (from: number, to: number) => `${one(from)}원에서 ${one(to)}원으로 ${to > from ? '증가' : '감소'}했습니다`;
const perSales = (report: Report) => (amount: number) => (amount / report.stats.sales[0]) * 100;
const earlierOf = (study: Study, report: Report): Report | undefined => study.reports[report.code][`${yearOf(report) - 1}Q3`];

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
	const of = perSales(report);
	const due = receivable(report);
	const profit = report.stats.op[0];
	const cash = report.stats.cash[0];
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
	return `${nameOf(report)} 매출 ${eok(report.stats.sales[0])} · ${one(profit)} − ${one(due)} ${rest < 0 ? '−' : '+'} 그 밖의 항목 ${one(Math.abs(rest))} = ${one(cash)}원`;
}

/** 이후 보고서에서 같은 기간의 영업이익을 재작성했으면 그 금액을 안내합니다. */
function restated(study: Study, report: Report): string[] {
	const later = study.reports[report.code][`${yearOf(report) + 1}Q3`];
	if (!later || later.stats.op[1] === report.stats.op[0]) return [];
	return [`${nameOf(report)} 영업이익은 이후 공시에서 ${eok(later.stats.op[1])}으로 재작성됐습니다. 이 화면은 당시 발표액을 사용합니다.`];
}

/** 영업활동과 투자활동의 합계가 부족하면 조달 방법을, 남으면 사용처를 설명합니다. */
function funding(report: Report) {
	const of = perSales(report);
	const [cash, invest, finance, change] = [report.stats.cash[0], report.flows.invest[0], report.flows.finance[0], report.flows.change[0]];
	const free = of(cash + invest);
	const rows: Row[] = [
		{ name: '영업활동 현금흐름', value: of(cash), amount: cash, mark: 'cash' },
		{ name: '투자활동 현금흐름', value: of(invest), amount: invest, mark: 'cash' },
		{ name: '재무활동 현금흐름', value: of(finance), amount: finance, mark: 'cash' }
	];
	if (free >= 0) return { free, rows, answer: `투자에 ${one(of(-invest))}원을 사용하고 ${one(free)}원이 남았습니다`, other: (name: string) => `${topic(name)} 투자에 ${one(of(-invest))}원을 사용하고 ${one(free)}원이 남았습니다.` };
	if (finance > 0) return { free, rows, answer: `재무활동으로 ${one(of(finance))}원을 조달했습니다`, other: (name: string) => `${topic(name)} 재무활동으로 ${one(of(finance))}원을 조달했습니다.` };
	return { free, rows, answer: `보유하던 현금이 ${one(of(-change))}원 감소했습니다`, other: (name: string) => `${name}의 보유 현금은 ${one(of(-change))}원 감소했습니다.` };
}

function fundingScene(reports: Report[]): Scene {
	const items = reports.map(funding);
	return {
		question: items[0].free < 0 ? '부족한 현금은 어떻게 마련했습니까?' : '들어온 현금은 어디에 사용했습니까?',
		answer: items[0].answer,
		detail: items[1] ? items[1].other(nameOf(reports[1])) : '영업활동과 투자활동의 합계를 재무활동과 비교했습니다.',
		groups: reports.map((report, i) => ({ name: nameOf(report), rows: items[i].rows })),
		sources: reports.map((report) => `${report.id}/cf`)
	};
}

/** 해당 보고서의 당기·전년 동기에 이전 보고서의 전년 동기를 추가해 최대 세 해를 연결합니다. */
function cashHistory(study: Study, report: Report): Row[] {
	const year = yearOf(report);
	const earlier = earlierOf(study, report);
	const points: [year: number, amount: number, sales: number][] = [
		[year - 1, report.stats.cash[1], report.stats.sales[1]],
		[year, report.stats.cash[0], report.stats.sales[0]]
	];
	if (earlier) points.unshift([year - 2, earlier.stats.cash[1], earlier.stats.sales[1]]);
	return points.map(([at, amount, sales]) => ({ name: periodLabel(`${at}Q3`), value: (amount / sales) * 100, amount, mark: 'cash' }));
}

function historyScene(study: Study, reports: Report[]): Scene {
	const series = reports.map((report) => cashHistory(study, report));
	const [main, other] = series;
	const now = main[main.length - 1].value;
	const turned = now < 0 && main[0].value > 0;
	const falling = series.every((rows) => rows.length > 2 && rows.every((row, i) => !i || row.amount < rows[i - 1].amount));
	const from = (rows: Row[]) => rows[turned ? 0 : rows.length - 2].value;
	return {
		question: now < 0 ? '작년에도 현금이 나갔습니까?' : '작년에도 현금이 들어왔습니까?',
		answer: turned ? `${main.length - 1}년 전에는 ${one(main[0].value)}원이 들어왔습니다` : moved(from(main), now),
		detail: other && falling
			? '두 회사 모두 영업활동 현금흐름이 2년 연속 감소했습니다.'
			: other ? `${topic(nameOf(reports[1]))} ${moved(from(other), other[other.length - 1].value)}.` : '영업활동 현금흐름을 매출 100원당 금액으로 환산했습니다.',
		groups: reports.map((report, i) => ({ name: nameOf(report), rows: series[i] })),
		sources: reports.flatMap((report) => [report, earlierOf(study, report)]).flatMap((report) => (report ? [`${report.id}/cf`] : []))
	};
}

function regionField(report: Report, regions: NonNullable<Report['regions']>): Field {
	const [sales, prior] = report.stats.sales;
	const home = regions.find(([name]) => HOME.includes(name))!;
	const away = regions.filter((region) => region !== home).sort((a, b) => b[1] - a[1]);
	const shown = away.length > 4 ? away.slice(0, 3) : away;
	const abroad = shown.map(([name, amount]) => ({ name, value: (amount / sales) * 100 }));
	const rest = away.slice(shown.length).reduce((sum, [, amount]) => sum + amount, 0);
	if (rest) abroad.push({ name: '그 밖의 국가', value: (rest / sales) * 100 });
	return {
		name: nameOf(report), abroad, home: { name: home[0], value: (home[1] / sales) * 100 },
		now: 100 - (home[1] / sales) * 100, before: 100 - (home[2] / prior) * 100
	};
}

function regionScene(reports: Report[]): Scene | null {
	const fields = reports.flatMap((report) => (report.regions ? [regionField(report, report.regions)] : []));
	if (fields.length < reports.length) return null;
	const [main, other] = fields;
	return {
		question: '매출은 어디에서 발생합니까?',
		answer: `100원 중 ${plain(main.now)}원이 해외 지역에서 발생했습니다`,
		detail: `전년 동기 ${moved(main.before, main.now)}.${other ? ` ${topic(other.name)} ${moved(other.before, other.now)}.` : ''}`,
		fields,
		sources: reports.flatMap((report) => (report.regionSource ? [report.regionSource] : [])),
		notes: [
			'지역은 공시의 구분을 따릅니다. 국내 법인이 수출한 금액은 국내에 포함될 수 있습니다.',
			...reports.flatMap((report) => (report.regionNote ? [`${nameOf(report)} · ${report.regionNote}`] : []))
		]
	};
}

/** 첫 문장에서 마지막 근거까지 같은 기준으로 연결한 장면 목록입니다. 첫 장면은 화면의 제목입니다. */
export function wonStory(study: Study, report: Report, peer?: Report) {
	const reports = peer ? [report, peer] : [report];
	const b = balance(report);
	const gap = b.cash - b.profit;
	const same = b.profit >= 0 === b.cash >= 0;
	const lead = {
		title: [
			b.profit < 0
				? `100원을 팔아 ${plain(b.profit)}원 손실을 기록했${same ? '고' : '지만'}`
				: `100원을 팔아 ${plain(b.profit)}원을 남겼${same ? '고' : '지만'}`,
			`영업에서 현금 ${plain(b.cash)}원이 ${b.cash < 0 ? '나갔습니다' : '들어왔습니다'}`
		],
		detail: b.cash < 0 && b.receivable.lease
			? '가장 큰 원인은 금융리스 렌탈입니다. 설치할 때 매출을 기록하고 대금은 계약 기간에 나누어 받습니다.'
			: `영업활동 현금흐름은 영업이익보다 ${one(Math.abs(gap))}원 ${gap > 0 ? '많습니다' : '적습니다'}. 아직 받지 않은 대금은 ${one(b.due)}원 증가했습니다.`,
		groups: reports.map((item) => ({ name: nameOf(item), rows: balanceRows(item) })),
		sums: reports.map(balanceSum),
		notes: [
			...(b.receivable.lease ? ['한국채택국제회계기준 제1116호 · 제조자 또는 판매자인 리스제공자는 리스개시일에 금융리스 수익을 인식합니다.'] : []),
			...reports.flatMap((item) => restated(study, item))
		],
		sources: [...new Set(reports.flatMap((item) => [`${item.id}/isheet`, `${item.id}/cf`, ...receivable(item).sources]))]
	};
	const scenes = [fundingScene(reports), historyScene(study, reports), regionScene(reports)].filter((scene): scene is Scene => !!scene);
	// 모든 그래프가 같은 점 크기를 사용하도록 가장 긴 그래프를 기준으로 칸 수를 정합니다.
	const widths = [lead, ...scenes].flatMap((scene) => (scene.groups ? [span(scene.groups)] : [])).map(({ left, right }) => left + right);
	return { lead, scenes, width: Math.max(...widths) };
}
