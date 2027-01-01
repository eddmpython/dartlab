import type { MetricDef } from './types';
import { fmtPct } from '@dartlab/ui-format/pct';

export type FinanceMetricGroup =
	| 'financeIncome'
	| 'financeBalance'
	| 'financeCashflow'
	| 'financeRatio'
	| 'financeGrowth';

export interface FinanceAccountSpec {
	id: string;
	label: string;
	group: Exclude<FinanceMetricGroup, 'financeRatio' | 'financeGrowth'>;
	statement: 'IS' | 'BS' | 'CF';
	higherBetter?: boolean;
	ids: readonly string[];
	names: readonly string[];
}

/** 사업보고서가 모두 제출된 최근 4개 사업연도. 12월 결산 법인의 제출 기한이 3월 31일이므로 4월부터 직전 연도를 포함한다. */
export function completedYears(today: Date): string[] {
	const last = today.getFullYear() - (today.getMonth() >= 3 ? 1 : 2);
	return [3, 2, 1, 0].map((back) => String(last - back));
}

export const FINANCE_COMPLETED_YEARS: readonly string[] = completedYears(new Date());
export const FINANCE_LATEST_YEAR = FINANCE_COMPLETED_YEARS[FINANCE_COMPLETED_YEARS.length - 1]!;

