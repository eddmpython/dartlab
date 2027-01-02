import { describe, expect, it } from 'vitest';
import { companyHrefs, companyScreens, comparisonHref, readCondition, requestedCompany } from './companyScreens';

const read = (href: string) => readCondition(new URL(href, 'https://example.com').searchParams);

describe('회사 화면 주소', () => {
	const condition = { period: '2026Q1', vs: ['000660', '066570'] };

	it('모든 화면의 주소에서 같은 기간과 비교 회사를 복원한다', () => {
		for (const href of Object.values(companyHrefs('/dartlab', '021240', condition))) {
			expect(read(href)).toEqual(condition);
		}
	});

	it('지도 비교 트레이에서 선택한 순서와 기간을 기업 비교와 지도에 다시 전달한다', () => {
		const map = read('/dartlab/map?focus=005930&period=2026Q1&vs=000660');
		const compare = comparisonHref('/dartlab', ['005930', '000660'], map.period);
		expect(compare).toBe('/dartlab/compare?codes=005930,000660&period=2026Q1');
		expect(companyHrefs('/dartlab', '005930', read(compare)).map).toBe('/dartlab/map?focus=005930&period=2026Q1&vs=000660');
		expect(comparisonHref('', ['000660', '005930'], '')).toBe('/compare?codes=000660,005930');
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
		expect(keys('0155E0', { overview: false })).toEqual(['viewer', 'terminal', 'report', 'map', 'compare']);
		expect(keys('AAPL', { overview: true })).toEqual(['overview', 'viewer', 'terminal', 'report']);
	});

	it('우선주를 요청하면 보통주 화면을 열고 두 종목을 모두 안내한다', () => {
		const companies = [{ code: '005930', name: '삼성전자' }];
		const preferred = requestedCompany('005935', companies);
		expect(preferred.code).toBe('005930');
		expect(preferred.notice).toContain('005935');
		expect(preferred.notice).toContain('삼성전자(005930)');
		for (const [requested, code] of [['005930', '005930'], ['330590', '330590'], ['999999', '999999'], ['aapl', 'AAPL']]) {
			expect(requestedCompany(requested, companies)).toEqual({ code, notice: '' });
		}
	});
});
