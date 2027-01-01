// 스캔 화면의 연간 계정(전 종목)과 분기 계정(선택한 회사).
// 매출·이익·자본과 그 비율은 터미널의 연간 표(dashboards/finance.json)를 그대로 사용하고, 나머지 계정만 finance-lite 에서 읽는다.
import { loadJson } from '@dartlab/ui-runtime/data/dartlabData';
import { readParquetRows, type FetchLike, type RangeRequestStat } from '@dartlab/ui-runtime/data/parquet/hfRange';
import type { FinanceCompany, FinanceFile, Num } from '../terminal/lib/types';
import {
	FINANCE_ACCOUNTS,
	FINANCE_COMPLETED_YEARS,
	financeGrowthKey,
	financeMetricKey,
	financeRatioKey,
	type FinanceAccountSpec
} from './financeAccounts';

const FINANCE_LITE_PATH = 'dart/scan/finance-lite.parquet';

type FinanceLiteRow = Record<string, unknown> & {
	stockCode?: unknown;
	bsns_year?: unknown;
	/** 달력 분기(1분기~4분기). 3월에 결산하는 회사의 사업보고서는 1분기다. */
	reprt_nm?: unknown;
	/** 보고서 종류. 11013 1분기, 11012 반기, 11014 3분기, 11011 사업보고서. */
	reprt_code?: unknown;
	sj_div?: unknown;
	fs_nm?: unknown;
	account_id?: unknown;
	account_nm?: unknown;
	thstrm_amount?: unknown;
	thstrm_add_amount?: unknown;
};

export interface FinanceLiteRuntimeResult {
	rows: Array<Record<string, unknown> & { id: string }>;
	years: string[];
	requests: RangeRequestStat[];
	sourcePath: string;
}

export interface CompanyFinancePeriodRow {
	period: string;
	label: string;
	year: string;
	quarter: number;
	values: Record<string, number>;
}

const ACCOUNT_BY_ID = new Map<string, FinanceAccountSpec>();
const ACCOUNT_BY_NAME = new Map<string, FinanceAccountSpec[]>();

for (const account of FINANCE_ACCOUNTS) {
	for (const id of account.ids) ACCOUNT_BY_ID.set(id, account);
	for (const name of account.names) {
		const key = normalizeName(name);
		const list = ACCOUNT_BY_NAME.get(key) ?? [];
		list.push(account);
		ACCOUNT_BY_NAME.set(key, list);
	}
}

let financePromise: Promise<FinanceLiteRuntimeResult> | null = null;
const companyFinancePromises = new Map<string, Promise<CompanyFinancePeriodRow[]>>();
const MAX_COMPANY_FINANCE_CACHE = 24;

const ANNUAL = '11011';

export async function loadFinanceLiteRuntime(
	fetchFn: FetchLike = fetch
): Promise<FinanceLiteRuntimeResult> {
	if (fetchFn === fetch) {
		financePromise ??= readFinanceLite(fetchFn);
		return financePromise;
	}
	return readFinanceLite(fetchFn);
}

async function readFinanceLite(fetchFn: FetchLike): Promise<FinanceLiteRuntimeResult> {
	const [data, annual] = await Promise.all([
		readParquetRows<FinanceLiteRow>(FINANCE_LITE_PATH, {
			columns: ['stockCode', 'bsns_year', 'reprt_code', 'sj_div', 'fs_nm', 'account_id', 'account_nm', 'thstrm_amount'],
			filter: { reprt_code: { $eq: ANNUAL } },
			fetchFn
		}),
		loadJson<FinanceFile>('dashboards/finance.json', { fetchFn, required: true })
	]);
	return {
		rows: buildFinanceRows(data.rows, annual!),
		years: [...FINANCE_COMPLETED_YEARS],
		requests: data.requests,
		sourcePath: FINANCE_LITE_PATH
	};
}

export async function loadCompanyFinanceLitePeriods(
	stockCode: string,
	fetchFn: FetchLike = fetch,
	limit = 8
): Promise<CompanyFinancePeriodRow[]> {
	const code = stockCode.trim();
	if (!code) return [];
	if (fetchFn === fetch) {
		const key = `${code}:${limit}`;
		let promise = companyFinancePromises.get(key);
		if (!promise) {
			promise = readCompanyFinanceLitePeriods(code, fetchFn, limit);
			rememberCompanyFinancePromise(key, promise);
		}
		return promise;
	}
	return readCompanyFinanceLitePeriods(code, fetchFn, limit);
}

