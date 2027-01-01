// 재무제표 28 표준계정 매핑 + 계정매칭 · 단일 SSOT.
//
// 원래 financeSource.ts(터미널 번들)에 인라인돼 있던 STD 테이블·매칭 규칙·파싱 primitive 를
// 여기로 추출한다. financeSource.ts(브라우저 터미널)와 annual.ts(블로그·정적 SEO 빌드타임)가
// **같은 표준화**를 공유 · 평행 재구현 추가 0. src/dartlab/viz/display/finance/accounts.py(_STANDARDS)
// 포팅의 TS 정본.
//
// Node+브라우저 안전(svelte·DOM 의존 0) · annual.ts 가 SvelteKit prerender(Node)에서 import 한다.

export interface StdAcct {
	key: string;
	sj: 'IS' | 'BS' | 'CF' | 'CIS';
	ids: string[]; // 표준계정코드. 앞에 적은 코드부터 선택하고, 없으면 계정명을 사용한다
	kw: string[]; // 표준계정코드가 없는 행에 사용하는 계정명. plainName 이 이 이름으로 시작할 때만 일치한다
	ex?: string[]; // 기준 이름으로 시작하지만 다른 계정인 이름
}

// 번호, 괄호, 공백을 제거하고 당기·분기·반기와 연결 표기를 통일한 계정명. 이름이 포함되기만 해도 일치시키면
// 투자영업수익이 매출로, 법인세비용차감전순이익이 순이익으로, 비유동자산이 유동자산으로 선택된다.
function plainName(nm: string): string {
	return nm
		.replace(/\s/g, '')
		.replace(/^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫIVX]+|\d+)[.,]/, '')
		.replace(/^수익\(매출액\)/, '매출액')
		.replace(/\([^)]*\)/g, '')
		.replace(/^연결/, '')
		.replace(/^(?:당기|분기|반기)(?:연결)?/, '당기')
		.replace(/^(영업|투자|재무)활동(?:으로인한|으로부터의|에서의|의)?(?:순?현금흐름(?:액|합계|유입)?|순현금(?:유입|유출))$/, '$1활동현금흐름');
}

