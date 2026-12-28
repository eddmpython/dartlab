// 정량재무제표 순수 로직 — SQL 빌더 + pivot + era-drift 병합. duckdb import 0(순수, parity 테스트 가능).
// financeQuery.ts(IO)가 본 모듈의 buildSql/pivot 을 DuckDB 결과에 적용.

import type {
	FinanceFreq,
	FinanceKind,
	FinanceScope,
	FinanceStatement,
	FinanceStmtRow,
	SceMatrixData,
	SceRow
} from './types';
import {
	FINANCE_ACCOUNT_DEPTH,
	FINANCE_ACCOUNT_ID_ALIAS,
	FINANCE_ACCOUNT_ID_TO_SNAKE,
	FINANCE_ACCOUNT_IS_TOTAL,
	FINANCE_ACCOUNT_LABEL,
	FINANCE_ACCOUNT_NAME_TO_SNAKES,
	FINANCE_ACCOUNT_ORDER,
	type FinanceStatementOrderKey
} from './accountOrder';

type NumberMap = Record<string, number>;
type StringMap = Record<string, string>;
type BoolMap = Record<string, boolean>;
type NameCandidateMap = Record<string, readonly string[]>;

const ACCOUNT_ORDER = FINANCE_ACCOUNT_ORDER as Record<FinanceStatementOrderKey, NumberMap>;
const ACCOUNT_DEPTH = FINANCE_ACCOUNT_DEPTH as Record<FinanceStatementOrderKey, NumberMap>;
const ACCOUNT_IS_TOTAL = FINANCE_ACCOUNT_IS_TOTAL as Record<FinanceStatementOrderKey, BoolMap>;
const ACCOUNT_LABEL = FINANCE_ACCOUNT_LABEL as StringMap;
const ACCOUNT_ID_TO_SNAKE = FINANCE_ACCOUNT_ID_TO_SNAKE as StringMap;
const ACCOUNT_ID_ALIAS = FINANCE_ACCOUNT_ID_ALIAS as StringMap;
const ACCOUNT_NAME_TO_SNAKES = FINANCE_ACCOUNT_NAME_TO_SNAKES as NameCandidateMap;

export interface QueryRow {
	period: string;
	acct: string;
	label: string;
	val: number | null;
	ord: number | null;
}


// ── 원시행 → QueryRow (buildSql 의 JS 등가물) ───────────────────────────────────────────────
// DuckDB-WASM 제거: 회사 parquet 은 차트(hyparquet)가 이미 받아 캐시한 raw 행을 재사용해 JS 로 집계.
// SQL(buildSql) 과 비트단위 동등: 분기단독(Q4=연간−Q3누적)·freqClause(연간/누적/BS분기)·ROW_NUMBER 중복제거.
export interface RawFinanceRow {
	sj_div?: unknown;
	fs_div?: unknown;
	reprt_code?: unknown;
	rcept_no?: unknown;
	currency?: unknown;
	bsns_year?: unknown;
	account_id?: unknown;
	account_nm?: unknown;
	account_detail?: unknown;
	thstrm_amount?: unknown;
	thstrm_add_amount?: unknown;
	ord?: unknown;
}
const _s = (v: unknown): string => (v == null ? '' : String(v));
// 숫자 파싱 — SQL num() 동등(콤마 제거 후 DOUBLE, 실패 null).
function _num(v: unknown): number | null {
	if (v == null) return null;
	if (typeof v === 'number') return Number.isFinite(v) ? v : null;
	if (typeof v === 'bigint') return Number(v);
	const text = String(v).replace(/,/g, '').trim();
	if (!text) return null;
	const n = Number(text);
	return Number.isFinite(n) ? n : null;
}
const _int = (v: unknown): number | null => { const n = _num(v); return n == null ? null : Math.trunc(n); };
const _Q: Record<string, string> = { '11013': 'Q1', '11012': 'Q2', '11014': 'Q3', '11011': 'Q4' };
// ORDER BY ord NULLS LAST, acct, period 동등 비교.
const _ordCmp = (a: number | null, b: number | null): number => (a == null ? (b == null ? 0 : 1) : b == null ? -1 : a - b);
const _strCmp = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);
const _sortQ = (out: QueryRow[]): QueryRow[] => out.sort((a, b) => _ordCmp(a.ord, b.ord) || _strCmp(a.acct, b.acct) || _strCmp(a.period, b.period));
const _acct = (r: RawFinanceRow): string => _s(r.account_id) || _s(r.account_nm); // COALESCE(NULLIF(account_id,''), account_nm)
const _detailOk = (d: unknown): boolean => d === '-' || d == null; // (account_detail = '-' OR IS NULL)
// DART: 표준계정코드가 없는 행의 account_id 플레이스홀더. 서로 다른 계정(지분법이익·부의지분법자본변동
// ·유효이자율 이자수익 등)이 같은 값을 공유하므로 계정 식별자로 쓸 수 없다(비식별).
const _UNSTANDARD_ID = '-표준계정코드 미사용-';

