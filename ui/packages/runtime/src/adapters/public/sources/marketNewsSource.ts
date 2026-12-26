// 시장 전체 뉴스는 최근 3일의 공개 RSS 파일과 실시간 워커 기사를 합친다.
// 종목별 뉴스와 달리 stock_code 필터 없이 제목과 원문 링크만 표시한다.
import type { MarketNews } from '@dartlab/ui-contracts';
import { moduleFallbackCore, type DataCore } from '../../../data/fetch/request';
import { originConfigured } from '../../../data/origins/registry';

interface NewsRow extends Record<string, unknown> {
	date?: unknown;
	title?: unknown;
	url?: unknown;
	source?: unknown;
}

const COLS = ['date', 'title', 'url', 'source'];
const DAYS = 3;
const CAP = 300; // 렌더 상한 · 최근 윈도우라 무한스크롤 불필요

// core 미주입 경로(레거시/어댑터 무인자 호출) 전용 lazy 폴백 · loadCompanyNews(newsSource) 동형.
const marketCore = moduleFallbackCore();

// pl.Date 컬럼은 hyparquet 가 JS Date 로 준다 · Date/문자열/epoch-days 모두 YYYY-MM-DD 로 정규화.
function toIsoDate(v: unknown): string {
	if (v instanceof Date) return v.toISOString().slice(0, 10);
	const s = String(v ?? '').trim();
	if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
	const n = Number(s);
	if (Number.isFinite(n) && n > 10_000 && n < 100_000) return new Date(n * 86_400_000).toISOString().slice(0, 10);
	return s;
}

// 수집 작업과 동일한 UTC 날짜를 기준으로 오늘부터 역순으로 조회한다.
function recentDays(now: Date, days: number): string[] {
	const out: string[] = [];
	for (let i = 0; i < days; i++) {
		const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - i));
		out.push(d.toISOString().slice(0, 10));
	}
	return out;
}

/** 행 정규화 · 제목·url 필수, url dedup, date 내림차순, CAP. 순수 함수(테스트 대상). */
export function normalizeMarketNews(rows: NewsRow[]): MarketNews[] {
	const seen = new Set<string>();
	const out: MarketNews[] = [];
	for (const r of rows) {
		const url = String(r.url ?? '').trim();
		const title = String(r.title ?? '').trim();
		if (!url || !title || seen.has(url)) continue;
		seen.add(url);
		out.push({ date: toIsoDate(r.date), title, source: String(r.source ?? '').trim(), url });
	}
	out.sort((a, b) => b.date.localeCompare(a.date));
	return out.slice(0, CAP);
}

interface LiveNewsFile extends Record<string, unknown> {
	market?: string;
	items?: NewsRow[];
}

/** marketNewsWorker 라이브 RSS 헤드라인 · 미배선/실패는 []. 워커 응답 {market,asOf,items:[{date,title,source,url}]}. */
function loadLiveMarketNews(c: DataCore, market: string): Promise<NewsRow[]> {
	if (!originConfigured('marketNewsWorker')) return Promise.resolve([]); // 워커 미배선 → HF base 만(코어 호출 생략)
	return c
		.request<LiveNewsFile>({
			origin: 'marketNewsWorker',
			path: market, // marketNewsWorkerUrl 이 ?market= 로 조립
			parse: (r) => (r.ok ? (r.json() as Promise<LiveNewsFile>) : Promise.resolve({} as LiveNewsFile))
		})
		.then((j) => (Array.isArray(j.items) ? j.items : []))
		.catch(() => []);
}

async function loadArchive(c: DataCore, market: string, now: Date): Promise<NewsRow[]> {
	const paths = recentDays(now, DAYS).map((day) => `news/public/rss/${market}/${day}.parquet`);
	// 휴일과 발행 전 날짜를 구분하려면 실제 발행 목록이 필요하다. 요청한 세 경로만 허용한다.
	const published = await c
		.request<string[]>({
			origin: 'hfPathsInfo',
			path: paths.join(','),
			init: { method: 'POST', body: new URLSearchParams(paths.map((path) => ['paths', path])) },
			parse: async (response) => {
				if (!response.ok) throw new Error(`HF paths-info ${response.status}`);
				const files: { type: string; path: string }[] = await response.json();
				return paths.filter((path) => files.some((file) => file.type === 'file' && file.path === path));
			}
		})
		.catch((error) => {
			// 목록 API 장애 시에는 기존의 최근 3일 직접 조회로 복구한다.
			console.warn('[marketNews] 발행 목록 조회 실패', error);
			return paths;
		});

	const perDay = await Promise.all(
		published.map((path) =>
			c.requestParquetWholeFile<NewsRow>({
				origin: 'hf',
				path,
				columns: COLS,
				cacheKey: `news.market:${path}`,
				cache: { scope: 'memory', ttlMs: 10 * 60_000, maxEntries: 8 }
			}).catch((error) => {
				console.warn('[marketNews] 일별 뉴스 조회 실패', path, error);
				return null;
			})
		)
	);
	return perDay.flatMap((rows) => rows ?? []);
}

/** 라이브 기사 우선으로 같은 URL을 한 번만 표시한다. */
export async function loadMarketNews(core?: DataCore, market = 'KR', now: Date = new Date()): Promise<MarketNews[]> {
	const c = marketCore(core);
	const [archive, live] = await Promise.all([loadArchive(c, market, now), loadLiveMarketNews(c, market)]);
	return normalizeMarketNews([...live, ...archive]);
}