// ── 표준계정 (accounts.py _STANDARDS 포팅) ──
export const STD: StdAcct[] = [
	// IS
	{ key: 'revenue', sj: 'IS', ids: ['ifrs-full_Revenue', 'ifrs_Revenue'], kw: ['매출액', '영업수익'] },
	{ key: 'costOfSales', sj: 'IS', ids: ['ifrs-full_CostOfSales', 'ifrs_CostOfSales'], kw: ['매출원가'] },
	{ key: 'grossProfit', sj: 'IS', ids: [], kw: ['매출총이익'] },
	{ key: 'operatingIncome', sj: 'IS', ids: ['dart_OperatingIncomeLoss', 'ifrs-full_ProfitLossFromOperatingActivities', 'ifrs_OperatingProfitLoss'], kw: ['영업이익'], ex: ['반영전'] },
	{ key: 'netIncome', sj: 'IS', ids: ['ifrs-full_ProfitLoss', 'ifrs_ProfitLoss'], kw: ['당기순이익', '순이익'], ex: ['귀속'] },
	{ key: 'ownersNetIncome', sj: 'IS', ids: ['ifrs-full_ProfitLossAttributableToOwnersOfParent', 'ifrs_ProfitLossAttributableToOwnersOfParent'], kw: [] },
	{ key: 'sga', sj: 'IS', ids: ['dart_TotalSellingGeneralAdministrativeExpenses', 'ifrs-full_SellingGeneralAndAdministrativeExpense'], kw: ['판매비와관리비', '판매관리비'] },
	{ key: 'financeIncome', sj: 'IS', ids: ['ifrs-full_FinanceIncome', 'ifrs_FinanceIncome'], kw: ['금융수익'] },
	{ key: 'financeCosts', sj: 'IS', ids: ['ifrs-full_FinanceCosts', 'ifrs_FinanceCosts'], kw: ['금융비용'] },
	{ key: 'incomeTax', sj: 'IS', ids: ['ifrs-full_IncomeTaxExpenseContinuingOperations', 'ifrs_IncomeTaxExpense'], kw: ['법인세비용', '당기법인세비용', '계속영업법인세비용'], ex: ['차감전'] },
	// BS
	{ key: 'assets', sj: 'BS', ids: ['ifrs-full_Assets', 'ifrs_Assets'], kw: ['자산총계'] },
	{ key: 'currentAssets', sj: 'BS', ids: ['ifrs-full_CurrentAssets', 'ifrs_CurrentAssets'], kw: ['유동자산'] },
	{ key: 'cash', sj: 'BS', ids: ['ifrs-full_CashAndCashEquivalents', 'ifrs_CashAndCashEquivalents'], kw: ['현금및현금성자산', '현금성자산'] },
	{ key: 'inventories', sj: 'BS', ids: ['ifrs-full_Inventories', 'ifrs_Inventories'], kw: ['재고자산', '유동재고자산'] },
	{ key: 'receivables', sj: 'BS', ids: ['dart_ShortTermTradeReceivable', 'ifrs-full_CurrentTradeReceivables', 'ifrs-full_TradeAndOtherCurrentReceivables', 'ifrs-full_TradeAndOtherReceivables'], kw: ['매출채권', '유동매출채권', '유동성매출채권', '단기매출채권'], ex: ['외의'] },
	{ key: 'liabilities', sj: 'BS', ids: ['ifrs-full_Liabilities', 'ifrs_Liabilities'], kw: ['부채총계'] },
	{ key: 'currentLiabilities', sj: 'BS', ids: ['ifrs-full_CurrentLiabilities', 'ifrs_CurrentLiabilities'], kw: ['유동부채'] },
	{ key: 'payables', sj: 'BS', ids: ['dart_ShortTermTradePayables', 'ifrs-full_TradeAndOtherCurrentPayablesToTradeSuppliers', 'ifrs-full_TradeAndOtherPayablesToTradeSuppliers', 'ifrs-full_TradeAndOtherCurrentPayables', 'ifrs-full_TradeAndOtherPayables'], kw: ['매입채무', '유동매입채무', '단기매입채무'], ex: ['외의'] },
	{ key: 'shortDebt', sj: 'BS', ids: ['ifrs-full_ShorttermBorrowings', 'ifrs_ShorttermBorrowings'], kw: ['단기차입금'] },
	{ key: 'longDebt', sj: 'BS', ids: ['ifrs-full_LongtermBorrowings', 'ifrs_LongtermBorrowings'], kw: ['장기차입금', '사채'] },
	{ key: 'currentLtDebt', sj: 'BS', ids: [], kw: ['유동성장기차입금', '유동성장기부채', '유동성사채'] },
	{ key: 'equity', sj: 'BS', ids: ['ifrs-full_Equity', 'ifrs_Equity'], kw: ['자본총계'] },
	{ key: 'ownersEquity', sj: 'BS', ids: ['ifrs-full_EquityAttributableToOwnersOfParent', 'ifrs_EquityAttributableToOwnersOfParent'], kw: [] },
	{ key: 'capitalStock', sj: 'BS', ids: ['ifrs-full_IssuedCapital', 'ifrs_IssuedCapital', 'dart_IssuedCapital'], kw: ['자본금', '보통주자본금'] },
	{ key: 'capitalSurplus', sj: 'BS', ids: ['ifrs-full_SharePremium', 'dart_AdditionalPaidInCapital', 'ifrs_SharePremium'], kw: ['자본잉여금', '주식발행초과금'] },
	{ key: 'retainedEarnings', sj: 'BS', ids: ['ifrs-full_RetainedEarnings', 'ifrs_RetainedEarnings'], kw: ['이익잉여금', '미처분이익잉여금'] },
	// CF
	{ key: 'cfOperating', sj: 'CF', ids: ['ifrs-full_CashFlowsFromUsedInOperatingActivities', 'ifrs_CashFlowsFromUsedInOperatingActivities'], kw: ['영업활동현금흐름'] },
	{ key: 'cfInvesting', sj: 'CF', ids: ['ifrs-full_CashFlowsFromUsedInInvestingActivities', 'ifrs_CashFlowsFromUsedInInvestingActivities'], kw: ['투자활동현금흐름'] },
	{ key: 'cfFinancing', sj: 'CF', ids: ['ifrs-full_CashFlowsFromUsedInFinancingActivities', 'ifrs_CashFlowsFromUsedInFinancingActivities'], kw: ['재무활동현금흐름'] },
	{ key: 'capex', sj: 'CF', ids: ['ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities', 'dart_PurchaseOfPropertyPlantAndEquipment'], kw: ['유형자산의취득', '유형자산취득'] },
	{ key: 'dividendsPaid', sj: 'CF', ids: ['ifrs-full_DividendsPaidClassifiedAsFinancingActivities', 'ifrs_DividendsPaid'], kw: ['배당금지급', '배당금의지급'] },
	// CIS · 포괄손익계산서 원본 레인. 단일 포괄손익 회사(카카오류)의 손익 폴백·포괄손익 격차·SCE OCI 폴백.
	{ key: 'cisNetIncome', sj: 'CIS', ids: ['ifrs-full_ProfitLoss', 'ifrs_ProfitLoss'], kw: ['당기순이익'], ex: ['귀속'] },
	{ key: 'cisComprehensive', sj: 'CIS', ids: ['ifrs-full_ComprehensiveIncome', 'ifrs_ComprehensiveIncome'], kw: ['총포괄손익', '총포괄이익', '당기총포괄손익', '당기총포괄이익'] }
];