function rememberCompanyFinancePromise(key: string, promise: Promise<CompanyFinancePeriodRow[]>): void {
	if (companyFinancePromises.size >= MAX_COMPANY_FINANCE_CACHE) {
		const oldestKey = companyFinancePromises.keys().next().value;
		if (oldestKey) companyFinancePromises.delete(oldestKey);
	}
	companyFinancePromises.set(key, promise);
}

async function readCompanyFinanceLitePeriods(
	stockCode: string,
	fetchFn: FetchLike,
	limit: number
): Promise<CompanyFinancePeriodRow[]> {
	const data = await readParquetRows<FinanceLiteRow>(FINANCE_LITE_PATH, {
		columns: [
			'stockCode',
			'bsns_year',
			'reprt_nm',
			'reprt_code',
			'sj_div',
			'fs_nm',
			'account_id',
			'account_nm',
			'thstrm_amount',
			'thstrm_add_amount'
		],
		filter: { stockCode: { $eq: stockCode } },
		fetchFn
	});
	return buildCompanyFinancePeriods(data.rows, limit);
}

/** 현금흐름표에 있지만 기간 금액이 아니라 잔액인 계정. */
const CASH_BALANCES = new Set(['cash_and_cash_equivalents_at_the_end_of_year', 'cash_and_cash_equivalents_beginning']);

type CompanyFinancePeriodWork = CompanyFinancePeriodRow & {
	report: string;
	cumulativeValues: Record<string, number>;
};

export function buildCompanyFinancePeriods(rows: FinanceLiteRow[], limit = 8): CompanyFinancePeriodRow[] {
	const byPeriod = new Map<string, CompanyFinancePeriodWork>();
	const seenPriority = new Map<string, number>();
	for (const row of rows) {
		const year = String(row.bsns_year ?? '');
		const quarter = quarterOf(row.reprt_nm);
		if (!year || quarter == null) continue;
		const account = matchAccount(row);
		if (!account) continue;
		const amount = numberOrNull(row.thstrm_amount);
		if (amount == null) continue;
		// 손익계산서의 당기 금액은 1~3분기가 3개월, 사업보고서가 연간이다. 현금흐름표는 모든 분기가 연초부터의 누적이다.
		const report = String(row.reprt_code ?? '');
		const ytd = report === ANNUAL || account.statement === 'CF' ? amount : numberOrNull(row.thstrm_add_amount);
		const period = `${year}Q${quarter}`;
		const priority = rowPriority(account, row);
		const priorityKey = `${period}:${account.id}`;
		if ((seenPriority.get(priorityKey) ?? 0) >= priority) continue;
		seenPriority.set(priorityKey, priority);
		const out =
			byPeriod.get(period) ??
			({
				period,
				label: `${year.slice(2)}.${quarter}Q`,
				year,
				quarter,
				report,
				values: {},
				cumulativeValues: {}
			} satisfies CompanyFinancePeriodWork);
		out.values[account.id] = amount;
		if (ytd != null) out.cumulativeValues[account.id] = ytd;
		byPeriod.set(period, out);
	}
	// 누적으로 공시한 분기의 3개월 금액은 직전 분기 누적과의 차이다. 직전 분기가 없으면 표시하지 않는다.
	for (const period of byPeriod.values()) {
		if (period.report === '11013') continue;
		const before = Number(period.year) * 4 + period.quarter - 2;
		const prior = byPeriod.get(`${Math.floor(before / 4)}Q${(before % 4) + 1}`)?.cumulativeValues ?? {};
		for (const { id, statement } of FINANCE_ACCOUNTS) {
			if (statement === 'BS' || CASH_BALANCES.has(id) || (statement === 'IS' && period.report !== ANNUAL)) continue;
			const now = period.cumulativeValues[id];
			const until = prior[id];
			if (now != null && until != null) period.values[id] = now - until;
			else delete period.values[id];
		}
	}
	return Array.from(byPeriod.values())
		.sort((a, b) => Number(a.year) * 4 + a.quarter - (Number(b.year) * 4 + b.quarter))
		.slice(-limit)
		.map(({ period, label, year, quarter, values }) => ({ period, label, year, quarter, values }));
}

