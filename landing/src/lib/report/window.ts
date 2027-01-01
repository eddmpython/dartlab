// 보고서가 다루는 최근 기간. 공시된 분기는 값의 크기와 관계없이 모두 포함한다.
// 예전에는 이익률이나 매출이 과거 범위를 벗어난 분기를 자료 오류로 제외해 SK하이닉스 2026년 2·3분기와
// 삼성전자 2026년 3분기가 빠졌다. 제외된 198개 회사를 대조한 결과 182개는 공시 누적 금액의 차이와 일치했고,
// 나머지는 회사가 이전 분기를 재작성했거나 직전 보고서가 없는 경우였다.
import type { TerminalFinance, Num } from '@dartlab/ui-contracts';
import { pYear } from './format';

export interface QWindow {
	periods: string[];
	pick: (series: Num[]) => Num[];
	/** 전년 같은 기간 대비 %. 그 기간의 공시가 없으면 null 이다. */
	yoy: (series: Num[]) => Num[];
	/** 바로 앞 기간 대비 %. 그 기간의 공시가 없으면 null 이다. */
	qoq: (series: Num[]) => Num[];
}

// 기간은 달력 순서로 배열한다. 수집되지 않은 기간은 빈 칸으로 남겨 떨어진 두 기간을 이웃으로 비교하지 않는다.
function windowOf(labels: string[], want: number, before: (label: string, steps: number) => string, perYear: number): QWindow | null {
	const last = labels[labels.length - 1];
	if (!last) return null;
	const recent = Array.from({ length: want }, (_, k) => before(last, want - 1 - k));
	const periods = recent.slice(recent.findIndex((p) => labels.includes(p)));
	if (periods.filter((p) => labels.includes(p)).length < 2) return null;
	const at = (series: Num[], label: string): Num => {
		const v = series[labels.indexOf(label)];
		return v != null && Number.isFinite(v) ? v : null;
	};
	const change = (steps: number) => (series: Num[]): Num[] =>
		periods.map((p) => {
			const cur = at(series, p);
			const prev = at(series, before(p, steps));
			return cur != null && prev != null && prev !== 0 ? +(((cur - prev) / Math.abs(prev)) * 100).toFixed(1) : null;
		});
	return { periods, pick: (series) => periods.map((p) => at(series, p)), yoy: change(perYear), qoq: change(1) };
}

function quarterBefore(label: string, steps: number): string {
	const order = Number(label.slice(0, 2)) * 4 + Number(label.slice(3)) - 1 - steps;
	return `${String(Math.floor(order / 4)).padStart(2, '0')}Q${(order % 4) + 1}`;
}

export function quarterWindow(tfQ: TerminalFinance, want = 8): QWindow | null {
	return windowOf(tfQ.periods, want, quarterBefore, 4);
}

// 연간 윈도 · QWindow 와 동형 인터페이스(분기/연간 단일 코드경로). YoY 는 1년 전과 비교한다.
export function annualWindow(tfA: TerminalFinance, want = 6): QWindow | null {
	return windowOf(tfA.periods.map(pYear), want, (label, steps) => String(Number(label) - steps), 1);
}
