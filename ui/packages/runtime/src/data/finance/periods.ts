import type { FinMode, Num } from '@dartlab/ui-contracts';
import {
	buildGrid,
	calendarQuarter,
	comparedRows,
	fiscalRows,
	isStock,
	latestFinancePeriod,
	num,
	Q_BY_CODE,
	selectFreshestFinanceScope,
	STD_BY_KEY,
	type FinanceScope,
	type Parsed,
	type RawRow
} from './accounts';
import { parseScope } from './statements';

const DIFFERENCES: Record<string, [whole: string, part: string]> = {
	grossProfit: ['revenue', 'costOfSales'],
	nonCurrentAssets: ['assets', 'currentAssets'],
	nonCurrentLiabilities: ['liabilities', 'currentLiabilities']
};

export interface FinancePeriods {
	scope: FinanceScope;
	availScopes: FinanceScope[];
	rows: RawRow[];
	periods: { y: number; q: number }[];
	scopeOf(y: number, q: number): FinanceScope;
	quarterLabel(y: number, q: number): string;
	/** 그 기간의 보고서에 기재된 계정 이름. */
	accountName(key: string, y: number, q: number): string | null;
	amount(mode: FinMode, key: string, y: number, q: number): Num;
	compared(mode: FinMode, key: string, y: number, q: number): { now: number; before: number } | null;
	growth(mode: FinMode, key: string, y: number, q: number): Num;
}

export function share(part: Num | undefined, whole: Num | undefined, scale = 100, digits = 1): Num {
	return part != null && whole != null && whole > 0 ? +((part / whole) * scale).toFixed(digits) : null;
}

function misfiledReports(assets: Map<string, Parsed> | undefined): Set<string> {
	const points = [...(assets?.values() ?? [])].filter((point) => point.amt > 0).sort((a, b) => a.year - b.year || a.q - b.q);
	return new Set(points.filter(({ amt }, i) => {
		const before = points[i - 1]?.amt, after = points[i + 1]?.amt;
		if (after == null) return false;
		return amt >= 500 * after ? before == null || amt >= 500 * before : before != null && amt <= before / 500 && amt <= after / 500;
	}).map((point) => `${point.year}-${point.q}`));
}

