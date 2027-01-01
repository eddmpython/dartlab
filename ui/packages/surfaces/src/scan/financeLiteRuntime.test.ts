// 스캔 화면의 연간 지표와 분기 계정이 터미널과 같은 기준인지 확인한다. 금액은 SK하이닉스 공시에서 가져왔다.
import { describe, expect, it } from 'vitest';
import type { FinanceCompany } from '../terminal/lib/types';
import { completedYears, FINANCE_COMPLETED_YEARS, FINANCE_LATEST_YEAR } from './financeAccounts';
import { buildCompanyFinancePeriods, buildFinanceRows } from './financeLiteRuntime';

const REPORTS = ['', '11013', '11012', '11014', '11011'];
const row = (bsns_year: string, q: number, sj_div: string, account_nm: string, thstrm_amount: number, thstrm_add_amount: number | null = null) => ({
	stockCode: '000660', bsns_year, reprt_nm: `${q}분기`, reprt_code: REPORTS[q], sj_div, fs_nm: '연결재무제표', account_id: '', account_nm, thstrm_amount, thstrm_add_amount
});

it('4월부터 직전 사업연도를 포함한다', () => {
	expect(completedYears(new Date(2027, 2, 31))).toEqual(['2022', '2023', '2024', '2025']);
	expect(completedYears(new Date(2027, 3, 1))).toEqual(['2023', '2024', '2025', '2026']);
});

describe('buildCompanyFinancePeriods', () => {
	it('연초부터의 누적으로 공시하는 현금흐름을 3개월 금액으로 바꾼다', () => {
		const periods = buildCompanyFinancePeriods([
			row('2026', 1, 'CF', '영업활동현금흐름', 26.33e12), row('2026', 2, 'CF', '영업활동현금흐름', 91.74e12), row('2026', 3, 'CF', '영업활동현금흐름', 145.63e12),
			row('2026', 3, 'CIS', '매출액', 104.62e12, 236.52e12), row('2026', 3, 'BS', '자본총계', 309.09e12)
		]);
		expect(periods.map((p) => Math.round(p.values.operating_cashflow / 1e10) / 100)).toEqual([26.33, 65.41, 53.89]);
		expect(periods[2].values).toMatchObject({ sales: 104.62e12, total_stockholders_equity: 309.09e12 });
	});

	it('직전 분기 누적이 없으면 누적이나 연간 금액을 분기 금액으로 표시하지 않는다', () => {
		const periods = buildCompanyFinancePeriods([row('2026', 3, 'CF', '영업활동현금흐름', 145.63e12), row('2025', 4, 'CIS', '매출액', 97.15e12)]);
		expect(periods.map((p) => p.values)).toEqual([{}, {}]);
	});

	it('3월에 결산하는 회사는 달력 1분기의 사업보고서에서 직전 분기 누적을 뺀다', () => {
		const filed = (year: string, calendar: number, report: string, amount: number, ytd: number | null) =>
			({ ...row(year, calendar, 'CIS', '매출액', amount, ytd), reprt_code: report });
		const periods = buildCompanyFinancePeriods([
			filed('2025', 4, '11014', 50, 180), filed('2026', 1, '11011', 240, null), filed('2026', 2, '11013', 80, 80)
		]);
		expect(periods.map((p) => [p.label, p.values.sales])).toEqual([['25.4Q', 50], ['26.1Q', 60], ['26.2Q', 80]]);
	});
});

const at = (v: number) => FINANCE_COMPLETED_YEARS.map((_, n) => (n === 3 ? v : null));

it('결산월이 다른 회사의 연간 금액은 회사 안에 기록된 연도로 읽는다', () => {
	// 신영증권은 2026년 3월에 끝난 해의 사업보고서까지 공시해 마지막 연도가 다른 회사보다 하나 늦다.
	const next = String(Number(FINANCE_LATEST_YEAR) + 1);
	const sales = [null, null, 2.46638, 3.17137];
	const company = {
		years: [...FINANCE_COMPLETED_YEARS.slice(1), next], is: { sales, op: at(0), net: at(0), opMargin: at(0) },
		bs: { totals: { totalAsset: at(0), totalLiab: at(0), totalEquity: at(0), currAsset: at(0), currLiab: at(0) } }, ratios: { roe: at(0), debtRatio: at(0) }
	} as unknown as FinanceCompany;
	const [row] = buildFinanceRows([], { years: [...FINANCE_COMPLETED_YEARS], companies: { '001720': company } });
	expect(row![`fin_sales_${FINANCE_LATEST_YEAR}`]).toBe(2_466_380_000_000);
});

it('연간 매출, 이익, 자본, ROE는 터미널의 연간 표를 따르고 나머지 계정은 사업보고서에서 읽는다', () => {
	const company = {
		is: { sales: at(97.1467), op: at(47.2063), net: at(42.9479), opMargin: at(48.6) },
		bs: { totals: { totalAsset: at(0), totalLiab: at(0), totalEquity: at(120.5), currAsset: at(60), currLiab: at(40) } },
		ratios: { roe: at(35.6), debtRatio: at(45.9) }
	} as unknown as FinanceCompany;
	const [hynix] = buildFinanceRows(
		[row(FINANCE_LATEST_YEAR, 4, 'CIS', '매출원가', 38.1e12), row(FINANCE_LATEST_YEAR, 4, 'CIS', '당기순이익', 1)],
		{ years: [...FINANCE_COMPLETED_YEARS], companies: { '000660': company } }
	);
	expect(hynix).toMatchObject({
		[`fin_sales_${FINANCE_LATEST_YEAR}`]: 97_146_700_000_000,
		[`fin_cost_of_sales_${FINANCE_LATEST_YEAR}`]: 38.1e12,
		[`fin_net_income_${FINANCE_LATEST_YEAR}`]: 42_947_900_000_000,
		[`fin_ratio_roe_${FINANCE_LATEST_YEAR}`]: 35.6,
		[`fin_ratio_current_ratio_${FINANCE_LATEST_YEAR}`]: 150
	});
});
