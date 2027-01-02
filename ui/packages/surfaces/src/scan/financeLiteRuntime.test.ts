// 스캔 화면의 연간 지표가 터미널과 같은 기준인지 확인한다. 금액은 SK하이닉스 공시에서 가져왔다.
import { expect, it } from 'vitest';
import type { FinanceCompany } from '../terminal/lib/types';
import { completedYears, FINANCE_COMPLETED_YEARS, FINANCE_LATEST_YEAR } from './financeAccounts';
import { buildFinanceRows } from './financeLiteRuntime';

const REPORTS = ['', '11013', '11012', '11014', '11011'];
const row = (bsns_year: string, q: number, sj_div: string, account_nm: string, thstrm_amount: number) => ({
	stockCode: '000660', bsns_year, reprt_nm: `${q}분기`, reprt_code: REPORTS[q], sj_div, fs_nm: '연결재무제표', account_id: '', account_nm, thstrm_amount
});

it('4월부터 직전 사업연도를 포함한다', () => {
	expect(completedYears(new Date(2027, 2, 31))).toEqual(['2022', '2023', '2024', '2025']);
	expect(completedYears(new Date(2027, 3, 1))).toEqual(['2023', '2024', '2025', '2026']);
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

it('최신 보고서가 별도재무제표이면 별도 금액을 읽고, 전년이 적자이면 적자의 크기에 대비한 증감률을 표시한다', () => {
	const separate = (r: ReturnType<typeof row>) => ({ ...r, fs_nm: '재무제표' });
	const op = [null, null, -2, -1]; // 적자가 절반으로 줄었다
	const company = {
		is: { sales: at(0), op, net: at(0), opMargin: at(0) },
		bs: { totals: { totalAsset: at(0), totalLiab: at(0), totalEquity: at(0), currAsset: at(0), currLiab: at(0) } }, ratios: { roe: at(0), debtRatio: at(0) }
	} as unknown as FinanceCompany;
	const next = String(Number(FINANCE_LATEST_YEAR) + 1);
	const annual = [row(FINANCE_LATEST_YEAR, 4, 'IS', '매출원가', 30), separate(row(FINANCE_LATEST_YEAR, 4, 'IS', '매출원가', 20))];
	const build = (latest: ReturnType<typeof row>) => buildFinanceRows([...annual, latest], { years: [...FINANCE_COMPLETED_YEARS], companies: { '000660': company } })[0]!;
	expect(build(separate(row(next, 3, 'BS', '자산총계', 1)))).toMatchObject({ [`fin_cost_of_sales_${FINANCE_LATEST_YEAR}`]: 20, fin_growth_operating_profit_yoy_latest: 50 });
	expect(build(row(next, 3, 'BS', '자산총계', 1))).toMatchObject({ [`fin_cost_of_sales_${FINANCE_LATEST_YEAR}`]: 30 });
});
