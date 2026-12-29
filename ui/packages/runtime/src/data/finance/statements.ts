// DART 현금흐름표의 판본 선택과 분기 환산은 상세표, 터미널, 정적 재무표에서 공유한다.
import { num, Q_BY_CODE, type Parsed, type RawRow } from './accounts';

export interface RawFinanceRow {
	amendment_scope?: unknown;
	original_rcept_no?: unknown;
	sj_div?: unknown;
	fs_div?: unknown;
	reprt_code?: unknown;
	rcept_no?: unknown;
	rcept_dt?: unknown;
	currency?: unknown;
	bsns_year?: unknown;
	account_id?: unknown;
	account_nm?: unknown;
	account_detail?: unknown;
	thstrm_amount?: unknown;
	thstrm_add_amount?: unknown;
	ord?: unknown;
}

const text = (v: unknown) => String(v ?? '').trim();
const unstandard = '-표준계정코드 미사용-';

export interface CashEvidence {
	reason: 'ambiguous_filing' | 'missing_amount' | 'missing_comparable_prior' | 'foreign_currency' | 'missing_currency' | null;
	receipts: string[];
}

type Evidence = Map<string, CashEvidence>;

// 2019년 중 변경된 IFRS 접두어만 통일한다. dart, ifrs-smes와 비표준 명칭은 구분한다.
function account(row: RawFinanceRow): string {
	const id = text(row.account_id);
	return id && id !== unstandard ? id.replace(/^ifrs_/, 'ifrs-full_') : text(row.account_nm);
}
const receipt = (row: RawFinanceRow) => text(row.rcept_no).match(/^\d{14}$/)?.[0] ?? '';

function filingDate(row: RawFinanceRow): string | null {
	const day = row.rcept_dt == null
		? /^(\d{8})\d{6}$/.exec(text(row.rcept_no))?.[1]
		: text(row.rcept_dt).replaceAll('-', '');
	if (!day || !/^\d{8}$/.test(day)) return null;
	const iso = `${day.slice(0, 4)}-${day.slice(4, 6)}-${day.slice(6)}`;
	const date = new Date(iso);
	return Number.isFinite(date.getTime()) && date.toISOString().startsWith(iso) ? day : null;
}

// flowEvidence._selectFilingVersions와 동일하게 계정과 통화를 검사하기 전에 시트 전체를 선택한다.
// 최종 접수일 동률이나 순서를 확정할 수 없는 복수 판본은 모두 보류한다.
function currentSheets(rows: RawFinanceRow[], scope: string, evidence?: Evidence): RawFinanceRow[] {
	const sheets = new Map<string, Map<string, { day: string | null; rows: RawFinanceRow[] }>>();
	for (const row of rows) {
		if (row.fs_div !== scope || !['CF', 'IS', 'CIS'].includes(text(row.sj_div))) continue;
		const key = JSON.stringify([row.bsns_year, row.reprt_code, row.sj_div].map(text));
		let versions = sheets.get(key);
		if (!versions) sheets.set(key, versions = new Map());
		const day = filingDate(row);
		const version = JSON.stringify([text(row.rcept_no), day]);
		let batch = versions.get(version);
		if (!batch) versions.set(version, batch = { day, rows: [] });
		batch.rows.push(row);
	}
	const selected: RawFinanceRow[] = [];
	for (const versions of sheets.values()) {
		const batches = [...versions.values()];
		batches.sort((a, b) => (b.day ?? '').localeCompare(a.day ?? ''));
		const latest = batches[0];
		if (!latest) continue;
		if (batches.length > 1 && (batches.some((b) => !b.day) || latest.day === batches[1]?.day)) {
			if (evidence) for (const batch of batches) for (const row of batch.rows) {
				if (row.sj_div !== 'CF') continue;
				const q = Q_BY_CODE[text(row.reprt_code)];
				if (q) evidence.set(`${row.bsns_year}Q${q} ${account(row)}`, { reason: 'ambiguous_filing', receipts: [] });
			}
			continue;
		}
		let active: RawFinanceRow[] = [];
		let prior = '';
		for (const batch of batches.reverse()) {
			const full = batch.rows.every(r => !r.amendment_scope || r.amendment_scope === 'full');
			if (full) active = batch.rows;
			else if (active.length && prior && batch.day && batches.filter(b => b.day === batch.day).length === 1 &&
				batch.rows.every(r => r.amendment_scope === 'partial' && r.original_rcept_no === prior && r.account_id && r.currency === 'KRW')) {
				const key = (r: RawFinanceRow) => JSON.stringify([account(r), r.account_detail]);
				const changed = new Set(batch.rows.map(key));
				active = [...active.filter(r => !changed.has(key(r))), ...batch.rows];
			} else active = [];
			prior = receipt(batch.rows[0]!);
		}
		selected.push(...active);
	}
	return selected;
}

