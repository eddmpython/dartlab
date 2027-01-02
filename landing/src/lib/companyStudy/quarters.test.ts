import { describe, expect, it } from 'vitest';
import { draw, type Drawing } from './figures';
import { amount, duel, figures, gauges, keep, leaders, opening, quarterName, show, versus, type StudyCompany } from './quarters';
import { quarterCodes, quarterStudy } from './quarters.server';
import questions from './questions.json';

const firms: StudyCompany[] = [{ code: '021240', name: '코웨이' }, { code: '284740', name: '쿠쿠홈시스' }].map((one) => ({ ...one, study: quarterStudy(one.code)! }));
const [one, two] = firms.map(({ study }) => study);
/** 두 회사가 모두 답한 질문입니다. */
const shared = one.rows.flatMap((row) => { const other = two.rows.find(({ id }) => id === row.id); return other ? [[row, other]] : []; });

describe('분기별 분석 자료', () => {
	it('질문이 정한 그래프는 정해진 종류만 사용합니다', () => {
		for (const { figure } of questions) if (figure) expect(figures).toContain(figure);
	});
	it('수치와 기간을 읽기 쉬운 단위로 표시합니다', () => {
		expect([show(14261, '억'), show(20000, '억'), show(-1611, '억'), show(25.1, '%', 2)]).toEqual(['1조 4,261억', '2조', '−1,611억', '25.10%']);
		expect([amount(2898, { unit: '억' }), amount(0, { unit: '%', digits: 1 }), amount(0, { unit: '만 주' })]).toEqual(['2,898억 원', '0.0%', '0주']);
		expect([quarterName('2026Q3'), quarterName('2026Q3', true)]).toEqual(['3분기', '1~9월']);
		expect(keep('눈금이 다릅니다(억 원).')).toBe('눈금이 다릅니다(억\u00a0원).');
	});
	it('첫 화면은 결론 한 문장과 이유, 같은 다섯 수치로 설명합니다', () => {
		const span = (at: number) => ({ from: at - 4, at, when: '1년 전' });
		expect(opening(firms[0], span(10), one.quarters[0])).toEqual({ title: '1년 전보다 매출은 13.7% 늘었지만 순이익은 36.6% 줄었습니다.', reasons: ['순이익은 환율 변동에 따른 외화환산 손실 927억 원의 영향으로 줄었습니다.', '매출로 기록했지만 아직 받지 못한 렌탈 대금(금융리스채권)이 2,604억 원 늘어 영업활동에서 현금 1,611억 원이 나갔습니다.'] });
		// 보고서에서 확인한 원인이 없는 분기에는 재무제표로 설명합니다. 재무제표 전체를 받지 못했고 영업이익으로 설명할 수 없으면 결론만 표시합니다.
		expect(opening(firms[0], span(8))).toEqual({ title: '1년 전보다 매출은 13.2%, 순이익은 31.1% 늘었습니다.', reasons: ['매출이 늘어 영업이익이 2,112억 원에서 2,509억 원으로 늘었습니다.', '순이익은 최근 9개 분기 가운데 가장 많습니다.'] });
		expect(opening(firms[0], span(7))).toEqual({ title: '1년 전보다 매출은 13.3%, 순이익은 41.4% 늘었습니다.', reasons: [] });
		const { title, reasons } = leaders(firms, span(10), firms.map(({ study }) => study.quarters[0].cause));
		expect([title, ...reasons].map((text) => text.replaceAll('\u00a0', ' '))).toEqual(['영업이익률은 코웨이, 차입금 대비 현금은 쿠쿠홈시스가 높습니다.', '1년 전보다 매출은 코웨이가 13.7% 늘고 쿠쿠홈시스가 0.6% 줄었습니다.', '순이익은 코웨이가 36.6%, 쿠쿠홈시스가 35.6% 줄었습니다. 두 회사 모두 환율 변동에 따른 외화환산 손실의 영향입니다.']);
		// 한 회사가 두 수치에서 모두 앞서면 회사 이름을 반복하지 않습니다. 쿠쿠홈시스의 2025년 4분기는 1년 전 금액과 회계 기준이 달라 두 회사를 모두 3분기와 비교합니다.
		expect(two.quarters.map(({ against }) => against)).toEqual([undefined, undefined, undefined, '2025Q3', undefined]);
		expect(leaders(firms, { from: 6, at: 7, when: '2025년 3분기' }).title).toBe('쿠쿠홈시스가 영업이익률과 차입금 대비 현금이 모두 높습니다.');
		expect([one, two].map((study) => gauges(study, true).map(({ values }) => values[10]))).toEqual([[14261, 18.3, 7.8, -11.3, 18], [2898, 15.6, 7.3, -10.1, 261]]);
		for (const study of [one, two]) for (const relative of [false, true]) for (const { values } of gauges(study, relative)) expect(values.slice(4).every(Number.isFinite)).toBe(true);
	});
	it('두 회사를 질문마다 한 문장과 그래프 하나로 비교합니다', () => {
		expect(Object.fromEntries(shared.map((rows) => [rows[0].id, versus(rows, firms, 10).replaceAll('\u00a0', ' ')]))).toEqual({
			'4': '금융리스 비중은 쿠쿠홈시스(61.9%)가 코웨이(51.0%)보다 높습니다.',
			'54': '다른 사업 비중은 코웨이(3.6%)가 쿠쿠홈시스(0.0%)보다 높습니다.',
			'21': '매출 대비 영업활동 현금흐름은 두 회사 모두 마이너스이며 코웨이(−11.3%)가 쿠쿠홈시스(−10.1%)보다 낮습니다.',
			'6': '네 법인 매출의 말레이시아 비중은 쿠쿠홈시스(88%)가 코웨이(73%)보다 높습니다.',
			'24': '1년 전보다 정수기 판매 단가는 코웨이가 1.7%, 쿠쿠홈시스가 8.9% 올랐습니다.',
			'55': '영업이익률은 코웨이(18.3%)가 쿠쿠홈시스(15.6%)보다 높습니다.',
			'31': '매출 대비 운전자본 변동에 따른 현금 유출은 코웨이(25.8%)가 쿠쿠홈시스(18.1%)보다 높습니다.',
			'25': '코웨이는 현금만으로 부족하고 쿠쿠홈시스는 모두 갚을 수 있습니다.',
			'50': '두 회사 모두 발표한 약속을 이행했습니다.',
			K6: '2024년부터 소각한 자기주식은 코웨이(303만 주)가 쿠쿠홈시스(0주)보다 많습니다.',
			K1: '최대주주와 특수관계인 지분율은 쿠쿠홈시스(70.09%)가 코웨이(27.68%)보다 높습니다.'
		});
		// 비교하는 모든 분기에 두 회사의 값이 있고, 약속은 모두 이행한 기록이 있습니다.
		for (const rows of shared) {
			const { series, lanes } = duel(rows, firms);
			if (rows[0].key) for (const { values } of series!) expect(values.slice(-one.quarters.length).every(Number.isFinite)).toBe(true);
			else for (const { events } of lanes!) expect(events.some(([, kind]) => kind === 'kept')).toBe(true);
		}
	});
	it.each(quarterCodes)('%s의 모든 분기에 답, 공시 원문, 출처가 있습니다', (code) => {
		const { axis, quarters, rows, open } = quarterStudy(code)!;
		const periods = quarters.map(({ period }) => period);
		expect(axis).toEqual([...axis].sort());
		// 답이 있는 분기는 시간축의 마지막 분기들입니다.
		expect(periods).toEqual(axis.slice(-periods.length).reverse());
		for (const row of rows) {
			expect(row.cells).toHaveLength(periods.length);
			row.cells.forEach(({ see, answer, last, text, more, origin, sources }, i) => {
				expect(Boolean(last)).toBe(answer.includes('1년 전보다'));
				for (const line of [see ?? row.see, answer, last, text, more, row.guide, row.note]) if (line) expect(line).toMatch(/니다(\([^)]+\))?\.$/);
				expect(origin.length).toBeGreaterThan(0);
				// 공시 원문의 단위는 제목에 한 번만 표시합니다.
				expect(new Set(origin.flatMap((part) => (typeof part === 'string' ? [] : [part.unit]))).size).toBeLessThanOrEqual(1);
				for (const part of origin) {
					if (typeof part !== 'string') { for (const [when, value] of part.at) expect([when, value].every(Boolean) && /\d$/.test(value)).toBe(true); continue; }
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
		// 보고서에 값이 없는 질문은 답하지 않고 이유를 표시합니다.
		for (const { id, reason } of open) {
			expect(rows.some((row) => row.id === id)).toBe(false);
			expect(reason).toMatch(/없습니다\.$/);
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
	/** 그래프의 모든 요소가 영역 안에 있는지 확인합니다. 보고서 제출 후 예정된 사건은 최신 분기의 오른쪽 한 분기까지 표시합니다. */
	const inside = ({ fills, lines, bars, dots, labels, rules }: Drawing, axis: string[]) => {
		const numbers = [...fills, ...lines].flatMap(({ d }) => d.match(/-?[\d.]+/g)!.map(Number));
		const values = [...numbers, ...dots.flatMap(({ x, y }) => [x, y]), ...labels.flatMap(({ x, y }) => [x, y]), ...bars.flatMap(({ x, y, w, h }) => [x, y, x + w, y + h]), ...rules];
		expect(values.filter((value) => !(value >= -0.01 && value <= 100 + 100 / axis.length))).toEqual([]);
	};
	it.each(quarterCodes)('%s의 모든 그래프는 비교하는 분기를 그래프 영역 안에 표시합니다', (code) => {
		const { axis, rows } = quarterStudy(code)!;
		for (const row of rows) for (const cell of row.cells) for (const at of axis.keys()) for (const from of [undefined, 0, Math.max(0, at - 1), Math.max(0, at - 4)]) inside(draw(row, cell, axis, at, from), axis);
	});
	it('두 회사를 비교하는 그래프도 그래프 영역 안에 표시합니다', () => {
		for (const rows of shared) for (const at of one.axis.keys()) inside(draw(duel(rows, firms), rows[0].cells[0], one.axis, at), one.axis);
	});
});
