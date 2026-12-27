import { describe, expect, it } from 'vitest';
import { companyHrefs, companyScreens, readCondition } from './companyScreens';

const read = (href: string) => readCondition(new URL(href, 'https://example.com').searchParams);

describe('회사 화면 주소', () => {
	const condition = { period: '2026Q1', vs: ['000660', '066570'] };

	it('모든 화면의 주소에서 같은 기간과 비교 회사를 복원한다', () => {
		for (const href of Object.values(companyHrefs('/dartlab', '021240', condition))) {
			expect(read(href)).toEqual(condition);
		}
	});

	it('비교 화면의 첫 회사는 기준 회사이고 비교 회사에서 제외한다', () => {
		expect(companyHrefs('', '021240', { period: '', vs: ['021240', '000660'] }).compare).toBe('/compare?codes=021240,000660');
	});

	it('조건이 없으면 회사만 주소에 표시한다', () => {
		const hrefs = companyHrefs('', '021240', { period: '', vs: [] });
		expect(hrefs.viewer).toBe('/viewer/company/021240');
		expect(hrefs.terminal).toBe('/terminal?sym=021240');
	});

	it('기업 페이지나 산업지도 자료가 없는 회사와 미국 회사에는 열 수 없는 화면을 제외한다', () => {
		const keys = (code: string, has: { overview: boolean; map?: boolean }) => companyScreens('', code, condition, has).map((screen) => screen.key);
		expect(keys('021240', { overview: false })).toEqual(['viewer', 'terminal', 'report', 'map', 'compare']);
		expect(keys('021240', { overview: true, map: false })).toEqual(['overview', 'viewer', 'terminal', 'report']);
		expect(keys('AAPL', { overview: true })).toEqual(['overview', 'viewer', 'terminal', 'report']);
	});
});