// pivotStandalone.repairCfQuarterAmounts와 동일하게 해당 공시의 손익 3개월 금액이
// 현금흐름표에 혼입된 경우만 보정한다. 손익계산서와 포괄손익계산서가 충돌하면 보정하지 않는다.
function _incomeCorrections(rows: RawFinanceRow[], scope: FinanceScope) {
	type Pair = { quarter: number; cumulative: number };
	const pairs = new Map<string, Pair | null>();
	const key = (r: RawFinanceRow) => JSON.stringify([r.bsns_year, r.reprt_code, r.account_id, r.rcept_no, r.currency].map(_s));
	for (const r of rows) {
		if (_s(r.fs_div) !== scope || !['IS', 'CIS'].includes(_s(r.sj_div))) continue;
		if (!['11012', '11014'].includes(_s(r.reprt_code))) continue;
		const id = _s(r.account_id);
		if (!id || id === _UNSTANDARD_ID) continue;
		const quarter = _num(r.thstrm_amount), cumulative = _num(r.thstrm_add_amount);
		if (quarter == null || quarter === 0 || cumulative == null || quarter === cumulative) continue;
		const k = key(r), prev = pairs.get(k);
		if (prev === undefined) pairs.set(k, { quarter, cumulative });
		else if (prev && (prev.quarter !== quarter || prev.cumulative !== cumulative)) pairs.set(k, null);
	}
	return (r: RawFinanceRow, amount: number): number => {
		const pair = pairs.get(key(r));
		return pair?.quarter === amount ? pair.cumulative : amount;
	};
}

// DART 현금흐름표의 당기 열은 연초부터의 누적액이다. 분기 단독액은 동일 연도·계정의
// 직전 분기 누적액이 확인될 때만 계산한다. 보고 순서, 표기명 차이, 0과 결측을 구분한다.
function _cashFlowRows(rows: RawFinanceRow[], freq: FinanceFreq, scope: FinanceScope): QueryRow[] {
	const correct = _incomeCorrections(rows, scope);
	const totals = new Map<string, QueryRow | null>();
	for (const r of rows) {
		if (_s(r.sj_div) !== 'CF' || _s(r.fs_div) !== scope || !_detailOk(r.account_detail)) continue;
		const q = _Q[_s(r.reprt_code)], year = _s(r.bsns_year), label = _s(r.account_nm);
		const amount = _num(r.thstrm_amount);
		if (!q || !year || !label || amount == null || (freq === 'annual' && q !== 'Q4')) continue;
		const acct = r.account_id === _UNSTANDARD_ID ? label : _acct(r);
		const period = freq === 'annual' ? year : year + q;
		const key = period + ' ' + acct;
		const val = correct(r, amount), ord = _int(r.ord);
		const prev = totals.get(key);
		if (prev === null) continue;
		if (prev && prev.val !== val) totals.set(key, null);
		else if (!prev || _ordCmp(ord, prev.ord) < 0) totals.set(key, { period, acct, label, val, ord });
	}
	const out: QueryRow[] = [];
	for (const row of totals.values()) {
		if (row?.val == null) continue;
		if (freq !== 'quarter' || row.period.endsWith('Q1')) {
			out.push(row);
			continue;
		}
		const previous = row.period.slice(0, -1) + (Number(row.period.slice(-1)) - 1);
		const prior = totals.get(previous + ' ' + row.acct)?.val;
		if (prior != null) out.push({ ...row, val: row.val - prior });
	}
	return _sortQ(out);
}

