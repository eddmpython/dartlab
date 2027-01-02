// 스캔 화면의 연간 계정(전 종목).
// 매출·이익·자본과 그 비율은 터미널의 연간 표(dashboards/finance.json)를 그대로 사용하고, 나머지 계정만 finance-lite 에서 읽는다.
import { loadJson } from '@dartlab/ui-runtime/data/dartlabData';
import { matchesAccount, STD_BY_KEY } from '@dartlab/ui-runtime/data/finance/accounts';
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
	/** 달력 분기(1분기~4분기). */
	reprt_nm?: unknown;
	/** 보고서 종류. 11013 1분기, 11012 반기, 11014 3분기, 11011 사업보고서. */
	reprt_code?: unknown;
	sj_div?: unknown;
	fs_nm?: unknown;
	account_id?: unknown;
	account_nm?: unknown;
	thstrm_amount?: unknown;
};

export interface FinanceLiteRuntimeResult {
	rows: Array<Record<string, unknown> & { id: string }>;
	years: string[];
	requests: RangeRequestStat[];
	sourcePath: string;
}

let financePromise: Promise<FinanceLiteRuntimeResult> | null = null;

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
			columns: ['stockCode', 'bsns_year', 'reprt_nm', 'reprt_code', 'sj_div', 'fs_nm', 'account_id', 'account_nm', 'thstrm_amount'],
			filter: { $or: [{ reprt_code: { $eq: ANNUAL } }, { account_id: { $eq: 'ifrs-full_Assets' } }] },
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
	// 연결·별도는 터미널과 같이 회사의 최신 보고서를 따르고, 연결재무제표를 제출하지 않은 해만 별도재무제표를 사용한다.
	const latest = new Map<string, { report: string; consolidated: boolean }>();
	const consolidatedYears = new Set<string>();
	for (const row of rows) {
		const code = String(row.stockCode ?? '').trim(), report = `${row.bsns_year}${row.reprt_nm}`, current = latest.get(code);
		if (!current || report > current.report) latest.set(code, { report, consolidated: isConsolidated(row) });
		else if (report === current.report && isConsolidated(row)) current.consolidated = true;
		if (row.reprt_code === ANNUAL && isConsolidated(row)) consolidatedYears.add(`${code}:${row.bsns_year}`);
	}
	const seenRank = new Map<string, number>();
	for (const row of rows) {
		if (String(row.reprt_code ?? '') !== ANNUAL) continue;
		const year = String(row.bsns_year ?? '');
		if (!FINANCE_COMPLETED_YEARS.includes(year)) continue;
		const stockCode = String(row.stockCode ?? '').trim();
		if (!stockCode) continue;
		if (isConsolidated(row) !== (latest.get(stockCode)!.consolidated && consolidatedYears.has(`${stockCode}:${year}`))) continue;
		const match = matchAccount(row);
		if (!match) continue;
		const amount = numberOrNull(row.thstrm_amount);
		if (amount == null) continue;
		const metricKey = financeMetricKey(match.account.id, year);
		const rankKey = `${stockCode}:${metricKey}`;
		if ((seenRank.get(rankKey) ?? Infinity) <= match.rank) continue;
		seenRank.set(rankKey, match.rank);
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

const isConsolidated = (row: FinanceLiteRow): boolean => String(row.fs_nm ?? '').includes('연결');

interface AccountMatch {
	account: FinanceAccountSpec;
	rank: number;
}
const accountMatches = new Map<string, AccountMatch | null>();

function matchAccount(row: FinanceLiteRow): AccountMatch | null {
	const sj = String(row.sj_div ?? '').toUpperCase(), id = String(row.account_id ?? '').trim(), name = String(row.account_nm ?? '');
	const key = `${sj}|${id}|${name}`;
	let hit = accountMatches.get(key);
	if (hit === undefined) accountMatches.set(key, (hit = findAccount(sj, id, name)));
	return hit;
}

function findAccount(sj: string, id: string, name: string): AccountMatch | null {
	for (const account of FINANCE_ACCOUNTS) {
		if (sj !== account.statement && !(account.statement === 'IS' && sj === 'CIS')) continue;
		const std = account.std ? STD_BY_KEY[account.std] : undefined;
		const ids = std?.ids ?? account.ids ?? [];
		const named = std ? matchesAccount(std, id, name) : account.names?.some((n) => normalizeName(n) === normalizeName(name));
		if (!named && !ids.includes(id)) continue;
		return { account, rank: (sj === account.statement ? 0 : 1000) + (ids.includes(id) ? ids.indexOf(id) : ids.length) };
	}
	return null;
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
		const grossKey = financeMetricKey('gross_profit', year);
		const cost = num(row[financeMetricKey('cost_of_sales', year)]);
		if (row[grossKey] == null && sales != null && cost != null) row[grossKey] = sales - cost;
		const gross = num(row[grossKey]);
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
	return ((curr - prev) / Math.abs(prev)) * 100;
}
