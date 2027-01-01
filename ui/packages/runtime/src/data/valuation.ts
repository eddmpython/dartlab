// 국내 회사의 PER·PBR·PSR. 화면마다 따로 계산하면 같은 회사의 값이 달라지므로 여기 한 곳에 둔다.
//   배수: 시가총액(map/prices-snapshot.json) ÷ 산업지도가 발행하는 최근 12개월 지배주주순이익과 최신 분기말 지배주주지분.
import { isKrStockCode } from '@dartlab/ui-contracts';

/** 시세 요약(map/prices-snapshot.json) 행. 모든 값은 기준일 종가로 계산돼 있다. */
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