// 손익 분기 단독 (IS/CIS) · Q1~Q3 당기 3개월, Q4 연간 금액에서 3분기 누적액 차감.
function _quarterStandalone(rows: RawFinanceRow[], kind: FinanceKind, scope: FinanceScope): QueryRow[] {
	interface G { acct: string; label: string; yr: string; ord: number | null; q1: number | null; q2: number | null; q3: number | null; yr_amt: number | null; q3cum: number | null; }
	const keepMax = (cur: number | null, v: number | null): number | null => (v == null ? cur : cur == null ? v : Math.max(cur, v));
	const groups = new Map<string, G>();
	for (const r of rows) {
		if (_s(r.sj_div) !== kind || _s(r.fs_div) !== scope) continue;
		if (r.account_nm == null || !_detailOk(r.account_detail)) continue;
		const acct = _acct(r), label = _s(r.account_nm), yr = _s(r.bsns_year);
		// 그룹 키. 표시명(account_nm)은 연간(11011)과 분기(11012~14) 사이에서 표류한다(예 한라IMS 매출액:
		// 연간 '매출액' vs 분기 '수익(매출액)', account_id 는 둘 다 ifrs-full_Revenue). 표시명을 키에 넣으면
		// 연간행과 Q3누적행이 다른 그룹으로 갈라져 Q4(연간 빼기 Q3누적)가 양쪽 다 결측이 된다. 그래서 실
		// account_id 가 있으면 그것 + 연도로만 묶어 표류를 흡수한다(pivot 이 byAcct 병합하는 것과 정합).
		// 단 '-표준계정코드 미사용-' 플레이스홀더·빈 id 는 서로 다른 계정이 공유하므로(비식별) 이름까지
		// 키에 포함해 분리 유지한다.
		const idKey = _s(r.account_id);
		const key = idKey && idKey !== _UNSTANDARD_ID ? `${acct} ${yr}` : `${acct} ${label} ${yr}`;
		let g = groups.get(key);
		if (!g) { g = { acct, label, yr, ord: null, q1: null, q2: null, q3: null, yr_amt: null, q3cum: null }; groups.set(key, g); }
		const o = _int(r.ord);
		if (o != null) g.ord = g.ord == null ? o : Math.min(g.ord, o); // MIN(ord)
		const amt = _num(r.thstrm_amount);
		switch (_s(r.reprt_code)) {
			case '11013': g.q1 = keepMax(g.q1, amt); break;
			case '11012': g.q2 = keepMax(g.q2, amt); break;
			case '11014': g.q3 = keepMax(g.q3, amt); g.q3cum = keepMax(g.q3cum, _num(r.thstrm_add_amount)); break;
			case '11011': g.yr_amt = keepMax(g.yr_amt, amt); break;
		}
	}
	const out: QueryRow[] = [];
	for (const g of groups.values()) {
		if (g.q1 != null) out.push({ period: `${g.yr}Q1`, acct: g.acct, label: g.label, val: g.q1, ord: g.ord });
		if (g.q2 != null) out.push({ period: `${g.yr}Q2`, acct: g.acct, label: g.label, val: g.q2, ord: g.ord });
		if (g.q3 != null) out.push({ period: `${g.yr}Q3`, acct: g.acct, label: g.label, val: g.q3, ord: g.ord });
		if (g.yr_amt != null && g.q3cum != null) out.push({ period: `${g.yr}Q4`, acct: g.acct, label: g.label, val: g.yr_amt - g.q3cum, ord: g.ord });
	}
	return _sortQ(out);
}