/** 터미널의 연간 표와 같은 값을 사용하는 항목. 표에 없는 회사와 연도는 비워 둔다. */
function setAnnual(out: Record<string, unknown>, c: FinanceCompany | undefined, at: number, year: string) {
	const won = (v: Num | undefined): Num => (v == null ? null : Math.round(v * 1e12)); // 표의 단위는 조원이다
	const totals = c?.bs.totals;
	out[financeMetricKey('sales', year)] = won(c?.is.sales[at]);
	out[financeMetricKey('operating_profit', year)] = won(c?.is.op[at]);
	out[financeMetricKey('net_income', year)] = won(c?.is.net[at]);
	out[financeMetricKey('total_stockholders_equity', year)] = won(totals?.totalEquity[at]);
	out[financeMetricKey('current_assets', year)] = won(totals?.currAsset[at]);
	out[financeMetricKey('current_liabilities', year)] = won(totals?.currLiab[at]);
	out[financeRatioKey('op_margin', year)] = c?.is.opMargin[at] ?? null;
	out[financeRatioKey('roe', year)] = c?.ratios.roe[at] ?? null;
	out[financeRatioKey('debt_ratio', year)] = c?.ratios.debtRatio[at] ?? null;
}

export function buildFinanceRows(
	rows: FinanceLiteRow[],
	annual: FinanceFile
): Array<Record<string, unknown> & { id: string }> {
	const byStock = new Map<string, Record<string, unknown> & { id: string }>();
	const seenPriority = new Map<string, number>();
	for (const row of rows) {
		if (String(row.reprt_code ?? '') !== ANNUAL) continue;
		const year = String(row.bsns_year ?? '');
		if (!FINANCE_COMPLETED_YEARS.includes(year)) continue;
		const stockCode = String(row.stockCode ?? '').trim();
		if (!stockCode) continue;
		const account = matchAccount(row);
		if (!account) continue;
		const amount = numberOrNull(row.thstrm_amount);
		if (amount == null) continue;
		const metricKey = financeMetricKey(account.id, year);
		const priority = rowPriority(account, row);
		const priorityKey = `${stockCode}:${metricKey}`;
		if ((seenPriority.get(priorityKey) ?? 0) >= priority) continue;
		seenPriority.set(priorityKey, priority);
		const out = byStock.get(stockCode) ?? ({ id: stockCode } as Record<string, unknown> & { id: string });
		out[metricKey] = amount;
		byStock.set(stockCode, out);
	}
	for (const code of new Set([...byStock.keys(), ...Object.keys(annual.companies)])) {
		const out = byStock.get(code) ?? { id: code };
		byStock.set(code, out);
		const company = annual.companies[code];
		for (const year of FINANCE_COMPLETED_YEARS) setAnnual(out, company, (company?.years ?? annual.years).indexOf(year), year);
		addDerivedMetrics(out);
	}
	return Array.from(byStock.values());
}

function matchAccount(row: FinanceLiteRow): FinanceAccountSpec | null {
	const accountId = String(row.account_id ?? '').trim();
	const nameMatches = ACCOUNT_BY_NAME.get(normalizeName(row.account_nm));
	const named = nameMatches?.find((account) => statementMatches(account, row)) ?? null;
	if (named) return named;
	const direct = ACCOUNT_BY_ID.get(accountId);
	if (direct && statementMatches(direct, row) && directAccountNameCompatible(direct, row)) return direct;
	return null;
}

function directAccountNameCompatible(account: FinanceAccountSpec, row: FinanceLiteRow): boolean {
	if (account.id !== 'net_income') return true;
	const name = normalizeName(row.account_nm);
	if (!name) return true;
	return name.includes('순이익') || name.includes('순손익') || name.includes('순손실');
}

function rowPriority(account: FinanceAccountSpec, row: FinanceLiteRow): number {
	const fsName = String(row.fs_nm ?? '');
	const sjDiv = String(row.sj_div ?? '').toUpperCase();
	const accountName = normalizeName(row.account_nm);
	let priority = fsName.includes('연결') ? 100 : 0;
	if (account.statement === 'IS') priority += sjDiv === 'IS' ? 20 : sjDiv === 'CIS' ? 10 : 0;
	else priority += sjDiv === account.statement ? 20 : 0;
	if (account.id === 'net_income') {
		if (accountName.includes('지배') || accountName.includes('비지배') || accountName.includes('귀속')) priority -= 30;
		if (
			accountName.startsWith('당기순') ||
			accountName.startsWith('분기순') ||
			accountName.startsWith('반기순') ||
			accountName.startsWith('당분기순')
		) {
			priority += 5;
		}
	}
	return priority;
}