export const FINANCE_ACCOUNTS: readonly FinanceAccountSpec[] = [
	{
		id: 'sales',
		label: '매출액',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: true,
		ids: ['ifrs-full_Revenue', 'dart_OperatingRevenue'],
		names: ['매출액', '수익(매출액)', '영업수익']
	},
	{
		id: 'cost_of_sales',
		label: '매출원가',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: false,
		ids: ['ifrs-full_CostOfSales'],
		names: ['매출원가']
	},
	{
		id: 'gross_profit',
		label: '매출총이익',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: true,
		ids: ['ifrs-full_GrossProfit'],
		names: ['매출총이익']
	},
	{
		id: 'operating_expenses',
		label: '영업비용',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: false,
		ids: [
			'ifrs-full_OperatingExpense',
			'dart_OperatingExpenses',
			'dart_TotalSellingGeneralAdministrativeExpenses'
		],
		names: ['영업비용', '판매비와관리비', '판매비 및 관리비']
	},
	{
		id: 'operating_profit',
		label: '영업이익',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: true,
		ids: ['dart_OperatingIncomeLoss', 'ifrs-full_ProfitLossFromOperatingActivities'],
		names: ['영업이익', '영업이익(손실)', '영업손익']
	},
	{
		id: 'finance_income',
		label: '금융수익',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: true,
		ids: ['ifrs-full_FinanceIncome', 'ifrs-full_RevenueFromInterest', 'dart_InterestIncomeFinanceIncome'],
		names: ['금융수익', '이자수익']
	},
	{
		id: 'finance_costs',
		label: '금융비용',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: false,
		ids: ['ifrs-full_FinanceCosts', 'ifrs-full_InterestExpense', 'dart_InterestExpenseFinanceExpense'],
		names: ['금융비용', '금융원가', '이자비용']
	},
	{
		id: 'profit_before_tax',
		label: '법인세전순이익',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: true,
		ids: ['ifrs-full_ProfitLossBeforeTax'],
		names: ['법인세차감전순이익', '법인세비용차감전순이익']
	},
	{
		id: 'income_tax_expense',
		label: '법인세비용',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: false,
		ids: ['ifrs-full_IncomeTaxExpenseContinuingOperations'],
		names: ['법인세비용']
	},
	{
		id: 'net_income',
		label: '당기순이익',
		group: 'financeIncome',
		statement: 'IS',
		higherBetter: true,
		ids: ['ifrs-full_ProfitLoss'],
		names: ['당기순이익', '당기순이익(손실)']
	},
	{
		id: 'cash_and_cash_equivalents',
		label: '현금및현금성자산',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_CashAndCashEquivalents'],
		names: ['현금및현금성자산']
	},
	{
		id: 'current_assets',
		label: '유동자산',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_CurrentAssets'],
		names: ['유동자산']
	},
	{
		id: 'inventories',
		label: '재고자산',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: false,
		ids: ['ifrs-full_Inventories', 'ifrs-full_InventoriesTotal'],
		names: ['재고자산']
	},
	{
		id: 'trade_receivables',
		label: '매출채권',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: false,
		ids: ['ifrs-full_TradeAndOtherCurrentReceivables', 'dart_ShortTermTradeReceivable'],
		names: ['매출채권', '매출채권및기타채권', '매출채권 및 기타채권']
	},
	{
		id: 'noncurrent_assets',
		label: '비유동자산',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_NoncurrentAssets'],
		names: ['비유동자산']
	},
	{
		id: 'property_plant_and_equipment',
		label: '유형자산',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_PropertyPlantAndEquipment'],
		names: ['유형자산']
	},
	{
		id: 'intangible_assets',
		label: '무형자산',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_IntangibleAssetsOtherThanGoodwill', 'ifrs-full_IntangibleAssetsAndGoodwill'],
		names: ['무형자산']
	},
	{
		id: 'current_liabilities',
		label: '유동부채',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: false,
		ids: ['ifrs-full_CurrentLiabilities'],
		names: ['유동부채']
	},
	{
		id: 'shortterm_borrowings',
		label: '단기차입금',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: false,
		ids: ['dart_ShortTermBorrowings', 'ifrs-full_ShorttermBorrowings'],
		names: ['단기차입금', '단기차입부채']
	},
	{
		id: 'trade_payables',
		label: '매입채무',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: false,
		ids: ['ifrs-full_TradeAndOtherCurrentPayables', 'dart_ShortTermTradePayables'],
		names: ['매입채무', '매입채무및기타채무', '매입채무 및 기타채무']
	},
	{
		id: 'noncurrent_liabilities',
		label: '비유동부채',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: false,
		ids: ['ifrs-full_NoncurrentLiabilities'],
		names: ['비유동부채']
	},
	{
		id: 'total_stockholders_equity',
		label: '자본총계',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_Equity'],
		names: ['자본총계']
	},
	{
		id: 'retained_earnings',
		label: '이익잉여금',
		group: 'financeBalance',
		statement: 'BS',
		higherBetter: true,
		ids: ['ifrs-full_RetainedEarnings'],
		names: ['이익잉여금']
	},
	{
		id: 'operating_cashflow',
		label: '영업활동현금흐름',
		group: 'financeCashflow',
		statement: 'CF',
		higherBetter: true,
		ids: ['ifrs-full_CashFlowsFromUsedInOperatingActivities'],
		names: ['영업활동현금흐름', '영업활동으로 인한 현금흐름']
	},
	{
		id: 'investing_cashflow',
		label: '투자활동현금흐름',
		group: 'financeCashflow',
		statement: 'CF',
		higherBetter: false,
		ids: ['ifrs-full_CashFlowsFromUsedInInvestingActivities'],
		names: ['투자활동현금흐름', '투자활동으로 인한 현금흐름']
	},
	{
		id: 'financing_cashflow',
		label: '재무활동현금흐름',
		group: 'financeCashflow',
		statement: 'CF',
		ids: ['ifrs-full_CashFlowsFromUsedInFinancingActivities'],
		names: ['재무활동현금흐름', '재무활동으로 인한 현금흐름']
	},
	{
		id: 'cash_and_cash_equivalents_at_the_end_of_year',
		label: '기말현금',
		group: 'financeCashflow',
		statement: 'CF',
		higherBetter: true,
		ids: ['ifrs-full_CashAndCashEquivalentsAtEndOfPeriodCf'],
		names: ['기말현금및현금성자산']
	},
	{
		id: 'cash_and_cash_equivalents_beginning',
		label: '기초현금',
		group: 'financeCashflow',
		statement: 'CF',
		higherBetter: true,
		ids: ['dart_CashAndCashEquivalentsAtBeginningOfPeriodCf', 'ifrs-full_CashAndCashEquivalentsAtBeginningOfPeriodCf'],
		names: ['기초현금및현금성자산']
	},
	{
		id: 'changes_in_operating_assets_and_liabilities',
		label: '영업자산부채변동',
		group: 'financeCashflow',
		statement: 'CF',
		ids: [
			'dart_AdjustmentsForChangesInOperatingAssetsAndLiabilities',
			'dart_AdjustmentsForAssetsLiabilitiesOfOperatingActivities'
		],
		names: ['영업자산부채변동', '영업자산부채의변동', '영업활동으로인한자산부채의변동']
	},
	{
		id: 'depreciation',
		label: '감가상각비',
		group: 'financeCashflow',
		statement: 'CF',
		higherBetter: false,
		ids: [
			'ifrs-full_AdjustmentsForDepreciationExpense',
			'dart_AdjustmentsForDepreciationExpense',
			'ifrs-full_AdjustmentsForDepreciationAndAmortisationExpense'
		],
		names: ['감가상각비']
	},
	{
		id: 'net_increase_decrease_in_cash_and_cash_equivalents',
		label: '현금순증감',
		group: 'financeCashflow',
		statement: 'CF',
		ids: [
			'ifrs-full_IncreaseDecreaseInCashAndCashEquivalents',
			'ifrs-full_IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges'
		],
		names: ['현금및현금성자산순증감', '현금및현금성자산의순증감', '현금및현금성자산의증감']
	}
] as const;

