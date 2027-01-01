// US(EDGAR 유니버스) 일별 OHLCV. 두 발행 파일을 종목별로 읽어 잇는다.
//   edgar/prices/daily.parquet            전 종목 최근 45일(Polygon 일별, 매일 갱신). 종목 구간만 범위 읽기
//   edgar/prices/company/{ticker}.parquet 회사별 전체 이력(Yahoo, 막히면 네이버). 통파일
// 두 파일은 배당과 분할을 반영한 기준이 다르다. 겹치는 기간은 매일 갱신하는 쪽만 쓰고, 그 이전 이력은 이어지는 날의
// 종가가 같아지도록 맞춘다(joinEdgarCandles). Yahoo 는 429(per-IP)·CORS 라 브라우저가 직접 부르지 않는다.
// close 는 수정주가라 KR 의 등락률 체이닝이 필요 없다(r/tv = null). 표시 변환은 surface 의 candleMath 소관이다.
import type { Candle } from '@dartlab/ui-contracts';
import { moduleFallbackCore, type DataCore } from '../../../data/fetch/request';

const browser = typeof window !== 'undefined';

// publicPricePort 는 어댑터가 createDataCore() 를 주입하지만, core 미주입 경로(레거시)도 안전하게 폴백한다
// (govPriceSource.govCore 동형, lazy 생성). 결과 캐시·in-flight dedup 은 코어가 read 레벨에서 담당.
const edgarCore = moduleFallbackCore();

// bake schema = KR gov company 와 동형(date/o/h/l/c/v). close = 수정주가(Yahoo adjclose).
const EDGAR_PRICE_COLUMNS = ['date', 'open', 'high', 'low', 'close', 'volume'];

interface EdgarPriceRow extends Record<string, unknown> {
	date?: string | number | null;
	open?: number | null;
	high?: number | null;
	low?: number | null;
	close?: number | null;
	volume?: number | null;
}

// date → Candle.t 규약(YYYYMMDD). bake 가 'YYYY-MM-DD'(gather 출력) 든 'YYYYMMDD' 든 대시 제거로 흡수.
function toYmd(v: string | number | null | undefined): string {
	if (v == null) return '';
	return String(v).replace(/-/g, '').slice(0, 8);
}

function rowToCandle(r: EdgarPriceRow): Candle | null {
	const c = Number(r.close);
	const t = toYmd(r.date);
	if (!/^\d{8}$/.test(t) || !Number.isFinite(c) || c <= 0) return null;
	return { t, o: Number(r.open) || c, h: Number(r.high) || c, l: Number(r.low) || c, c, v: Number(r.volume) || 0, r: null, tv: null };
}

/** parquet 행 묶음 → 정규화 캔들(오름차순·일자 dedup). 순수 함수 · 단위 테스트 진입점(네트워크 무관). */
export function parseEdgarPriceRows(rows: EdgarPriceRow[]): Candle[] {
	const out: Candle[] = [];
	for (const r of rows) {
		const k = rowToCandle(r);
		if (k) out.push(k);
	}
	out.sort((a, b) => a.t.localeCompare(b.t));
	const dedup: Candle[] = [];
	let lastT = '';
	for (const k of out) {
		if (k.t === lastT) continue;
		dedup.push(k);
		lastT = k.t;
	}
	return dedup;
}

/** 최근 구간은 daily, 그 이전은 company 를 쓴다. 이전 가격은 겹치는 첫날의 종가 비율로 맞춘다(거래대금은 그대로). */
export function joinEdgarCandles(company: Candle[], daily: Candle[]): Candle[] {
	const first = daily[0]?.t;
	if (!first) return company;
	const closes = new Map(company.map((k) => [k.t, k.c]));
	const joint = daily.find((k) => closes.has(k.t));
	const f = joint ? joint.c / closes.get(joint.t)! : 1;
	const scale = (v: number) => +(v * f).toFixed(4);
	const older = company.filter((k) => k.t < first);
	return [...older.map((k) => ({ ...k, o: scale(k.o), h: scale(k.h), l: scale(k.l), c: scale(k.c), v: k.v / f })), ...daily];
}

/** 전 종목 최근 이력에서 한 종목(오름차순). 아직 발행되지 않았거나 읽지 못하면 []. read 캐시·dedup 은 코어. */
export async function loadEdgarDaily(ticker: string, core?: DataCore): Promise<Candle[]> {
	const t = ticker.trim().toUpperCase();
	if (!browser || !t) return [];
	try {
		const rows = await edgarCore(core).requestParquetRows<EdgarPriceRow>({
			origin: 'hfRange',
			path: 'edgar/prices/daily.parquet',
			// columns 를 주지 않는다. 종목 순으로 정렬된 행 그룹 하나를 통째로 받는 편이 열마다 나눠 받는 것보다 요청이 적다
			// (37MB 시험 파일에서 3회 674KB, 열을 고르면 9회).
			filter: { ticker: { $eq: t } },
			cacheKey: `edgar.prices.daily:${t}`,
			cache: { scope: 'memory', ttlMs: 20 * 60_000, maxEntries: 128 }
		});
		return parseEdgarPriceRows(rows);
	} catch {
		return [];
	}
}

/** 회사별 전체 이력(오름차순). 발행되지 않았거나 읽지 못하면 []. ticker 키(대문자). read 캐시·dedup 은 코어. */
export async function loadEdgarCompany(ticker: string, core?: DataCore): Promise<Candle[]> {
	const t = ticker.trim().toUpperCase();
	if (!browser || !t) return [];
	try {
		// 회사별 파일은 작다(~수백 KB) · HEAD probe 없이 GET 1 회 통파일(핫패스 RTT 최소화).
		const rows = await edgarCore(core).requestParquetWholeFile<EdgarPriceRow>({
			origin: 'hf',
			path: `edgar/prices/company/${t}.parquet`,
			columns: EDGAR_PRICE_COLUMNS,
			cacheKey: `edgar.prices.company:${t}`,
			cache: { scope: 'memory', ttlMs: 20 * 60_000, maxEntries: 128 } // 주가 신선도 · 짧은 TTL(20분)
		});
		return parseEdgarPriceRows(rows ?? []);
	} catch {
		return [];
	}
}
