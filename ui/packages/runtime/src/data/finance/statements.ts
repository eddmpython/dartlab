// DART 손익계산서와 현금흐름표의 판본 선택과 분기 환산은 상세표, 터미널, 정적 재무표에서 공유한다.
import { matchesAccount, num, Q_BY_CODE, STD_BY_KEY, type Parsed, type RawRow } from './accounts';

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
	// 손익 표준계정만 연결한다. 계정 명칭 유사성으로 원금액을 차감하지 않는다.
	const operating = STD_BY_KEY.operatingIncome!.ids;
	if ((row.sj_div === 'IS' || row.sj_div === 'CIS') && operating.includes(id)
		&& text(row.account_nm).replace(/\([^)]*\)|\s/g, '') === '영업이익') return operating[0]!;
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
function currentSheets(rows: RawFinanceRow[], scope: string, evidence?: Evidence, kind = 'CF'): RawFinanceRow[] {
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
		const undated = batches.length > 1 && batches.some(b => !b.day);
		let active: RawFinanceRow[] = [];
		let prior = '';
		for (const batch of batches.reverse()) {
			const full = batch.rows.every(r => !r.amendment_scope || r.amendment_scope === 'full');
			if (undated || batches.filter(b => b.day === batch.day).length > 1) active = [];
			else if (full) active = batch.rows;
			else if (active.length && prior && batch.day &&
				batch.rows.every(r => r.amendment_scope === 'partial' && r.original_rcept_no === prior && r.account_id && r.currency === 'KRW')) {
				const key = (r: RawFinanceRow) => JSON.stringify([account(r), r.account_detail]);
				const changed = new Set(batch.rows.map(key));
				active = [...active.filter(r => !changed.has(key(r))), ...batch.rows];
			} else active = [];
			prior = receipt(batch.rows[0]!);
		}
		if (!active.length && evidence) for (const batch of batches) for (const row of batch.rows) {
			if (row.sj_div !== kind) continue;
			const q = Q_BY_CODE[text(row.reprt_code)];
			if (q) evidence.set(`${row.bsns_year}Q${q} ${account(row)}`, { reason: 'ambiguous_filing', receipts: [] });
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
	return cashFromSheets(currentSheets(rows, scope, evidence), evidence);
}

function cashFromSheets(selected: RawFinanceRow[], evidence?: Evidence): Parsed[] {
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
		point.quarter = point.q === 1 ? point.amt : comparable ? point.amt - comparable.amt : null;
		evidence?.set(key, {
			reason: point.quarter == null ? 'missing_comparable_prior' : foreign ? 'foreign_currency' : null,
			receipts: [point.receipt, comparable?.receipt ?? ''].filter(Boolean)
		});
		// 원화 표에는 외화 금액을 표시하지 않는다.
		if (!foreign) result.push(point);
	}
	return result;
}

// 손익의 당기 열은 1~3분기 3개월, 사업보고서는 연간이다. 공시 누적액과 분기액을 독립 보존한다.
type Income = Parsed & { cumulative: number | null; current: number | null; receipt: string };

function incomeFromSheets(selected: RawFinanceRow[], evidence?: Evidence, kind?: string): Income[] {
	const series = new Map<string, Map<number, Income | null>>();
	for (const row of selected) {
		const sj = text(row.sj_div);
		if (sj !== 'IS' && sj !== 'CIS') continue;
		const year = Number(row.bsns_year), q = Q_BY_CODE[text(row.reprt_code)];
		const id = account(row), nm = text(row.account_nm), detail = text(row.account_detail);
		if (!q || !Number.isInteger(year) || year <= 0 || !nm || (detail && detail !== '-')) continue;
		const current = num(row.thstrm_amount);
		const cumulative = q === 4 ? current : num(row.thstrm_add_amount) ?? (q === 1 ? current : null);
		const amt = current ?? cumulative;
		const trace = sj === kind ? evidence : undefined;
		const cell = `${year}Q${q} ${id}`;
		if (amt == null) {
			if (!trace?.has(cell)) trace?.set(cell, { reason: 'missing_amount', receipts: [receipt(row)].filter(Boolean) });
			continue;
		}
		const key = JSON.stringify([year, sj, id]);
		let periods = series.get(key);
		if (!periods) series.set(key, periods = new Map());
		const prior = periods.get(q);
		if (prior === null) continue;
		const ord = num(row.ord) ?? Number.MAX_SAFE_INTEGER;
		if (text(row.currency) !== 'KRW' || (prior && (prior.current !== current || prior.cumulative !== cumulative))) {
			periods.set(q, null);
			const reason = prior ? 'ambiguous_filing' : text(row.currency) ? 'foreign_currency' : 'missing_currency';
			trace?.set(cell, { reason, receipts: [receipt(row)].filter(Boolean) });
		} else if (!prior || ord < prior.ord || (ord === prior.ord && nm < prior.nm)) {
			periods.set(q, { sj, year, q, id: text(row.account_id) === unstandard ? unstandard : id, nm, detail, ord, amt, current, cumulative, receipt: receipt(row), currency: 'KRW' });
		}
	}
	const result: Income[] = [];
	for (const periods of series.values()) {
		for (const point of periods.values()) {
			if (!point) continue;
			const { q, current, cumulative } = point;
			const prior = periods.get(q - 1);
			const previous = prior?.cumulative;
			// 누적액만 제공된 손익은 직전 분기와 비교할 수 있는 경우에만 환산한다.
			if (q === 1) point.quarter = current ?? cumulative;
			else if (q < 4 && current != null && current !== cumulative) point.quarter = current;
			else point.quarter = cumulative != null && previous != null ? cumulative - previous : null;
			if (point.sj === kind && evidence) {
				const subtracted = q > 1 && (q === 4 || current == null || current === cumulative) && point.quarter != null;
				evidence.set(`${point.year}Q${q} ${point.id === unstandard ? point.nm : point.id}`, {
					reason: point.quarter == null ? 'missing_comparable_prior' : null,
					receipts: [point.receipt, subtracted ? prior?.receipt ?? '' : ''].filter(Boolean)
				});
			}
			result.push(point);
		}
	}
	return result;
}

