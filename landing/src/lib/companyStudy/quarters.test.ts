import { describe, expect, it } from 'vitest';
import { figures } from './quarters';
import { quarterCodes, quarterStudy } from './quarters.server';
import questions from './questions.json';

describe('분기별 분석 자료', () => {
	it('질문이 정한 그래프는 정해진 종류만 사용합니다', () => {
		// dates(연표)는 사건의 날짜를 묻는 질문의 그래프이며 분기별 화면에서는 사용하지 않습니다.
		for (const { figure } of questions) if (figure) expect([...figures, 'dates']).toContain(figure);
	});
	it.each(quarterCodes)('%s의 모든 분기에 그래프의 값, 답, 공시 원문, 출처가 있습니다', (code) => {
		const { quarters, rows, open } = quarterStudy(code)!;
		const periods = quarters.map(({ period }) => period);
		expect(periods).toEqual([...periods].sort().reverse());
		for (const row of rows) {
			expect(figures).toContain(row.figure);
			expect(row.cells).toHaveLength(periods.length);
			row.cells.forEach(({ items, answer, brief, text, origin, sources }, i) => {
				expect(items.length).toBeGreaterThan(0);
				for (const line of [answer, brief]) expect(line).toMatch(/니다\.$/);
				expect(origin.trim()).not.toBe('');
				for (const part of [text, origin]) {
					expect(part.split('⟦')).toHaveLength(part.split('⟧').length);
					expect(part.split('⟨')).toHaveLength(part.split('⟩').length);
				}
				// 모든 출처는 그 분기 보고서의 해당 항목으로 이동합니다.
				expect(sources.length).toBeGreaterThan(0);
				for (const title of sources) {
					const url = new URL(quarters[i].links[title]);
					expect(url.origin + url.pathname).toBe('https://dart.fss.or.kr/report/viewer.do');
					expect(url.searchParams.get('rcpNo')).toBe(quarters[i].receipt);
				}
				if (row.figure === 'share') expect(Math.abs(items.reduce((sum, [, amount]) => sum + amount, 0) - 100)).toBeLessThan(0.25);
			});
		}
		// 답이 되는 값이 보고서에 없는 질문에는 그래프를 지정하지 않습니다.
		for (const { figure, reason } of open) {
			expect(figure).toBeUndefined();
			expect(reason).toMatch(/없/);
		}
	});
});