export const STD_BY_KEY: Record<string, StdAcct> = Object.fromEntries(STD.map((s) => [s.key, s]));
export const isStock = (k: string): boolean => STD_BY_KEY[k]?.sj === 'BS';

// thstrm_add_amount = 누적(YTD) · 정량재무 표(분기 standalone)가 쓴다. 표·차트 1회 다운로드 공유 위해 컬럼셋 통일.
export const FINANCE_COLUMNS = ['sj_div', 'fs_div', 'reprt_code', 'rcept_no', 'rcept_dt', 'currency', 'bsns_year', 'account_id', 'account_nm', 'account_detail', 'thstrm_amount', 'thstrm_add_amount', 'ord', 'amendment_scope', 'original_rcept_no'];

export const Q_BY_CODE: Record<string, number> = { '11013': 1, '11012': 2, '11014': 3, '11011': 4 };

export interface RawRow extends Record<string, unknown> {
	sj_div?: string | null;
	fs_div?: string | null;
	reprt_code?: string | null;
	rcept_no?: string | null;
	rcept_dt?: string | null;
	currency?: string | null;
	bsns_year?: string | number | null;
	account_id?: string | null;
	account_nm?: string | null;
	account_detail?: string | null;
	thstrm_amount?: string | number | null;
	thstrm_add_amount?: string | number | null;
	ord?: string | number | null;
}

export type FinanceScope = 'CFS' | 'OFS';

/** 연결·별도 자동 선택 SSOT. 최신 유효 공시가 같은 경우에만 연결을 우선한다. */
export function latestFinancePeriod(rows: RawRow[], scope: FinanceScope, quarter?: number): number | null {
	let latest: number | null = null;
	for (const row of rows) {
		if ((row.fs_div || '') !== scope) continue;
		if (!['IS', 'CIS', 'BS', 'CF'].includes(String(row.sj_div || ''))) continue;
		const q = Q_BY_CODE[String(row.reprt_code || '')];
		const year = Number(row.bsns_year);
		if (!q || (quarter != null && q !== quarter) || !Number.isFinite(year) || num(row.thstrm_amount) == null) continue;
		const period = year * 10 + q;
		if (latest == null || period > latest) latest = period;
	}
	return latest;
}

export function selectFreshestFinanceScope(rows: RawRow[], quarter?: number): FinanceScope | null {
	const cfs = latestFinancePeriod(rows, 'CFS', quarter);
	const ofs = latestFinancePeriod(rows, 'OFS', quarter);
	if (cfs == null) return ofs == null ? null : 'OFS';
	if (ofs == null) return 'CFS';
	return ofs > cfs ? 'OFS' : 'CFS';
}

export interface Parsed {
	sj: string;
	year: number;
	q: number; // 1..4
	id: string;
	nm: string;
	detail: string;
	ord: number;
	currency?: string;
	cumulative?: number | null; // 손익계산서의 공시 누적액
	quarter?: number | null; // DART 분기 단독액. null은 비교 보류
	amt: number; // 공시 금액. 사업보고서의 손익과 현금흐름은 연간 금액
}

