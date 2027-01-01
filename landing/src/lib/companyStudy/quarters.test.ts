import { describe, expect, it } from 'vitest';
import { quarterCodes, quarterStudy } from './quarters.server';
import questions from './questions.json';

const titles = new Map(questions.map(({ id, title }) => [id, title]));

describe('분기별 분석 자료', () => {
	it.each(quarterCodes)('%s의 질문과 분기 순서가 일치합니다', (code) => {
		const { study, links } = quarterStudy(code)!;
		const periods = study.quarters.map(({ period }) => period);
		expect(periods).toEqual([...periods].sort().reverse());
		for (const row of [...study.rows, study.next]) expect(row.title).toBe(titles.get(row.id));
		for (const row of study.rows) {
			expect(row.values).toHaveLength(periods.length);
			expect(row.cells).toHaveLength(periods.length);
			// 강조 표시는 쌍을 이루고, 최신 분기에는 달라진 부분이 한 개 이상 있습니다.
			for (const [text, sources] of row.cells) {
				expect(text.split('⟦')).toHaveLength(text.split('⟧').length);
				expect(sources.length).toBeGreaterThan(0);
			}
			expect(row.cells[0][0]).toContain('⟦');
		}
		const latest = study.quarters[0].receipt;
		for (const url of Object.values(links)) expect(new URL(url).searchParams.get('rcpNo')).toBe(latest);
	});
	it('분기 매출의 구성 합계가 손익계산서의 매출과 일치합니다', () => {
		const { study } = quarterStudy('021240')!;
		const mix = study.rows.find(({ id }) => id === '4')!.values as number[][];
		const sales = study.rows.find(({ id }) => id === '55')!.values as number[][];
		mix.forEach((values, i) => expect(Math.abs(values.reduce((a, b) => a + b, 0) - sales[i][0])).toBeLessThanOrEqual(1));
	});
});
