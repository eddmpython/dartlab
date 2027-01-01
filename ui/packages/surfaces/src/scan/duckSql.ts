/**
 * Scan Studio · DuckDB-WASM 접근과 회사 한 곳의 조회(재무 시계열, 공시 변경).
 * 전 종목 가격·밸류에이션·변경 건수는 여기서 계산하지 않는다(landing 의 scanRuntime·priceRuntime·changesRuntime).
 */

// duckdb 접근은 셸이 주입한다 · surfaces(vanilla svelte)는 SvelteKit/Vite 전용 $lib/data/duckdb
// ($app/environment·@vite-ignore·OPFS)에 직접 결합하지 않는다(viewer financeQuery seam 동형, queryStream/persisted 등
// scan 사용 멤버 포함). landing 컴포지션 루트가 provideScanDuckDb(loadDartDb) 주입. 미주입(또는 기기 제약) = null → 정직 강등.
export interface DartDb {
	readonly persisted: boolean;
	readonly opfsRebuilt: boolean;
	query<T = Record<string, unknown>>(sql: string): Promise<T[]>;
	queryStream<T = Record<string, unknown>>(sql: string): AsyncGenerator<T[], void, void>;
	registerHfParquet(viewName: string, hfPath: string): Promise<void>;
	registerJson(tableName: string, rows: unknown[]): Promise<void>;
	close(): Promise<void>;
}
let scanDuckDbProvider: (() => Promise<DartDb | null>) | null = null;
export function provideScanDuckDb(provider: () => Promise<DartDb | null>): void {
	scanDuckDbProvider = provider;
}
function loadDartDb(): Promise<DartDb | null> {
	return scanDuckDbProvider ? scanDuckDbProvider() : Promise.resolve(null);
}
// SQL 단일인용 escape · 1줄 순수 유틸(옛 $lib/data/duckdb.sqlEscape 인라인 · 결합 절제).
function sqlEscape(value: string): string {
	return value.replace(/'/g, "''");
}

export type DbState = 'idle' | 'loading' | 'ready' | 'unsupported' | 'error';

const num = (v: unknown): number | null => {
	if (v === null || v === undefined) return null;
	const n = Number(v);
	return Number.isFinite(n) ? n : null;
};

/** DuckDB 인스턴스화만. parquet 등록·SQL 은 호출자가 단계별로 진행. */
export async function ensureDuckDb(): Promise<{ db: DartDb | null; state: DbState; error?: string }> {
	console.info('[scan] DuckDB 인스턴스 시작');
	const t0 = performance.now();
	try {
		const db = await loadDartDb();
		if (!db) {
			console.warn('[scan] DuckDB 사용 불가 (iOS Safari 또는 환경 미지원)');
			return { db: null, state: 'unsupported' };
		}
		console.info(`[scan] DuckDB ready (${(performance.now() - t0).toFixed(0)}ms)`);
		return { db, state: 'ready' };
	} catch (err) {
		const message = err instanceof Error ? err.message : String(err);
		console.error('[scan] DuckDB 인스턴스화 예외', err);
		return { db: null, state: 'error', error: message };
	}
}

export interface FinanceYear {
	year: number;
	revenue: number | null;
	opProfit: number | null;
	netIncome: number | null;
	assets: number | null;
	liabilities: number | null;
}

export interface CompanyChange {
	fromPeriod: string;
	toPeriod: string;
	sectionTitle: string;
	changeType: string;
	preview: string | null;
}

/** 한 회사의 5Y 연간 재무 (5 계정). finance-lite.parquet long-form → JS pivot. */
export async function loadFinanceTimeseries(
	db: DartDb,
	stockCode: string
): Promise<FinanceYear[]> {
	try {
		await db.registerHfParquet('financeLite', 'dart/scan/finance-lite.parquet');
		// long-form raw · JS 에서 pivot. 5 계정만 추출.
		const rows = await db.query<{
			bsns_year: number;
			reprt_nm: string;
			account_id: string;
			thstrm_amount: number;
		}>(`
			SELECT
				CAST(bsns_year AS INTEGER) AS bsns_year,
				reprt_nm,
				account_id,
				CAST(thstrm_amount AS DOUBLE) AS thstrm_amount
			FROM financeLite
			WHERE stockCode = '${sqlEscape(stockCode)}'
			  AND account_id IN ('sales', 'operating_profit', 'net_income', 'assets', 'liabilities')
			  AND reprt_nm IN ('연간', '4분기', '사업보고서')
		`);

		// Pivot: year → { revenue, opProfit, netIncome, assets, liabilities }
		const byYear = new Map<number, FinanceYear>();
		for (const r of rows) {
			const y = Number(r.bsns_year);
			if (!Number.isFinite(y)) continue;
			let rec = byYear.get(y);
			if (!rec) {
				rec = {
					year: y,
					revenue: null,
					opProfit: null,
					netIncome: null,
					assets: null,
					liabilities: null
				};
				byYear.set(y, rec);
			}
			const v = num(r.thstrm_amount);
			if (v == null) continue;
			switch (r.account_id) {
				case 'sales':
					rec.revenue = v;
					break;
				case 'operating_profit':
					rec.opProfit = v;
					break;
				case 'net_income':
					rec.netIncome = v;
					break;
				case 'assets':
					rec.assets = v;
					break;
				case 'liabilities':
					rec.liabilities = v;
					break;
			}
		}
		return Array.from(byYear.values()).sort((a, b) => a.year - b.year);
	} catch (err) {
		console.warn('[scan] finance-lite per-company 로드 실패', err);
		return [];
	}
}

/** 한 회사의 최근 공시 변경 N 건. */
export async function loadCompanyChanges(
	db: DartDb,
	stockCode: string,
	limit = 3
): Promise<CompanyChange[]> {
	try {
		await db.registerHfParquet('changes', 'dart/scan/changes.parquet');
		const rows = await db.query<CompanyChange>(`
			SELECT
				fromPeriod,
				toPeriod,
				sectionTitle,
				changeType,
				NULLIF(TRIM(REGEXP_REPLACE(REGEXP_REPLACE(preview, '<[^>]+>', ' ', 'g'), '\\s+', ' ', 'g')), '') AS preview
			FROM changes
			WHERE stockCode = '${sqlEscape(stockCode)}'
			ORDER BY toPeriod DESC, sectionTitle
			LIMIT ${limit}
		`);
		return rows;
	} catch (err) {
		console.warn('[scan] changes per-company 로드 실패', err);
		return [];
	}
}
