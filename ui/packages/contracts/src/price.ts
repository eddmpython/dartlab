// 가격 계약 — landing/src/lib/terminal/data/priceSeries.ts 실타입 승격 (단계-0 census A-1).
// KRX raw 행(ISU_CD 등 원어 컬럼)은 어댑터 내부 비밀 — 계약은 정규화 표면만.

export interface Candle {
	t: string; // YYYYMMDD
	o: number;
	h: number;
	l: number;
	c: number;
	v: number;
	r?: number | null; // 기준가 대비 등락률(%) — 수정주가 체이닝용
	tv?: number | null; // 거래대금(원)
}

/** 이어 붙인 주가의 한 구간. from(YYYYMMDD)부터 다음 구간 전날까지 source 가 제공했다. */
export interface PriceSegment {
	source: keyof typeof PRICE_SOURCES;
	from: string;
}

export interface CompanyPrices {
	candles: Candle[]; // 오름차순 · 일자 dedup
	oldestYear: number; // 현재까지 로드한 가장 오래된 연도
	segments: PriceSegment[]; // 오래된 순
}

export const KRX_MIN_YEAR = 2010;

/** 주가 원천의 표시 이름. usHistory(미국 회사별 전체 이력)는 종목마다 둘 중 한 곳에서 받는다. */
export const PRICE_SOURCES = {
	gov: { kr: '금융위원회·한국거래소 (공공데이터포털)', en: 'FSC · KRX (data.go.kr)' },
	naver: { kr: '네이버 금융', en: 'Naver Finance' },
	polygon: { kr: 'Polygon', en: 'Polygon' },
	usHistory: { kr: 'Yahoo Finance·네이버 금융', en: 'Yahoo Finance · Naver Finance' }
};

/** 차트에 실제로 이어 붙인 원천. 두 번째 원천부터는 시작일을 함께 적는다. */
export function priceSourceText(segments: PriceSegment[], lang: 'kr' | 'en'): string {
	return segments
		.map(({ source, from }, i) => {
			const name = PRICE_SOURCES[source][lang];
			const day = `${from.slice(0, 4)}-${from.slice(4, 6)}-${from.slice(6, 8)}`;
			return i === 0 ? name : lang === 'en' ? `${name} from ${day}` : `${day}부터 ${name}`;
		})
		.join(', ');
}

/** 공공누리(KOGL) 출처표시 의무 — gov 주가 데이터를 표시하는 모든 surface 가 노출해야 하는 계약 상수. */
export const GOV_ATTRIBUTION = `출처: ${PRICE_SOURCES.gov.kr}`;

export interface PricePort {
	/** 초기 로드 — 해당 연도부터 현재까지. 미존재 회사는 null. */
	initial(code: string, year: number): Promise<CompanyPrices | null>;
	/** 과거 연도 추가 로드 — 해당 없음은 []. */
	older(code: string, targetYear: number): Promise<Candle[]>;
	/** 메모리에 로드된 캔들 동기 조회 — 미로드는 []. */
	loaded(code: string): Candle[];
	/** gov 일배치 캔들 — 미지원/미존재는 null. */
	govCandles(code: string): Promise<Candle[] | null>;
	/** 전 종목 최근 캔들 묶음 (Map 금지 — JSON-safe). 미지원은 null. */
	govRecent(): Promise<Record<string, Candle[]> | null>;
	// liveQuote 는 단계-4a 에서 livePrice.ts 포트화와 함께 추가 (표면 미실측 — 발명 금지).
}