export function num(v: unknown): number | null {
	if (typeof v === 'number') return Number.isFinite(v) ? v : null;
	if (typeof v === 'bigint') return Number(v);
	if (typeof v === 'string' && v.trim()) {
		const n = Number(v.replace(/,/g, ''));
		return Number.isFinite(n) ? n : null;
	}
	return null;
}

// 표준계정 × (year,q) 격자 · STD 별 독립 매칭(행 소비/순서 의존 없음). 표준계정코드 순서, 계정명 순으로 선택하고
// 같은 코드의 후보가 여럿이면 account_detail='-' 우선·ord 최소. financeSource buildBundle 의 인라인 로직과 동일.
export function buildGrid(parsed: Parsed[]): Record<string, Map<string, Parsed>> {
	const score = (x: Parsed, ids: string[]) => {
		const at = ids.indexOf(x.id);
		return 1000 * (at < 0 ? ids.length : at) + (x.detail === '-' || x.detail === '' ? 0 : 100) + Math.min(x.ord, 99);
	};
	const grid: Record<string, Map<string, Parsed>> = {};
	for (const s of STD) {
		const m = new Map<string, Parsed>();
		const disputed = new Set<string>();
		for (const p of parsed) {
			if (p.sj !== s.sj) continue;
			const idHit = s.ids.length > 0 && s.ids.includes(p.id);
			const nm = idHit ? '' : plainName(p.nm);
			const nmHit = !idHit && s.kw.some((k) => nm.startsWith(k)) && !s.ex?.some((x) => nm.includes(x));
			if (!idHit && !nmHit) continue;
			const pk = `${p.year}-${p.q}`;
			const cur = m.get(pk);
			const priority = score(p, s.ids);
			const best = cur ? score(cur, s.ids) : Infinity;
			if (priority < best) {
				m.set(pk, p);
				disputed.delete(pk);
			} else if (cur && priority === best &&
				(cur.amt !== p.amt || cur.quarter !== p.quarter || cur.cumulative !== p.cumulative)) {
				disputed.add(pk);
			}
		}
		for (const pk of disputed) m.delete(pk);
		grid[s.key] = m;
	}
	fillSumFallback(parsed, grid);
	return grid;
}

// 합계 행 없이 구성 계정만 공시한 기간을 구성 계정의 합으로 채운다.
// 판관비를 '판매비'와 '일반관리비'로 나눠 공시한 해(오리온 2025)는 합계 행이 없어 판관비 칸이 비었다.
const SUM_FALLBACK: { key: string; sj: StdAcct['sj']; parts: string[] }[] = [
	{ key: 'sga', sj: 'IS', parts: ['ifrs-full_SellingExpense', 'ifrs-full_GeneralAndAdministrativeExpense'] }
];

function fillSumFallback(parsed: Parsed[], grid: Record<string, Map<string, Parsed>>): void {
	const rank = (x: Parsed) => (x.detail === '-' || x.detail === '' ? 0 : 100) + Math.min(x.ord, 99);
	for (const f of SUM_FALLBACK) {
		const target = grid[f.key];
		if (!target) continue;
		const best = new Map<string, Parsed>(); // `${part}|${pk}` → 대표 행
		for (const p of parsed) {
			if (p.sj !== f.sj || !f.parts.includes(p.id)) continue;
			const k = `${p.id}|${p.year}-${p.q}`;
			const cur = best.get(k);
			if (!cur || rank(p) < rank(cur)) best.set(k, p);
		}
		const pks = new Set([...best.values()].map((p) => `${p.year}-${p.q}`));
		for (const pk of pks) {
			if (target.has(pk)) continue;
			const rows = f.parts.map((id) => best.get(`${id}|${pk}`));
			if (rows.some((r) => !r)) continue;
			const first = rows[0]!;
			const sum = (pick: (r: Parsed) => number | null | undefined) =>
				rows.every((r) => pick(r!) != null) ? rows.reduce((s, r) => s + pick(r!)!, 0) : null;
			target.set(pk, { ...first, id: `sum:${f.key}`, nm: rows.map((r) => r!.nm).join('+'), detail: '-', quarter: sum((r) => r.quarter), cumulative: sum((r) => r.cumulative), amt: sum((r) => r.amt)! });
		}
	}
}
