// 네이버 시세(dart/scan/valuation.parquet)와, 정부 시세 요약에서 더 최신인 가격을 고르는 규칙.
// 정부 시세는 하루 늦게 발행되고 멈출 수도 있다. 화면마다 따로 고르면 같은 회사의 현재가가 달라지므로 여기 한 곳에 둔다.
import { loadJson, type FetchLike } from './dartlabData';
import { readParquetRows } from './parquet/hfRange';

const VALUATION_PATH = 'dart/scan/valuation.parquet';

let valuationPromise: Promise<Map<string, ValuationRuntimeMetrics>> | null = null;

export interface ValuationRuntimeMetrics {
	currentPrice: number | null;
	marketCap: number | null;
	per: number | null;
	pbr: number | null;
	dividendYield: number | null;
	/** 네이버를 조회한 한국 시각(YYYY-MM-DD HH:MM). */
	quotedAt: string;
}

/** 시세 요약 행에서 가격과 함께 바뀌는 값. */
export interface PriceFields {
	currentPrice?: number | null;
	marketCap?: number | null;
	return1m?: number | null;
	return3m?: number | null;
	return1y?: number | null;
	week52High?: number | null;
	week52Low?: number | null;
	/** 가격 기준일(YYYYMMDD). */
	priceUpdated?: string | null;
	/** 네이버 가격을 쓴 행에만 있다. 조회한 한국 시각. */
	priceQuotedAt?: string;
}

interface ValuationRow {
	[key: string]: unknown;
	stockCode?: unknown;
	marketCap?: unknown;
	per?: unknown;
	pbr?: unknown;
	dividendYield?: unknown;
	current?: unknown;
	snapshotAt?: unknown;
}

export async function loadHfValuationMap(
	fetchFn: FetchLike = fetch
): Promise<Map<string, ValuationRuntimeMetrics>> {
	valuationPromise ??= readValuation(fetchFn).catch((err) => {
		valuationPromise = null; // 일시 장애를 세션 내내 기억하지 않는다
		throw err;
	});
	return valuationPromise;
}

export async function loadHfValuationFor(
	stockCode: string,
	fetchFn: FetchLike = fetch
): Promise<ValuationRuntimeMetrics | null> {
	const map = await loadHfValuationMap(fetchFn);
	return map.get(stockCode) ?? null;
}

/** 국내 시세 요약(map/prices-snapshot.json). 네이버 조회가 더 최신인 종목은 그 가격을 담아 돌려준다. */
export async function loadKrPrices<F extends { data: Record<string, PriceFields> }>(
	fetchFn: FetchLike = fetch
): Promise<F | null> {
	const [file, quotes] = await Promise.all([
		loadJson<F>('map/prices-snapshot.json', { fetchFn }),
		loadHfValuationMap(fetchFn).catch((err) => {
			console.warn('[prices] 네이버 시세를 읽지 못해 정부 시세 종가를 쓴다', err);
			return new Map<string, ValuationRuntimeMetrics>();
		})
	]);
	if (!file) return null;
	const rows = Object.entries(file.data).map(([code, row]) => [code, withLatestQuote(row, quotes.get(code))]);
	return { ...file, data: Object.fromEntries(rows) };
}

/**
 * 네이버 조회일이 정부 시세 기준일보다 최신이면 그 가격으로 바꾼다.
 *
 * 수익률과 52주 범위도 같은 가격으로 옮겨 한 행에 서로 다른 날의 값이 섞이지 않게 한다. 그 사이 주식 수가 2% 넘게
 * 바뀌었으면(분할·병합·증자) 이전 가격과 이어지지 않으므로 비운다.
 */
export function withLatestQuote<T extends object>(row: T, quote: ValuationRuntimeMetrics | undefined): T & PriceFields {
	const old: PriceFields = row;
	const price = quote?.currentPrice;
	const day = quote?.quotedAt.slice(0, 10).replaceAll('-', '') ?? '';
	if (!price || (old.currentPrice && day <= (old.priceUpdated ?? ''))) return row;
	const ratio = old.currentPrice ? price / old.currentPrice : NaN;
	const continuous = Math.abs((quote.marketCap ?? NaN) / (old.marketCap ?? NaN) / ratio - 1) < 0.02;
	const carry = (ret?: number | null) =>
		continuous && ret != null ? Math.round(((1 + ret / 100) * ratio - 1) * 10_000) / 100 : null;
	return {
		...row,
		currentPrice: price,
		marketCap: quote.marketCap ?? old.marketCap ?? null,
		return1m: carry(old.return1m),
		return3m: carry(old.return3m),
		return1y: carry(old.return1y),
		week52High: continuous && old.week52High != null ? Math.max(old.week52High, price) : null,
		week52Low: continuous && old.week52Low != null ? Math.min(old.week52Low, price) : null,
		priceUpdated: day,
		priceQuotedAt: quote.quotedAt
	};
}

async function readValuation(fetchFn: FetchLike): Promise<Map<string, ValuationRuntimeMetrics>> {
	const { rows } = await readParquetRows<ValuationRow>(VALUATION_PATH, {
		fetchFn,
		columns: ['stockCode', 'marketCap', 'per', 'pbr', 'dividendYield', 'current', 'snapshotAt']
	});
	const map = new Map<string, ValuationRuntimeMetrics>();
	for (const row of rows) {
		const stockCode = String(row.stockCode ?? '').trim();
		if (!stockCode) continue;
		map.set(stockCode, {
			currentPrice: numberOrNull(row.current),
			marketCap: numberOrNull(row.marketCap),
			per: numberOrNull(row.per),
			pbr: numberOrNull(row.pbr),
			dividendYield: numberOrNull(row.dividendYield),
			quotedAt: koreanTime(row.snapshotAt)
		});
	}
	return map;
}

/** 파일에는 시간대 표시가 없는 UTC 로 저장돼 있다. */
function koreanTime(utc: unknown): string {
	const at = utc instanceof Date ? utc.getTime() : Number(utc);
	return Number.isFinite(at) ? new Date(at + 9 * 3_600_000).toISOString().slice(0, 16).replace('T', ' ') : '';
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