// pivotStandalone.repairCfQuarterAmounts와 동일하게 해당 공시의 손익 3개월 금액이
// 현금흐름표에 혼입된 경우만 보정한다. 손익계산서와 포괄손익계산서가 충돌하면 보정하지 않는다.
function incomeCorrections(rows: RawFinanceRow[]) {
	type Pair = { quarter: number; cumulative: number };
	const pairs = new Map<string, Pair | null>();
	const key = (r: RawFinanceRow) => JSON.stringify([r.bsns_year, r.reprt_code, account(r), r.rcept_no, r.currency].map(text));
	for (const r of rows) {
		if (!['IS', 'CIS'].includes(text(r.sj_div))) continue;
		if (!['11012', '11014'].includes(text(r.reprt_code))) continue;
		const id = text(r.account_id);
		if (!id || id === unstandard) continue;
		const quarter = num(r.thstrm_amount), cumulative = num(r.thstrm_add_amount);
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

export function dartCashFlows(rows: RawFinanceRow[], scope: string, evidence?: Evidence): Parsed[] {
	const selected = currentSheets(rows, scope, evidence);
	const correct = incomeCorrections(selected);
	const totals = new Map<string, (Parsed & { receipt: string }) | null>();
	for (const row of selected) {
		if (row.sj_div !== 'CF' || (row.account_detail != null && row.account_detail !== '-')) continue;
		const year = Number(row.bsns_year), q = Q_BY_CODE[text(row.reprt_code)];
		const nm = text(row.account_nm), amount = num(row.thstrm_amount);
		if (!q || !Number.isInteger(year) || !year || !nm) continue;
		const id = account(row);
		const key = `${year}Q${q} ${id}`;
		if (amount == null) {
			if (!totals.has(key)) evidence?.set(key, { reason: 'missing_amount', receipts: [receipt(row)].filter(Boolean) });
			continue;
		}
		const amt = correct(row, amount), ord = num(row.ord) ?? Number.MAX_SAFE_INTEGER;
		const currency = text(row.currency);
		const prior = totals.get(key);
		if (prior === null) continue;
		if (prior && (prior.amt !== amt || prior.currency !== currency)) {
			totals.set(key, null);
			evidence?.set(key, { reason: 'ambiguous_filing', receipts: [receipt(row)].filter(Boolean) });
		} else if (!prior || ord < prior.ord) {
			totals.set(key, { sj: 'CF', year, q, id, nm, detail: '-', ord, amt, currency, receipt: receipt(row) });
		}
	}
	const result: Parsed[] = [];
	for (const [key, point] of totals) {
		if (!point) continue;
		if (!point.currency) {
			evidence?.set(key, { reason: 'missing_currency', receipts: [point.receipt].filter(Boolean) });
			continue;
		}
		const prior = totals.get(`${point.year}Q${point.q - 1} ${point.id}`);
		const comparable = prior && prior.currency === point.currency ? prior : null;
		const foreign = point.currency && point.currency !== 'KRW';
		point.cashQuarter = point.q === 1 ? point.amt : comparable ? point.amt - comparable.amt : null;
		evidence?.set(key, {
			reason: point.cashQuarter == null ? 'missing_comparable_prior' : foreign ? 'foreign_currency' : null,
			receipts: [point.receipt, comparable?.receipt ?? ''].filter(Boolean)
		});
		// 원화 표에는 외화 금액을 표시하지 않는다.
		if (!foreign) result.push(point);
	}
	return result;
}

// 재무표와 차트의 손익 출처와 현금흐름 기준을 일치시킨다.
export function parseScope(rows: RawRow[], fs: string, dart = true): Parsed[] {
	const incomeSrc = rows.some((r) => (r.fs_div || '') === fs && r.sj_div === 'IS') ? 'IS' : 'CIS';
	const out = dart ? dartCashFlows(rows, fs) : [];
	for (const r of rows) {
		if (r.fs_div !== fs || (dart && r.sj_div === 'CF')) continue;
		const q = Q_BY_CODE[String(r.reprt_code || '')];
		const year = Number(r.bsns_year);
		const amt = num(r.thstrm_amount);
		if (!q || !Number.isFinite(year) || amt == null) continue;
		const sjRaw = String(r.sj_div || '');
		const mk = (sj: string): Parsed => ({
			sj,
			year,
			q,
			id: String(r.account_id || ''),
			nm: String(r.account_nm || ''),
			detail: String(r.account_detail || ''),
			ord: num(r.ord) ?? Number.MAX_SAFE_INTEGER,
			amt
		});
		if (sjRaw === 'CIS') out.push(mk('CIS'));
		if (sjRaw === 'IS' || sjRaw === 'CIS') {
			if (sjRaw !== incomeSrc) continue;
			out.push(mk('IS'));
		} else out.push(mk(sjRaw)); // BS · CF · SCE
	}
	return out;
}