// 연간 / 누적(YTD) / BS분기 — freqClause + (period,acct) ROW_NUMBER 중복제거(account_detail='-' 우선·ord NULLS LAST).
function _freqPivot(rows: RawFinanceRow[], kind: FinanceKind, freq: FinanceFreq, scope: FinanceScope): QueryRow[] {
	const isBs = kind === 'BS';
	const periodOf = (r: RawFinanceRow): string | null => {
		if (freq === 'annual') return _s(r.bsns_year);
		const q = _Q[_s(r.reprt_code)];
		return q ? `${_s(r.bsns_year)}${q}` : null;
	};
	const amountOf = (r: RawFinanceRow): number | null =>
		freq === 'cumulative' && !isBs ? (_s(r.reprt_code) === '11011' ? _num(r.thstrm_amount) : _num(r.thstrm_add_amount)) : _num(r.thstrm_amount);
	const reprtOk = (rc: string): boolean => (freq === 'annual' ? rc === '11011' : _Q[rc] != null);
	const best = new Map<string, { row: QueryRow; prio: number; ord: number | null }>();
	for (const r of rows) {
		if (_s(r.sj_div) !== kind || _s(r.fs_div) !== scope) continue;
		if (r.account_nm == null || !reprtOk(_s(r.reprt_code))) continue;
		const val = amountOf(r);
		if (val == null) continue;
		const period = periodOf(r);
		if (period == null) continue;
		const acct = _acct(r), ord = _int(r.ord);
		const prio = _detailOk(r.account_detail) ? 0 : 1;
		const key = `${period} ${acct}`;
		const cur = best.get(key);
		if (!cur || prio < cur.prio || (prio === cur.prio && _ordCmp(ord, cur.ord) < 0)) {
			best.set(key, { row: { period, acct, label: _s(r.account_nm), val, ord }, prio, ord });
		}
	}
	return _sortQ([...best.values()].map((x) => x.row));
}

/** raw 행 → QueryRow[] (buildSql 의 JS 등가물). 분기단독은 BS 제외(BS 분기는 시점잔액이라 freqClause). */
export function queryRowsFromRaw(rows: RawFinanceRow[], kind: FinanceKind, freq: FinanceFreq, scope: FinanceScope): QueryRow[] {
	if (kind === 'CF') return _cashFlowRows(rows, freq, scope);
	if (freq === 'quarter' && kind !== 'BS') return _quarterStandalone(rows, kind, scope);
	return _freqPivot(rows, kind, freq, scope);
}

const ACCOUNT_PREFIX_RE = /^(?:ifrs-full_|ifrs_|dart_|ifrs-smes_)/;
const UNKNOWN_ORDER_BASE = 1_000_000;

function statementOrderKey(kind?: FinanceKind): FinanceStatementOrderKey | null {
	if (kind === 'BS' || kind === 'CF') return kind;
	if (kind === 'IS' || kind === 'CIS') return 'IS';
	return null;
}

function stripAccountPrefix(accountId: string): string {
	return accountId.replace(ACCOUNT_PREFIX_RE, '');
}

function orderMap(kind?: FinanceKind): Record<string, number> | null {
	const key = statementOrderKey(kind);
	return key ? ACCOUNT_ORDER[key] : null;
}

function depthMap(kind?: FinanceKind): Record<string, number> | null {
	const key = statementOrderKey(kind);
	return key ? ACCOUNT_DEPTH[key] : null;
}

function accountDepthFromSnake(snake: string, kind?: FinanceKind): number | null {
	return (
		depthMap(kind)?.[snake] ??
		ACCOUNT_DEPTH.BS[snake] ??
		ACCOUNT_DEPTH.IS[snake] ??
		ACCOUNT_DEPTH.CF[snake] ??
		null
	);
}

function isTotalMap(kind?: FinanceKind): Record<string, boolean> | null {
	const key = statementOrderKey(kind);
	return key ? ACCOUNT_IS_TOTAL[key] : null;
}

function accountIsTotalFromSnake(snake: string, kind?: FinanceKind): boolean {
	return (
		isTotalMap(kind)?.[snake] ??
		ACCOUNT_IS_TOTAL.BS[snake] ??
		ACCOUNT_IS_TOTAL.IS[snake] ??
		ACCOUNT_IS_TOTAL.CF[snake] ??
		false
	);
}

function firstOrderedCandidate(candidates: readonly string[] | undefined, order: Record<string, number> | null): string | null {
	if (!candidates?.length) return null;
	if (!order) return candidates[0] ?? null;
	let best: string | null = null;
	let bestOrder = Number.POSITIVE_INFINITY;
	for (const snake of candidates) {
		const candidateOrder = order[snake];
		if (candidateOrder == null || candidateOrder >= bestOrder) continue;
		best = snake;
		bestOrder = candidateOrder;
	}
	return best ?? candidates[0] ?? null;
}

