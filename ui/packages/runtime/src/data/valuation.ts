// 국내 회사의 현재가와 PER·PBR. 화면마다 따로 계산하면 같은 회사의 값이 달라지므로 여기 한 곳에 둔다.
//   가격: 정부 시세 요약과 네이버 시세(dart/scan/valuation.parquet) 가운데 더 최신인 쪽. 정부 시세는 하루 늦게 발행된다.
//   배수: 시가총액 ÷ 산업지도가 발행하는 최근 12개월 지배주주순이익과 최신 분기말 지배주주지분.
import { isKrStockCode } from '@dartlab/ui-contracts';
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
	/** 네이버가 발표하는 배당수익률(%). */
	dividendYield?: number | null;
}

/** 산업지도가 회사마다 발행하는 최근 12개월 금액과 최신 분기말 잔액(공시 통화). */
export interface LatestAmounts {
	currency?: string;
	revenue?: number | null;
	netIncome?: number | null;
	ownersNetIncome?: number | null;
	equity?: number | null;
	ownersEquity?: number | null;
}

/** 배수의 분모. 순이익과 자본은 지배주주 몫이다. */
export interface ValueBase {
	revenue: number | null;
	income: number | null;
	equity: number | null;
}

export interface Multiples {
	per: number | null;
	pbr: number | null;
	psr: number | null;
}

/** 업종 분포와 중앙값에서 제외하는 극단값의 경계. 순이익이나 자본이 0 에 가까운 회사의 배수는 수백에서 수만 배가 된다. */
export const PER_MAX = 200;
export const PBR_MAX = 60;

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

/** 국내 시세 요약(map/prices-snapshot.json). 네이버 조회가 더 최신인 종목은 그 가격을 담고, 배당수익률을 더한다. */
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
	const data: Record<string, PriceFields> = {};
	for (const code of new Set([...Object.keys(file.data), ...quotes.keys()])) {
		const quote = quotes.get(code);
		const row: PriceFields = withLatestQuote(file.data[code] ?? {}, quote);
		if (row.currentPrice) data[code] = { ...row, dividendYield: quote?.dividendYield ?? null };
	}
	return { ...file, data };
}

/** 지배주주 몫의 순이익과 자본. 지배주주를 구분하지 않는 회사(별도 재무제표)만 전체 금액이다. */
export function ownersShare(l: LatestAmounts): { income: number | null; equity: number | null } {
	const owners = l.ownersNetIncome != null && l.ownersEquity != null;
	return {
		income: (owners ? l.ownersNetIncome : l.netIncome) ?? null,
		equity: (owners ? l.ownersEquity : l.equity) ?? null
	};
}

/** 산업지도 금액을 배수의 분모로 바꾼다. 외화로 공시하는 회사는 원화 시가총액과 나눌 수 없으므로 null 이다. */
export function valueBase(l: LatestAmounts | null | undefined): ValueBase | null {
	return l?.currency === 'KRW' ? { revenue: l.revenue ?? null, ...ownersShare(l) } : null;
}

/**
 * 시세 요약으로 회사별 PER·PBR·PSR 계산 함수를 만든다.
 *
 * 순이익과 자본에는 우선주 몫이 포함되므로 앞 다섯 자리가 같은 우선주의 시가총액을 합산한다. 적자와 자본잠식은 null 이다.
 */
export function multiplesFrom(
	prices: Record<string, { marketCap?: number | null }>
): (code: string, base: ValueBase | null) => Multiples {
	const caps = new Map<string, number>();
	for (const [code, row] of Object.entries(prices)) {
		const company = code.slice(0, 5);
		if (row.marketCap && isKrStockCode(code)) caps.set(company, (caps.get(company) ?? 0) + row.marketCap);
	}
	return (code, base) => {
		const own = prices[code]?.marketCap;
		const cap = own && (caps.get(code.slice(0, 5)) ?? own);
		const over = (amount: number | null | undefined) => (cap && amount != null && amount > 0 ? cap / amount : null);
		return { per: over(base?.income), pbr: over(base?.equity), psr: over(base?.revenue) };
	};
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
