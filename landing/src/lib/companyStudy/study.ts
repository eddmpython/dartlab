import type { CompanyCondition } from '$lib/companyScreens';
import { profileFor, type Profile } from './companies';

export const states = { fact: '공시 확인', part: '일부 확인', need: '미확인', self: '직접 판단' };
export const areas = ['사업·제품', '고객·거래', '위험·환경', '재무제표', '경영진', '성장·인수', '국내 기업', '자기 점검'];
export type Question = { id: string; area: string; title: string; method: string; mode: string; source: string };
export type Answer = [state: keyof typeof states, text: string, references: string[], limit: string];
export type Source = [receipt: string, title: string, url: string, code: string];

export interface Report {
	id: string;
	code: string;
	period: string;
	// 연결 실적은 해당 보고서의 당기·전년 동기 금액(원), 제품별 매출은 백만원입니다.
	stats: Record<'sales' | 'op' | 'net' | 'cash', [number, number]>;
	mix: [string, number, number][];
	total: number;
	split?: [string, number][];
	products: { names: string[]; section: string };
	payment: string;
	operating: [string, number, string][];
	cfRows: [string, number, number][];
	// 투자활동·재무활동 현금흐름과 현금및현금성자산의 증감(환율 효과 포함)입니다. 당기·전년 동기 순서입니다.
	flows: Record<'invest' | 'finance' | 'change', [number, number]>;
	// 매출 100원당 비교에 사용하는 주석 금액(원)입니다. 손상차손과 지역별 매출은 당기·전년 동기 순서입니다.
	trade?: [name: string, amount: number, source: string];
	loss?: [name: string, current: number, prior: number, source: string];
	regions: [name: string, current: number, prior: number][];
	regionSource: string;
	regionNote?: string;
	segments?: string | null;
	charts?: { held: number[]; total: number[] } | { before: number; after: number; former: number; amount: number } | { repayment: number };
	answers: Record<string, Answer>;
}

export interface Study {
	profile: Profile;
	periods: string[];
	questions: Question[];
	reports: Record<string, Record<string, Report>>;
	sources: Record<string, Source>;
}

// 지원하지 않는 기간·비교 조건으로 이동한 경우 같은 회사의 다른 보고서로 대체하지 않습니다.
export function selection(study: Study, condition: CompanyCondition) {
	const { profile, reports, periods } = study;
	const period = condition.period || periods[0];
	const report = periods.includes(period) ? reports[profile.code][period] : undefined;
	const vs = condition.vs.filter((code) => code !== profile.code);
	const other = vs.length === 1 ? profileFor(vs[0]) : undefined;
	const peer = report && other ? reports[other.code]?.[period] : undefined;
	return { period, vs, report, peer };
}

export function matchQuestion(question: Question, reports: Report[], input: string, state: string, pins: string[]) {
	const { id, title, area, method } = question;
	const normalize = (value: string) => value.replace(/\s+/g, '').toLowerCase();
	const word = normalize(input);
	if (state === 'pinned' ? !pins.includes(id) : state && reports[0].answers[id][0] !== state) return false;
	if (!word) return true;
	if (/^k?\d+(번)?$/.test(word)) return id.toLowerCase() === word.replace(/번$/, '');
	return normalize([area, title, method, ...reports.flatMap(({ answers }) => answers[id].slice(1))].join(' ')).includes(word);
}

export function methodFor(q: Question, report: Report) {
	if (q.id === '10') return profileFor(report.code)?.appliance
		? '만기가 도래한 계약 중 실제로 갱신한 계약의 비율을 확인합니다.'
		: '같은 기간에 처음 구매한 사람 중 다시 구매한 사람의 비율을 확인합니다.';
	if (q.id === '22') return report.code === '021240'
		? '기말 계정 수를 전년 같은 시점의 계정 수와 비교합니다.'
		: '누적액과 분기 실적을 구분하고, 같은 분류 기준의 전년 동기 금액과 비교합니다.';
	return q.method;
}

export const yearOf = (report: Report) => Number(report.period.slice(0, 4));
export const periodLabel = (period: string) => period.slice(0, 4) + '년 1~9월';
export const number = (value: number, digits = 0) =>
	value.toLocaleString('ko-KR', { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const margin = (report: Report, index = 0) => report.stats.op[index] / report.stats.sales[index] * 100;

export function marginGap(a: Report, b: Report) {
	const previous = Math.abs(margin(a, 1) - margin(b, 1));
	const current = Math.abs(margin(a) - margin(b));
	return { previous, current };
}

export function ownership(held: number[], total: number[]) {
	const first = held[0] / total[0] * 100;
	const interim = held[1] / total[0] * 100;
	const last = held[1] / total[1] * 100;
	return { first, interim, last, holding: interim - first, cancellation: last - interim };
}
