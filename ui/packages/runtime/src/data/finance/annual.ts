// 블로그·정적 SEO 표면용 연간 5개년·최근 분기 IS/BS/CF · 데이터 SSOT(dart/finance/{code}.parquet)를
// Node+브라우저 공통 hyparquet 로 직독하고, 터미널과 같은 계산(periods.ts)으로 금액을 읽는다.
//
// SvelteKit 블로그 라우트 +page.server.ts 가 prerender(빌드타임·Node)에 호출 → 정적 HTML 에 구워진다.
// 따라서 화석화가 구조적으로 불가능(매 빌드가 현재 매핑·현재 데이터로 재산출). 옛 sync_financials.py
// (커밋 시점 정적 bake) 대체.
//
// 윈도 정책: 연간(reprt_code 11011 = q4)만, 최신 maxYears 개 회계연도. 옛 bake 의 버그(최신 부분분기
// 2026Q1 혼입·"최근 5개년" 표에 분기 섞임)를 구조적으로 배제.
import { isKrStockCode, normalizeKrCode, type FinMode, type Num } from '@dartlab/ui-contracts';
import { readParquetWholeFile, type FetchLike } from '../parquet/hfRange';
import { FINANCE_COLUMNS, type RawRow } from './accounts';
import { financePeriods, share, type FinancePeriods } from './periods';

export interface FinanceStmtRow {
	key: string;
	label: string;
	values: Num[]; // 억원 (연도·분기 축과 동일 순서)
	before: Num; // 최신 기간과 같은 기준의 전년 금액
	growth: Num; // 최신 기간의 전년 대비 %
}
/** 영업이익률(%). before 는 최신 기간과 같은 기준의 전년 값이다. */
export interface MarginRow {
	values: Num[];
	before: Num;
}
// index signature · 블로그 ComboChart 의 DataPoint({year; [k]: string|number|null}) 와 호환.
export interface AnnualChartISPoint {
	year: string;
	매출액: number | null;
	영업이익: number | null;
	당기순이익: number | null;
	[key: string]: string | number | null;
}
export interface AnnualChartBSPoint {
	year: string;
	부채: number | null;
	자본: number | null;
	[key: string]: string | number | null;
}
export interface AnnualChartCFPoint {
	year: string;
	영업CF: number | null;
	투자CF: number | null;
	재무CF: number | null;
	[key: string]: string | number | null;
}
export interface CompanyAnnualFinance {
	code: string;
	scope: 'CFS' | 'OFS'; // 최신 연도의 금액을 읽은 재무제표
	years: string[]; // 최신 우선 · 예: ['2025','2024','2023','2022','2021']
	asOf: string | null; // 최신 회계연도 라벨 (데이터 기준 시점)
	is: FinanceStmtRow[];
	bs: FinanceStmtRow[];
	cf: FinanceStmtRow[];
	opMargin: MarginRow;
	charts: { is: AnnualChartISPoint[]; bs: AnnualChartBSPoint[]; cf: AnnualChartCFPoint[] };
}

type Period = FinancePeriods['periods'][number];

const oku = (v: Num, digits = 4): Num => (v == null ? null : +(v / 1e8).toFixed(digits)); // 원 → 억원
const chartValue = (rows: FinanceStmtRow[], key: string, i: number): Num => {
	const v = rows.find((r) => r.key === key)?.values[i];
	return v == null ? null : +v.toFixed(1);
};

function stmtRows(fin: FinancePeriods, mode: FinMode, used: Period[], latest: Period, defs: [key: string, label: string][]): FinanceStmtRow[] {
	return defs.map(([key, label]) => ({
		key,
		label,
		values: used.map((p) => oku(fin.amount(mode, key, p.y, p.q))),
		before: oku(fin.compared(mode, key, latest.y, latest.q)?.before ?? null),
		growth: fin.growth(mode, key, latest.y, latest.q)
	}));
}

function marginRow(fin: FinancePeriods, mode: FinMode, used: Period[], latest: Period): MarginRow {
	return {
		values: used.map((p) => share(fin.amount(mode, 'operatingIncome', p.y, p.q), fin.amount(mode, 'revenue', p.y, p.q))),
		before: share(fin.compared(mode, 'operatingIncome', latest.y, latest.q)?.before, fin.compared(mode, 'revenue', latest.y, latest.q)?.before)
	};
}

// raw 행 → 연간 5개년 표준화 결과 (순수·테스트 가능, 네트워크 없음).
export function buildAnnualFromRows(code: string, rows: RawRow[], maxYears = 5): CompanyAnnualFinance | null {
	const fin = financePeriods(rows, isKrStockCode(code));
	// 연간 = q4 (reprt_code 11011). 부분분기(q1~q3)는 표에 절대 섞지 않는다.
	const used = (fin?.periods ?? []).filter((p) => p.q === 4).slice(-maxYears).reverse(); // 최신 우선
	const latest = used[0];
	if (!fin || !latest) return null;
	const years = used.map((p) => String(p.y));

	const is = stmtRows(fin, 'annual', used, latest, [
		['revenue', '매출액'], ['costOfSales', '매출원가'], ['grossProfit', '매출총이익'], ['operatingIncome', '영업이익'],
		['financeIncome', '금융수익'], ['financeCosts', '금융비용'], ['netIncome', '당기순이익']
	]);
	const bs = stmtRows(fin, 'annual', used, latest, [
		['assets', '자산총계'], ['currentAssets', '유동자산'], ['nonCurrentAssets', '비유동자산'], ['liabilities', '부채총계'],
		['currentLiabilities', '유동부채'], ['nonCurrentLiabilities', '비유동부채'], ['equity', '자본총계']
	]);
	const cf = stmtRows(fin, 'annual', used, latest, [['cfOperating', '영업활동현금흐름'], ['cfInvesting', '투자활동현금흐름'], ['cfFinancing', '재무활동현금흐름']]);
	if (![...is, ...bs, ...cf].some((r) => r.values.some((v) => v != null))) return null;

	const charts = {
		is: years.map((year, i) => ({ year, 매출액: chartValue(is, 'revenue', i), 영업이익: chartValue(is, 'operatingIncome', i), 당기순이익: chartValue(is, 'netIncome', i) })),
		bs: years.map((year, i) => ({ year, 부채: chartValue(bs, 'liabilities', i), 자본: chartValue(bs, 'equity', i) })),
		cf: years.map((year, i) => ({ year, 영업CF: chartValue(cf, 'cfOperating', i), 투자CF: chartValue(cf, 'cfInvesting', i), 재무CF: chartValue(cf, 'cfFinancing', i) }))
	};
	return { code, scope: fin.scopeOf(latest.y, latest.q), years, asOf: years[0] ?? null, is, bs, cf, opMargin: marginRow(fin, 'annual', used, latest), charts };
}