export function financeMetricKey(accountId: string, year: string): string {
	return `fin_${accountId}_${year}`;
}

export function financeRatioKey(ratioId: string, year: string): string {
	return `fin_ratio_${ratioId}_${year}`;
}

export function financeGrowthKey(growthId: string): string {
	return `fin_growth_${growthId}`;
}

function pctFormat(withSign = false) {
	return (v: unknown) => (typeof v === 'number' ? fmtPct(v, { withSign }) : '·');
}

function fmtWonAsEok(v: unknown): string {
	if (typeof v !== 'number' || !Number.isFinite(v)) return '·';
	const eok = v / 1e8;
	const abs = Math.abs(eok);
	const maximumFractionDigits = abs >= 100 ? 0 : 1;
	return `${eok.toLocaleString('ko-KR', { maximumFractionDigits })}억원`;
}

export function buildFinanceMetricDefs(): MetricDef[] {
	const accountDefs = FINANCE_ACCOUNTS.flatMap((account) =>
		FINANCE_COMPLETED_YEARS.map(
			(year): MetricDef => ({
				key: financeMetricKey(account.id, year),
				label: `${year}년\n${account.label}`,
				group: account.group,
				type: 'number',
				unit: '억원',
				definition: `${year}년 사업보고서의 ${account.label}. 연결재무제표가 있으면 연결 금액이다.`,
				higherBetter: account.higherBetter,
				source: 'finance5y',
				format: fmtWonAsEok,
				distribution: account.id === 'sales' || account.group === 'financeBalance' ? 'log' : 'linear'
			})
		)
	);
	const ratioDefs: MetricDef[] = FINANCE_COMPLETED_YEARS.flatMap((year) => [
		{
			key: financeRatioKey('op_margin', year),
			label: `${year}년\n영업이익률`,
			group: 'financeRatio',
			type: 'number',
			unit: '%',
			definition: `${year}년 영업이익 ÷ 매출액.`,
			higherBetter: true,
			source: 'finance5y',
			format: pctFormat()
		},
		{
			key: financeRatioKey('net_margin', year),
			label: `${year}년\n순이익률`,
			group: 'financeRatio',
			type: 'number',
			unit: '%',
			definition: `${year}년 당기순이익 ÷ 매출액.`,
			higherBetter: true,
			source: 'finance5y',
			format: pctFormat()
		},
		{
			key: financeRatioKey('roe', year),
			label: `${year}년\nROE`,
			group: 'financeRatio',
			type: 'number',
			unit: '%',
			definition: `${year}년 지배주주순이익 ÷ 기말 지배주주지분.`,
			higherBetter: true,
			source: 'finance5y',
			format: pctFormat()
		},
		{
			key: financeRatioKey('debt_ratio', year),
			label: `${year}년\n부채비율`,
			group: 'financeRatio',
			type: 'number',
			unit: '%',
			definition: `${year}년 부채총계 ÷ 자본총계.`,
			higherBetter: false,
			source: 'finance5y',
			format: pctFormat()
		},
		{
			key: financeRatioKey('current_ratio', year),
			label: `${year}년\n유동비율`,
			group: 'financeRatio',
			type: 'number',
			unit: '%',
			definition: `${year}년 유동자산 ÷ 유동부채.`,
			higherBetter: true,
			source: 'finance5y',
			format: pctFormat()
		}
	]);
	const span = `${FINANCE_COMPLETED_YEARS[0]}~${FINANCE_LATEST_YEAR}년`;
	const growthDefs: MetricDef[] = [
		['sales_cagr', '연간 매출 CAGR', `${span} 매출액 연평균 성장률.`, true],
		['operating_profit_cagr', '연간 영업이익 CAGR', `${span} 영업이익 연평균 성장률.`, true],
		['net_income_cagr', '연간 순이익 CAGR', `${span} 당기순이익 연평균 성장률.`, true],
		['sales_yoy_latest', '연간 매출 YoY', `${FINANCE_LATEST_YEAR}년 매출액의 전년 대비 변화율.`, true],
		['operating_profit_yoy_latest', '연간 영업이익 YoY', `${FINANCE_LATEST_YEAR}년 영업이익의 전년 대비 변화율.`, true],
		['net_income_yoy_latest', '연간 순이익 YoY', `${FINANCE_LATEST_YEAR}년 당기순이익의 전년 대비 변화율.`, true]
	].map(
		([id, label, definition, higherBetter]): MetricDef => ({
			key: financeGrowthKey(String(id)),
			label: String(label),
			group: 'financeGrowth',
			type: 'number',
			unit: '%',
			definition: String(definition),
			higherBetter: Boolean(higherBetter),
			source: 'finance5y',
			format: pctFormat(true)
		})
	);
	return [...accountDefs, ...ratioDefs, ...growthDefs];
}