function statementMatches(account: FinanceAccountSpec, row: FinanceLiteRow): boolean {
	const sjDiv = String(row.sj_div ?? '').toUpperCase();
	if (account.statement === 'IS') return sjDiv === 'IS' || sjDiv === 'CIS';
	return sjDiv === account.statement;
}

function quarterOf(value: unknown): number | null {
	const text = String(value ?? '');
	const match = text.match(/^([1-4])분기$/);
	if (!match) return null;
	return Number(match[1]);
}

function addDerivedMetrics(row: Record<string, unknown>) {
	for (const year of FINANCE_COMPLETED_YEARS) {
		const sales = num(row[financeMetricKey('sales', year)]);
		const op = num(row[financeMetricKey('operating_profit', year)]);
		const net = num(row[financeMetricKey('net_income', year)]);
		const currentAssets = num(row[financeMetricKey('current_assets', year)]);
		const currentLiabilities = num(row[financeMetricKey('current_liabilities', year)]);
		const opexKey = financeMetricKey('operating_expenses', year);
		const opex = num(row[opexKey]);
		const gross = num(row[financeMetricKey('gross_profit', year)]);
		const derivedOpex = gross != null && op != null ? gross - op : null;
		if (opex == null && derivedOpex != null && derivedOpex >= 0) row[opexKey] = derivedOpex;

		row[financeRatioKey('net_margin', year)] = ratio(net, sales);
		row[financeRatioKey('current_ratio', year)] = ratio(currentAssets, currentLiabilities);
	}
	row[financeGrowthKey('sales_cagr')] = cagr(row, 'sales');
	row[financeGrowthKey('operating_profit_cagr')] = cagr(row, 'operating_profit');
	row[financeGrowthKey('net_income_cagr')] = cagr(row, 'net_income');
	row[financeGrowthKey('sales_yoy_latest')] = yoyLatest(row, 'sales');
	row[financeGrowthKey('operating_profit_yoy_latest')] = yoyLatest(row, 'operating_profit');
	row[financeGrowthKey('net_income_yoy_latest')] = yoyLatest(row, 'net_income');
}

function normalizeName(value: unknown): string {
	return String(value ?? '')
		.toLowerCase()
		.replace(/[\s()[\]{}·ㆍ,./\\_-]/g, '')
		.replace(/^[0-9ivxlcdmⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅰⅱⅲⅳⅴⅵⅶⅷⅸⅹ]+/i, '');
}

function numberOrNull(value: unknown): number | null {
	if (typeof value === 'number') return Number.isFinite(value) ? value : null;
	if (typeof value === 'bigint') {
		const n = Number(value);
		return Number.isFinite(n) ? n : null;
	}
	if (typeof value === 'string' && value.trim()) {
		const n = Number(value.replace(/,/g, ''));
		return Number.isFinite(n) ? n : null;
	}
	return null;
}

function num(value: unknown): number | null {
	return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function ratio(numerator: number | null, denominator: number | null): number | null {
	if (numerator == null || denominator == null || denominator <= 0) return null;
	return (numerator / denominator) * 100;
}

function seriesValues(row: Record<string, unknown>, accountId: string): Array<number | null> {
	return FINANCE_COMPLETED_YEARS.map((year) => num(row[financeMetricKey(accountId, year)]));
}

function cagr(row: Record<string, unknown>, accountId: string): number | null {
	const values = seriesValues(row, accountId);
	const firstIdx = values.findIndex((v) => v != null && v > 0);
	let lastIdx = -1;
	for (let i = values.length - 1; i >= 0; i -= 1) {
		const v = values[i];
		if (v != null && v > 0) {
			lastIdx = i;
			break;
		}
	}
	if (firstIdx < 0 || lastIdx <= firstIdx) return null;
	const first = values[firstIdx] as number;
	const last = values[lastIdx] as number;
	const periods = lastIdx - firstIdx;
	return (Math.pow(last / first, 1 / periods) - 1) * 100;
}

function yoyLatest(row: Record<string, unknown>, accountId: string): number | null {
	const values = seriesValues(row, accountId);
	let lastIdx = -1;
	for (let i = values.length - 1; i >= 0; i -= 1) {
		if (values[i] != null) {
			lastIdx = i;
			break;
		}
	}
	if (lastIdx <= 0) return null;
	const curr = values[lastIdx];
	const prev = values[lastIdx - 1];
	if (curr == null || prev == null || prev === 0) return null;
	return (curr / prev - 1) * 100;
}