// ── 분기 뷰(라이브 테이블 = 무조건 분기 기준) ──
// 블로그 회사글의 라이브 재무 테이블은 최신성을 위해 분기 단위로 노출한다(연간 5개년은 아래 궤적 컨텍스트).
export interface QuarterlyChartISPoint {
	year: string; // 분기 라벨(ComboChart x축 재사용) · 예 '25Q1'
	매출액: number | null;
	영업이익: number | null;
	당기순이익: number | null;
	[key: string]: string | number | null;
}
export interface CompanyQuarterlyFinance {
	code: string;
	scope: 'CFS' | 'OFS'; // 최신 분기의 금액을 읽은 재무제표
	periods: string[]; // 오래된→최신 · 예 ['24Q1','24Q2',...,'25Q4']
	asOf: string | null; // 최신 분기 라벨
	is: FinanceStmtRow[];
	bs: FinanceStmtRow[];
	cf: FinanceStmtRow[];
	opMargin: MarginRow;
	charts: { is: QuarterlyChartISPoint[] };
}

// raw 행 → 분기 뷰(순수·네트워크 없음). maxQuarters 개 최신 분기.
export function buildQuarterlyFromRows(code: string, rows: RawRow[], maxQuarters = 8): CompanyQuarterlyFinance | null {
	const fin = financePeriods(rows, isKrStockCode(code));
	// 분기(Q1~Q3) 제출이 없으면(연간만 있는 회사) 분기 뷰를 만들지 않는다 · 연간값을 Q4 로 오표기 방지.
	// financeSource `views.quarter = hasInterim ? ... : null` 미러. 연간 궤적 섹션이 대신 커버.
	if (!fin?.periods.some((p) => p.q !== 4)) return null;
	const used = fin.periods.slice(-maxQuarters);
	const latest = used[used.length - 1]!;
	const periods = used.map((p) => fin.quarterLabel(p.y, p.q).slice(2));

	// 값: BS = 시점 스냅샷, flow(IS·CF) = 단일분기 환산.
	const is = stmtRows(fin, 'quarter', used, latest, [['revenue', '매출액'], ['operatingIncome', '영업이익'], ['netIncome', '당기순이익']]);
	const bs = stmtRows(fin, 'quarter', used, latest, [['assets', '자산총계'], ['liabilities', '부채총계'], ['equity', '자본총계']]);
	const cf = stmtRows(fin, 'quarter', used, latest, [['cfOperating', '영업활동현금흐름'], ['cfInvesting', '투자활동현금흐름'], ['cfFinancing', '재무활동현금흐름']]);
	if (![...is, ...bs, ...cf].some((r) => r.values.some((v) => v != null))) return null;

	const charts = {
		is: periods.map((year, i) => ({ year, 매출액: chartValue(is, 'revenue', i), 영업이익: chartValue(is, 'operatingIncome', i), 당기순이익: chartValue(is, 'netIncome', i) }))
	};
	return { code, scope: fin.scopeOf(latest.y, latest.q), periods, asOf: periods[periods.length - 1] ?? null, is, bs, cf, opMargin: marginRow(fin, 'quarter', used, latest), charts };
}

// 연간 + 분기 동시 산출 · parquet 1회만 읽어(중복 다운로드/파싱 0) 두 뷰를 만든다. 블로그 라우트 진입점.
export interface CompanyFinance {
	annual: CompanyAnnualFinance | null;
	quarterly: CompanyQuarterlyFinance | null;
}
export async function loadCompanyFinance(
	code: string,
	opts: { maxYears?: number; maxQuarters?: number; fetchFn?: FetchLike } = {}
): Promise<CompanyFinance> {
	const c = normalizeKrCode(code || '');
	if (!isKrStockCode(c)) return { annual: null, quarterly: null };
	let rows: RawRow[] | null = null;
	try {
		rows = await readParquetWholeFile<RawRow>(`dart/finance/${c}.parquet`, { columns: FINANCE_COLUMNS, fetchFn: opts.fetchFn });
	} catch (e) {
		console.warn('[blog/finance] finance parquet load failed', c, e);
		return { annual: null, quarterly: null };
	}
	if (!rows || rows.length === 0) return { annual: null, quarterly: null };
	return {
		annual: buildAnnualFromRows(c, rows, opts.maxYears ?? 5),
		quarterly: buildQuarterlyFromRows(c, rows, opts.maxQuarters ?? 8)
	};
}
