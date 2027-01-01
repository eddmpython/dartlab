import { describe, expect, it } from 'vitest';
import { draw } from './figures';
import { figures, show } from './quarters';
import { quarterCodes, quarterStudy } from './quarters.server';
import questions from './questions.json';

describe('분기별 분석 자료', () => {
	it('질문이 정한 그래프는 정해진 종류만 사용합니다', () => {
		for (const { figure } of questions) if (figure) expect(figures).toContain(figure);
	});
	it('금액은 1조 이상이면 조와 억으로 표시합니다', () => {
		expect([show(14261, '억'), show(20000, '억'), show(-1611, '억'), show(25.1, '%', 2)]).toEqual(['1조 4,261억', '2조', '−1,611억', '25.10%']);
	});
	it.each(quarterCodes)('%s의 모든 분기에 답, 공시 원문, 출처가 있습니다', (code) => {
		const { axis, quarters, rows, open } = quarterStudy(code)!;
		const periods = quarters.map(({ period }) => period);
		expect(axis).toEqual([...axis].sort());
		// 답이 있는 분기는 시간축의 마지막 분기들입니다.
		expect(periods).toEqual(axis.slice(-periods.length).reverse());
		for (const row of rows) {
			expect(row.cells).toHaveLength(periods.length);
			row.cells.forEach(({ see, answer, brief, text, origin, sources }, i) => {
				for (const line of [see ?? row.see, answer, brief, row.note]) expect(line).toMatch(/니다(\([^)]+\))?\.$/);
				expect(origin.trim()).not.toBe('');
				for (const part of [text, origin]) {
					expect(part.split('⟦')).toHaveLength(part.split('⟧').length);
					expect(part.split('⟨')).toHaveLength(part.split('⟩').length);
				}
				// 모든 출처는 그 분기 보고서의 해당 항목으로 이동합니다. 다른 보고서이면 이름에 보고서를 표시합니다.
				expect(sources.length).toBeGreaterThan(0);
				for (const title of sources) {
					const url = new URL(quarters[i].links[title]);
					expect(url.origin + url.pathname).toBe('https://dart.fss.or.kr/report/viewer.do');
					expect(url.searchParams.get('rcpNo') === quarters[i].receipt).toBe(!/, \d{4}년 (\d분기 |사업)보고서$/.test(title));
				}
			});
		}
		// 답이 되는 값이 보고서에 없는 질문에는 그래프를 지정하지 않습니다.
		for (const { figure, reason } of open) {
			expect(figure).toBeUndefined();
			expect(reason).toMatch(/없/);
		}
	});
	it.each(quarterCodes)('%s의 그래프가 표시하는 값은 합계와 답에 일치합니다', (code) => {
		const { axis, rows } = quarterStudy(code)!;
		for (const row of rows) {
			for (const { values } of row.series ?? []) expect(values).toHaveLength(axis.length);
			const sum = (i: number) => row.series!.reduce((total, { values }) => total + values[i], 0);
			if (row.figure === 'area') axis.forEach((_, i) => expect(Math.abs(sum(i) - 100)).toBeLessThan(0.25));
			if (row.figure === 'climb') {
				const level = axis.reduce((total, _, i) => total + sum(i), row.start!);
				expect(row.cells[0].answer).toContain(show(level, '', row.digits));
			}
			if (row.figure === 'waterfall') for (const { items, answer } of row.cells) {
				const total = items!.at(-1)![1];
				expect(Math.abs(items!.slice(0, -1).reduce((value, [, amount]) => value + amount, 0) - total)).toBeLessThanOrEqual(items!.length / 2);
				expect(answer).toContain(show(Math.abs(total)));
			}
		}
	});
	it.each(quarterCodes)('%s의 모든 그래프는 그래프 영역 안에 있습니다', (code) => {
		const { axis, rows } = quarterStudy(code)!;
		// 보고서 제출 후 예정된 사건은 최신 분기의 오른쪽 한 분기까지 표시합니다.
		const right = 100 + 100 / axis.length;
		for (const row of rows) for (const cell of row.cells) for (const at of axis.keys()) {
			const { fills, lines, bars, dots, labels, rules } = draw(row, cell, axis, at);
			const numbers = [...fills, ...lines].flatMap(({ d }) => d.match(/-?[\d.]+/g)!.map(Number));
			for (const value of [...numbers, ...dots.flatMap(({ x, y }) => [x, y]), ...labels.flatMap(({ x, y }) => [x, y]), ...bars.flatMap(({ x, y, w, h }) => [x, y, x + w, y + h]), ...rules]) {
				expect(value).toBeGreaterThanOrEqual(0);
				expect(value).toBeLessThanOrEqual(right);
			}
		}
	});
});