export function accountSnake(accountId: string, label = '', kind?: FinanceKind): string | null {
	const order = orderMap(kind);
	const stripped = stripAccountPrefix(accountId || '');
	const idSnake = stripped ? ACCOUNT_ID_TO_SNAKE[stripped] : undefined;
	if (idSnake && (!order || order[idSnake] != null)) return idSnake;

	const labelSnake = firstOrderedCandidate(ACCOUNT_NAME_TO_SNAKES[label], order);
	if (labelSnake && (!order || order[labelSnake] != null)) return labelSnake;

	// 최저 우선순위 — 직접 id·name 둘 다 실패 시에만 alias-follow(예: Revenue→sales). name 이 맞는
	// 케이스(Equity→자본총계→stockholders_equity)는 이미 위에서 반환되어 여기 도달 안 함.
	const aliasSnake = stripped ? ACCOUNT_ID_ALIAS[stripped] : undefined;
	if (aliasSnake && (!order || order[aliasSnake] != null)) return aliasSnake;

	return idSnake ?? labelSnake ?? aliasSnake ?? null;
}

// 들여쓰기 깊이(순수 구조) — IS 본류(매출액~당기순이익) 균일 1, 리프 2+. 원천은 Python 과 같은 account SSOT mirror.
export function accountDepth(accountId: string, label = '', kind?: FinanceKind): number {
	const snake = accountSnake(accountId, label, kind);
	if (!snake) return 2;
	return accountDepthFromSnake(snake, kind) ?? 2;
}

// 총계 강조(굵게+상단보더) 여부 — depth(들여쓰기)와 분리된 emphasis 신호. snakeId 명시 SSOT mirror.
// IS 당기순이익/총포괄손익은 depth 1 이어도 true, BS 자산·부채·자본총계는 depth 0 + true.
export function accountIsTotal(accountId: string, label = '', kind?: FinanceKind): boolean {
	const snake = accountSnake(accountId, label, kind);
	if (!snake) return false;
	return accountIsTotalFromSnake(snake, kind);
}

// 표시 라벨 — 엔진 panel 과 동일한 표준 한글명(snakeId→korName SSOT mirror). account_id/account_nm 의
// as-reported 표류(수익(매출액)/매출액/영업수익)를 표준명으로 통일. 미해결(매핑 없음)은 as-reported 원문 유지.
export function accountLabel(accountId: string, label = '', kind?: FinanceKind): string {
	const snake = accountSnake(accountId, label, kind);
	const std = snake ? ACCOUNT_LABEL[snake] : undefined;
	return std || label || accountId;
}

export function accountDisplayOrder(accountId: string, label: string, kind: FinanceKind, rawOrd: number | null): number {
	const snake = accountSnake(accountId, label, kind);
	const order = snake ? orderMap(kind)?.[snake] : null;
	if (order != null) return order;
	return UNKNOWN_ORDER_BASE + (rawOrd ?? Number.MAX_SAFE_INTEGER);
}

// 최신좌측 정렬 — "YYYY"/"YYYYQn" 문자열 내림차순.
const sortPeriodsDesc = (ps: string[]): string[] => [...ps].sort((a, b) => (a < b ? 1 : a > b ? -1 : 0));

