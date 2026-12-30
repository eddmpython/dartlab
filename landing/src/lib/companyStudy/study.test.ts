import { describe, expect, it } from 'vitest';
import { companyMatches, profiles } from './companies';
import { companyStudy } from './study.server';
import { marginGap, matchQuestion, ownership, selection, states, yearOf } from './study';

const study = companyStudy('021240')!;
const selected = selection(study, { period: '2026Q3', vs: ['284740'] });
const a = selected.report!;
const b = selected.peer!;

describe('기업 한눈에', () => {
	it('대조한 공시만 회사와 기간별로 표시합니다', () => {
		expect(companyStudy('005930')).toBeNull();
		expect(selection(study, { period: '2026Q2', vs: [] }).report).toBeUndefined();
		expect(selection(study, { period: '2026Q3', vs: ['005930'] }).peer).toBeUndefined();
		expect(selection(study, { period: '', vs: ['021240'] }).peer).toBeUndefined();
		expect(selection(study, { period: '2025Q3', vs: ['284740'] }).peer?.id).toBe('20251114000210');
	});
	it('모든 질문에서 인용한 보고서의 접수번호와 회사, 기간을 확인합니다', () => {
		const ids = study.questions.map((q) => q.id);
		expect(new Set(ids).size).toBe(65);
		for (const { code } of profiles) {
			for (const period of study.periods) {
				const report = study.reports[code][period];
				expect(Object.keys(report.answers).sort()).toEqual([...ids].sort());
				for (const [state, text, refs] of Object.values(report.answers)) {
					expect(Object.hasOwn(states, state)).toBe(true);
					expect(text.trim()).not.toBe('');
					if (state === 'fact') expect(refs.length).toBeGreaterThan(0);
					for (const ref of refs) {
						const [receipt, , href, owner] = study.sources[ref];
						const url = new URL(href);
						expect(url.origin).toBe('https://dart.fss.or.kr');
						expect(url.searchParams.get('rcpNo')).toBe(receipt);
						expect(study.reports[owner][receipt.slice(0, 4) + 'Q3'].id).toBe(receipt);
						expect(Number(receipt.slice(0, 4))).toBeLessThanOrEqual(yearOf(report));
					}
				}
				for (const part of ['intro', 'isheet', 'sale', 'mix', 'cf']) {
					expect(study.sources[report.id + '/' + part][3]).toBe(code);
				}
			}
		}
	});
	it('같은 보고서의 재작성 금액으로 영업이익률 격차를 계산합니다', () => {
		expect(b.stats.op[1]).not.toBe(study.reports[b.code]['2025Q3'].stats.op[0]);
		const { current, previous } = marginGap(a, b);
		expect(previous).toBeCloseTo(3.86);
		expect(current).toBeCloseTo(2.29);
	});
	it('최대주주 보유 수량과 소각 효과를 구분합니다', () => {
		if (!a.charts || !('held' in a.charts)) throw new Error('지분율 대조 자료가 필요합니다.');
		const values = ownership(a.charts.held, a.charts.total);
		expect(values.holding).toBeCloseTo(1.32);
		expect(values.cancellation).toBeCloseTo(0.44);
		expect(values.last).toBeCloseTo(27.50);
	});
	it('제품·질문 검색과 회사별 저장 조건을 구분합니다', () => {
		expect(companyMatches([], '정수기', 6).map((r) => r.corpName)).toEqual(['코웨이', '쿠쿠홈시스']);
		expect(companyMatches([], '불닭', 6)[0].stockCode).toBe('003230');
		const matching = (word: string, state = '') => study.questions
			.filter((q) => matchQuestion(q, [a, b], word, state, ['15'])).map((q) => q.id);
		expect(matching('15번')).toEqual(['15']);
		expect(matching('k1')).toEqual(['K1']);
		expect(matching('자기주식')).toContain('K6');
		expect(matching('', 'pinned')).toEqual(['15']);
		expect(matching('', 'self')).toEqual(['1', '2', '3']);
	});
});
