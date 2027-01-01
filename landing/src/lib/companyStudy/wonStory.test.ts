import { describe, expect, it } from 'vitest';
import { profiles } from './companies';
import { companyStudy } from './study.server';
import { balance, dotSizes, one, plain, wonStory } from './wonStory';

const study = companyStudy('021240')!;
const pick = (code: string, period = '2026Q3') => study.reports[code][period];

describe('매출 100원 비교', () => {
	it('공시 금액을 매출 100원당 금액으로 환산합니다', () => {
		const coway = balance(pick('021240'));
		expect([coway.profit, coway.due, coway.cash, coway.rest].map(one)).toEqual(['18.2', '21.0', '−5.1', '−2.3']);
		const cuckoo = balance(pick('284740'));
		expect([cuckoo.profit, cuckoo.due, cuckoo.cash, cuckoo.rest].map(one)).toEqual(['15.9', '11.6', '−2.5', '−6.8']);
	});
	it('모든 회사와 기간의 지역별 매출 합계가 연결 매출과 일치합니다', () => {
		for (const { code } of profiles) for (const period of study.periods) {
			const { regions = [], regionSource = '', stats, trade, flows } = pick(code, period);
			for (const index of [0, 1] as const) {
				const total = regions.reduce((sum, region) => sum + region[index + 1 as 1 | 2], 0);
				expect(Math.abs(total - stats.sales[index])).toBeLessThan(1000);
				// 영업·투자·재무활동의 합계와 현금 증감의 차이는 환율 효과이며 매출의 3% 이내입니다.
				const exchange = flows.change[index] - stats.cash[index] - flows.invest[index] - flows.finance[index];
				expect(Math.abs(exchange / stats.sales[index])).toBeLessThan(0.03);
			}
			for (const key of [regionSource, trade?.[2] ?? regionSource]) expect(study.sources[key][3]).toBe(code);
			expect(balance(pick(code, period)).due).toBeGreaterThan(0);
		}
	});
	it('점의 넓이 합계가 화면에 표시한 금액과 같습니다', () => {
		for (const value of [18.22, 21.01, -5.14, -0.11, 1]) {
			const area = dotSizes(value).reduce((sum, size) => sum + size ** 2, 0);
			expect(Math.abs(area - Math.abs(value))).toBeLessThan(0.05);
		}
		expect(dotSizes(0)).toEqual([]);
	});
	it('현금의 방향에 맞는 제목과 근거를 제시합니다', () => {
		const rental = wonStory(study, pick('021240'), pick('284740'));
		expect(rental.lead.title).toEqual(['100원을 팔아 18원을 남겼지만', '영업에서 현금 5원이 나갔습니다']);
		expect(rental.scenes.map((scene) => scene.answer)).toEqual([
			'재무활동으로 9.8원을 조달했습니다', '2024년 1~9월에는 8.7원이 들어왔습니다', '100원 중 41원이 해외 지역에서 발생했습니다'
		]);
		expect(rental.scenes[0].detail).toBe('쿠쿠홈시스의 보유 현금은 10.1원 감소했습니다.');
		expect(rental.width).toBe(28);
		const food = wonStory(study, pick('003230'), pick('004370'));
		expect(food.lead.title).toEqual(['100원을 팔아 24원을 남겼고', '영업에서 현금 22원이 들어왔습니다']);
		expect(food.scenes.map((scene) => scene.answer)[0]).toBe('투자에 8.7원을 사용하고 13.6원이 남았습니다');
		expect(food.scenes[1].detail).toBe('농심은 7.6원에서 11.0원으로 증가했습니다.');
		for (const { lead, scenes } of [rental, food]) {
			for (const key of [lead, ...scenes].flatMap((scene) => scene.sources)) expect(study.sources[key]).toBeDefined();
		}
		expect(plain(2.49)).toBe('2.5');
	});
	it('재작성된 영업이익과 영업손실을 구분해 안내합니다', () => {
		const before = wonStory(study, pick('284740', '2025Q3'));
		expect(before.lead.notes.at(-1)).toContain('1,288억 원으로 재작성');
		expect(wonStory(study, pick('021240', '2025Q3')).lead.notes).toHaveLength(1);
		const report = pick('021240');
		const loss = wonStory(study, { ...report, stats: { ...report.stats, op: [-report.stats.op[0], report.stats.op[1]] } });
		expect(loss.lead.title[0]).toBe('100원을 팔아 18원 손실을 기록했고');
	});
});