export function financePeriods(filings: RawRow[], dart: boolean, requested?: FinanceScope): FinancePeriods | null {
	const { rows: ordered, yearEnd } = dart ? fiscalRows(filings) : { rows: filings, yearEnd: 4 };
	const availScopes = (['CFS', 'OFS'] as const).filter((s) => latestFinancePeriod(ordered, s) != null);
	const latest = selectFreshestFinanceScope(ordered);
	if (!latest) return null;
	const scope = requested && availScopes.includes(requested) ? requested : latest;
	const filing = (r: RawRow): string => `${r.bsns_year}-${Q_BY_CODE[String(r.reprt_code)]}`;
	const consolidated = new Set(ordered.filter((r) => r.fs_div === 'CFS' && num(r.thstrm_amount) != null).map(filing));
	const separate = new Set(scope === 'CFS' && latest === 'CFS' ? ordered.filter((r) => r.fs_div === 'OFS').map(filing).filter((period) => !consolidated.has(period)) : []);
	const scoped = ordered.map((r) => (r.fs_div === 'OFS' && separate.has(filing(r)) ? { ...r, fs_div: scope } : r));

	const every = buildGrid(parseScope(scoped, scope, dart));
	const misfiled = dart ? misfiledReports(every.assets) : new Set<string>();
	const rows = misfiled.size ? scoped.filter((r) => !misfiled.has(filing(r))) : scoped;
	const filed = misfiled.size ? buildGrid(parseScope(rows, scope)) : every;
	const later = buildGrid(dart ? parseScope(comparedRows(rows), scope) : []);
	for (const { capex } of [filed, later]) for (const [period, point] of capex ?? []) {
		if (point.amt < 0) capex!.set(period, { ...point, amt: -point.amt, quarter: point.quarter == null ? point.quarter : -point.quarter });
	}
	const total = (point: Parsed | undefined): Num => (!point ? null : point.q === 4 || point.sj === 'CF' ? point.amt : (point.cumulative ?? null));
	for (const [period, point] of dart ? [...(filed.revenue ?? [])] : []) {
		if ((total(point) ?? 0) >= 0) continue;
		filed.revenue!.delete(period);
		later.revenue?.delete(`${point.year - 1}-${point.q}`);
	}
	for (const [whole, owners] of [['netIncome', 'ownersNetIncome'], ['equity', 'ownersEquity']] as const) for (const period of separate) {
		const [y, q] = period.split('-');
		for (const [grid, at] of [[filed, period], [later, `${Number(y) - 1}-${q}`]] as const) {
			const point = grid[whole]?.get(at);
			if (point && !grid[owners]?.has(at)) grid[owners]?.set(at, { ...point, id: STD_BY_KEY[owners]!.ids[0]! });
		}
	}
	const own = (key: string, y: number, q: number): Num => total(filed[key]?.get(`${y}-${q}`));
	const next = (key: string, y: number, q: number): Num => total(later[key]?.get(`${y}-${q}`));
	const change = (key: string, y: number, q: number): Num => {
		const a = own(key, y, q), b = next(key, y, q);
		return a == null || b == null ? null : a === b ? 0 : (b - a) / Math.max(Math.abs(a), Math.abs(b));
	};
	const restated = (key: string, y: number, q: number): boolean => Math.abs(change(key, y, q) ?? 0) > 0.01;
	const bases = new Map<string, boolean>();
	const usesLater = (y: number, q: number): boolean => {
		const period = `${y}-${q}`;
		let basis = bases.get(period);
		if (basis == null) bases.set(period, (basis = ((): boolean => {
			const whole = own('revenue', y, 4), before = own('revenue', y, q), after = next('revenue', y, q);
			if (whole != null && before != null && after != null && before > whole && after <= whole) return true;
			const key = ['revenue', 'operatingIncome', 'netIncome'].find((k) => restated(k, y, q));
			if (key == null || Math.abs((change(key, y - 1, 4) ?? 0) - (change(key, y - 1, q) ?? 0)) <= Math.abs(change(key, y, q)!) / 2) return false;
			const paceGap = (sum: Num): number => (whole != null && sum != null && sum > 0 ? Math.abs(((whole - sum) * q) / (sum * (4 - q)) - 1) : NaN);
			const first = change('revenue', y, 1);
			return !(first != null && Math.abs(first) <= 0.01 && paceGap(before) < paceGap(after));
		})()));
		return basis;
	};
	const comparable = (key: string, y: number, q: number): Num => {
		const a = own(key, y, q), b = next(key, y, q);
		if (a == null || b == null) return a ?? b;
		const flipped = a !== 0 && Math.abs(a + b) <= Math.max(Math.abs(a), Math.abs(b)) * 0.01;
		return flipped || usesLater(y, q) ? b : a;
	};
	const grid: typeof filed = {};
	for (const [key, points] of Object.entries(filed)) {
		const shown = grid[key] = new Map<string, Parsed>();
		for (const period of new Set([...points.keys(), ...(later[key]?.keys() ?? [])])) {
			const mine = points.get(period), after = later[key]?.get(period), point = (mine ?? after)!;
			const amt = point.q === 4 || isStock(key) ? (after ?? point).amt : point.amt;
			shown.set(period, { ...point, amt, cumulative: mine?.cumulative ?? after?.cumulative, quarter: (point.q < 4 ? after?.quarter : null) ?? mine?.quarter });
		}
		if (!dart || isStock(key)) continue;
		for (const [period, point] of shown) {
			const prior = shown.get(`${point.year}-${point.q - 1}`);
			if (!prior || (key === 'operatingIncome' && (prior.id !== point.id || (!/^(?:ifrs|dart)/.test(point.id) && prior.nm !== point.nm)))) continue;
			const now = point.q === 4 ? (own(key, point.year, 4) ?? next(key, point.year, 4)) : point.quarter == null ? total(point) : null;
			const before = point.q === 4 ? comparable(key, point.year, 3) : total(prior);
			if (now != null && before != null) shown.set(period, { ...point, quarter: now - before });
		}
	}
	for (const points of [grid.assets, grid.liabilities]) for (const [period, point] of points ?? []) if (point.amt === 0) points!.delete(period);

	const keys = new Set(['revenue', 'operatingIncome', 'assets', 'cfOperating', 'netIncome'].flatMap((key) => [...(grid[key]?.keys() ?? [])]));
	const periods = [...keys].map((key) => key.split('-').map(Number)).map(([y = 0, q = 0]) => ({ y, q })).sort((a, b) => a.y - b.y || a.q - b.q);
	if (periods.length === 0) return null;

	const standalone = (key: string, y: number, q: number): Num => {
		if (dart) return grid[key]?.get(`${y}-${q}`)?.quarter ?? null;
		const [year, first, second, third] = [q, 1, 2, 3].map((n) => grid[key]?.get(`${y}-${n}`)?.amt ?? null);
		if (q !== 4 || year == null) return year ?? null;
		return first != null && second != null && third != null ? year - (first + second + third) : null;
	};
	const trailing = (key: string, y: number, q: number): Num => {
		const whole = (year: number): Num => own(key, year, 4) ?? next(key, year, 4);
		if (q === 4) return whole(y);
		if (dart) {
			const now = total(grid[key]?.get(`${y}-${q}`)), before = comparable(key, y - 1, q), full = whole(y - 1);
			const sum = now != null && before != null && full != null ? now + full - before : null;
			return key === 'revenue' && sum != null && sum < now! ? null : sum;
		}
		let sum = 0;
		for (let k = 0; k < 4; k++) {
			const order = 4 * y + q - 1 - k;
			const v = standalone(key, Math.floor(order / 4), (order % 4) + 1);
			if (v == null) return null;
			sum += v;
		}
		return sum;
	};
	const direct = (mode: FinMode, key: string, y: number, q: number): Num =>
		isStock(key) || mode === 'annual' ? (grid[key]?.get(`${y}-${q}`)?.amt ?? null) : mode === 'quarter' ? standalone(key, y, q) : trailing(key, y, q);
	const amount = (mode: FinMode, key: string, y: number, q: number): Num => {
		const v = direct(mode, key, y, q);
		if (v != null || !DIFFERENCES[key]) return v;
		const [whole, part] = DIFFERENCES[key].map((name) => direct(mode, name, y, q));
		return whole != null && part != null ? whole - part : null;
	};

	const compared = (mode: FinMode, key: string, y: number, q: number): { now: number; before: number } | null => {
		const annual = isStock(key) || (q === 4 && mode !== 'quarter'), derived = !annual && (q === 4 || mode === 'ttm');
		const point = filed[key]?.get(`${y}-${q}`), shown = direct(mode, key, y, q);
		const before = annual ? direct('annual', key, y - 1, q) : direct(mode, key, y - 1, q);
		if (shown == null || before == null) {
			const [whole, part] = (DIFFERENCES[key] ?? []).map((name) => compared(mode, name, y, q));
			return whole && part ? { now: whole.now - part.now, before: whole.before - part.before } : null;
		}
		if (derived && restated(key, y - 1, q)) return null;
		return { now: (annual ? point?.amt : derived ? null : point?.quarter) ?? shown, before };
	};

	return {
		scope,
		availScopes,
		rows,
		periods,
		scopeOf: (y, q) => (separate.has(`${y}-${q}`) ? 'OFS' : scope),
		quarterLabel: (y, q) => calendarQuarter(y, q, yearEnd),
		accountName: (key, y, q) => grid[key]?.get(`${y}-${q}`)?.nm ?? null,
		amount,
		compared,
		growth: (mode, key, y, q) => {
			const pair = compared(mode, key, y, q);
			return pair && pair.before !== 0 ? +(((pair.now - pair.before) / Math.abs(pair.before)) * 100).toFixed(1) : null;
		}
	};
}