// 같은 label 의 account_id 변종을 **기간 비충돌**끼리 병합 — era-drift 동의어 태그(매출액 태그가 연도마다 바뀜)는
// 한 행으로, 매 기간 공존하는 동명(BS 의 '기타'×N, 부모 다름)은 분리 유지(기간 겹침). 엔진 snakeId 정규화의
// 경량 근사(as-reported 충실). 충돌(같은 기간 두 값) 시 병합 안 함.
export function mergeDriftVariants(rawRows: FinanceStmtRow[]): FinanceStmtRow[] {
	const byLabel = new Map<string, FinanceStmtRow[]>();
	for (const r of rawRows) {
		const g = byLabel.get(r.label);
		if (g) g.push(r);
		else byLabel.set(r.label, [r]);
	}
	const out: FinanceStmtRow[] = [];
	for (const group of byLabel.values()) {
		const slots: FinanceStmtRow[] = [];
		for (const r of group) {
			const keys = Object.keys(r.values);
			const slot = slots.find((s) => !keys.some((p) => p in s.values)); // 기간 비충돌 슬롯
			if (slot) {
				for (const [p, v] of Object.entries(r.values)) slot.values[p] = v;
				slot.ord = Math.min(slot.ord, r.ord);
			} else {
				slots.push({ ...r, values: { ...r.values } });
			}
		}
		out.push(...slots);
	}
	return out.sort((a, b) => a.ord - b.ord || a.label.localeCompare(b.label, 'ko-KR'));
}

export function pivot(rows: QueryRow[], kind: FinanceKind, scope: FinanceScope, freq: FinanceFreq): FinanceStatement {
	const periods = sortPeriodsDesc([...new Set(rows.map((r) => r.period))]);
	const byAcct = new Map<string, FinanceStmtRow>();
	for (const r of rows) {
		let row = byAcct.get(r.acct);
		const displayOrd = accountDisplayOrder(r.acct, r.label, kind, r.ord);
		if (!row) {
			row = {
				accountId: r.acct,
				label: accountLabel(r.acct, r.label, kind),
				ord: displayOrd,
				depth: accountDepth(r.acct, r.label, kind),
				isTotal: accountIsTotal(r.acct, r.label, kind),
				values: {}
			};
			byAcct.set(r.acct, row);
		}
		row.ord = Math.min(row.ord, displayOrd);
		row.values[r.period] = r.val;
	}
	return { kind, scope, freq, periods, rows: mergeDriftVariants([...byAcct.values()]), unit: 'KRW' };
}

// ── 자본변동표(SCE) matrix ── 변동유형(행) × 자본구성요소(열), 기간별. account_detail 경로 끝 = 자본구성요소.
// '연결재무제표/재무제표 [member]' = 자본총계. account×period 1D 로는 2D 행렬을 표현 못 해 전용.
export function sceComponent(detail: string | null): string {
	if (!detail) return '기타';
	let last = detail.split('|').pop()?.trim() ?? '기타';
	last = last.replace(/\s*\[(구성요소|member)\]\s*$/u, '').trim();
	return last === '연결재무제표' || last === '재무제표' ? '자본총계' : last;
}
const SCE_COL_PRIORITY = [
	'자본금', '신종자본증권', '자본잉여금', '주식발행초과금', '기타불입자본', '기타자본', '기타자본구성요소',
	'기타포괄손익누계액', '이익잉여금', '지배기업의 소유주에게 귀속되는 지분', '비지배지분', '자본총계'
];
export interface SceQueryRow {
	period: string;
	label: string;
	comp: string;
	val: number | null;
	ord: number | null;
}
export function buildSceMatrix(rows: SceQueryRow[], scope: FinanceScope): SceMatrixData {
	const periods = sortPeriodsDesc([...new Set(rows.map((r) => r.period))]);
	const components = [...new Set(rows.map((r) => r.comp))].sort((a, b) => {
		const ia = SCE_COL_PRIORITY.indexOf(a),
			ib = SCE_COL_PRIORITY.indexOf(b);
		return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b, 'ko-KR');
	});
	const byPeriod: Record<string, SceRow[]> = {};
	for (const p of periods) {
		const byLabel = new Map<string, SceRow>();
		for (const r of rows) {
			if (r.period !== p) continue;
			let row = byLabel.get(r.label);
			if (!row) {
				row = { label: r.label, ord: r.ord ?? Number.MAX_SAFE_INTEGER, values: {} };
				byLabel.set(r.label, row);
			}
			row.ord = Math.min(row.ord, r.ord ?? Number.MAX_SAFE_INTEGER);
			row.values[r.comp] = r.val;
		}
		byPeriod[p] = [...byLabel.values()].sort((a, b) => a.ord - b.ord || a.label.localeCompare(b.label, 'ko-KR'));
	}
	return { scope, periods, components, byPeriod, unit: 'KRW' };
}