const OWNERS_SHARES = [
	{ whole: STD_BY_KEY.netIncome!, owners: STD_BY_KEY.ownersNetIncome!, minority: 'ifrs-full_ProfitLossAttributableToNoncontrollingInterests' },
	{ whole: STD_BY_KEY.equity!, owners: STD_BY_KEY.ownersEquity!, minority: 'ifrs-full_NoncontrollingInterests' }
];

/**
 * 지배주주 몫을 표준계정코드 없이 적은 보고서에 지배주주 행을 지정한다. 같은 이름의 행이 순이익과 총포괄손익에 반복되므로
 * 비지배지분과 합쳐 전체 금액이 되는 행을 선택한다(이글루). 비지배지분만 적은 보고서는 전체 금액에서 차감한다.
 */
function labelOwners(rows: RawFinanceRow[]): RawFinanceRow[] {
	const code = (r: RawFinanceRow) => text(r.account_id).replace(/^ifrs_/, 'ifrs-full_');
	const amount = (r: RawFinanceRow) => num(r.thstrm_add_amount) ?? num(r.thstrm_amount);
	const reports = new Map<string, RawFinanceRow[]>();
	for (const row of rows) {
		if (amount(row) == null || !['', '-'].includes(text(row.account_detail))) continue;
		const key = `${row.bsns_year}-${row.reprt_code}-${row.sj_div === 'BS'}`;
		const report = reports.get(key);
		if (report) report.push(row);
		else reports.set(key, [row]);
	}
	const labeled = new Map<RawFinanceRow, string>(), added: RawFinanceRow[] = [];
	for (const report of reports.values()) {
		const { whole, owners, minority } = OWNERS_SHARES[report[0]!.sj_div === 'BS' ? 1 : 0]!;
		if (report.some((r) => owners.ids.includes(code(r)))) continue;
		const total = report.find((r) => whole.ids.includes(code(r))) ?? report.find((r) => matchesAccount(whole, code(r), text(r.account_nm)));
		if (!total) continue;
		const shares = report.filter((r) => text(r.account_nm).includes('지배') && !/포괄|계속|중단/.test(text(r.account_nm)) && !/^(?:ifrs|dart)/.test(code(r)));
		const others = report.filter((r) => code(r) === minority || (shares.includes(r) && text(r.account_nm).includes('비지배')));
		const sum = amount(total)!;
		const named = report.find((r) => owners === STD_BY_KEY.ownersNetIncome && text(r.account_nm).replace(/\s/g, '') === '지배기업소유주지분순이익');
		let best: { row: RawFinanceRow; gap: number } | null = named ? { row: named, gap: 0 } : null;
		for (const row of named ? [] : shares) for (const other of others) {
			const gap = Math.abs(amount(row)! + amount(other)! - sum);
			if (!others.includes(row) && gap <= Math.abs(sum) * 0.01 && (!best || gap < best.gap)) best = { row, gap };
		}
		const stated = others.find((r) => code(r) === minority);
		const rest = (a: unknown, b: unknown) => (num(a) != null && num(b) != null ? num(a)! - num(b)! : null);
		if (best) labeled.set(best.row, owners.ids[0]!);
		else if (stated) added.push({
			...stated, account_id: owners.ids[0], account_nm: owners.key,
			thstrm_amount: rest(total.thstrm_amount, stated.thstrm_amount), thstrm_add_amount: rest(total.thstrm_add_amount, stated.thstrm_add_amount)
		});
	}
	return [...rows.map((r) => (labeled.has(r) ? { ...r, account_id: labeled.get(r) } : r)), ...added];
}

export function dartIncome(rows: RawFinanceRow[], scope: string, evidence?: Evidence, kind?: string): Income[] {
	return incomeFromSheets(currentSheets(rows, scope, evidence, kind), evidence, kind);
}

// 재무표와 차트의 손익 출처와 현금흐름 기준을 일치시킨다.
export function parseScope(rows: RawRow[], fs: string, dart = true): Parsed[] {
	const selected = dart ? currentSheets(rows, fs) : [];
	const out: Parsed[] = [...cashFromSheets(selected), ...incomeFromSheets(labelOwners(selected.filter((r) => r.sj_div !== 'CF')))];
	const rest = rows.filter((r) => r.fs_div === fs && (!dart || r.sj_div === 'BS'));
	for (const r of dart ? labelOwners(rest) : rest) {
		const sj = text(r.sj_div);
		const q = Q_BY_CODE[String(r.reprt_code || '')];
		const year = Number(r.bsns_year);
		const amt = num(r.thstrm_amount);
		if (!q || !Number.isFinite(year) || amt == null) continue;
		out.push({
			sj,
			year,
			q,
			id: String(r.account_id || ''),
			nm: String(r.account_nm || ''),
			detail: String(r.account_detail || ''),
			ord: num(r.ord) ?? Number.MAX_SAFE_INTEGER,
			amt
		});
	}
	return out;
}
