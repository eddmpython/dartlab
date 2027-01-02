// 빌드할 때 기업 페이지와 블로그 글이 같이 쓰는 회사 자료. 같은 회사 재무는 한 빌드에서 한 번만 받는다.
// 서버 load 에서만 쓴다(미리 만들기 때 한 번 돌고 결과가 HTML 에 들어간다).
import { isKrStockCode, resolveMarket } from '@dartlab/ui-contracts';
import { FINANCE_COLUMNS, type RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { buildAnnualFromRows, loadCompanyFinance, type CompanyAnnualFinance, type CompanyFinance } from '@dartlab/ui-runtime/data/finance/annual';
import { loadJson, type FetchLike } from '@dartlab/ui-runtime/data/dartlabData';
import { readParquetWholeFile } from '@dartlab/ui-runtime/data/parquet/hfRange';
import { originUrl } from '@dartlab/ui-runtime/data/origins/registry';
import { getCompanyCodes } from '$lib/blog/posts';
import { profiles } from '$lib/companyStudy/companies';
import { ledgerOf } from '$lib/companyStudy/statement';
import { PUBLISHED_CARD_NEWS, PUBLISHED_REELS } from '$lib/instagram';
import { contractToCards, resolveSlideImage } from '$lib/cards/contract';
import type { CarouselCard, CarouselContract, ContractIndex } from '$lib/cards/model';
import type { Currency } from '$lib/report/format';

const finances = new Map<string, Promise<CompanyFinance>>();

/** 한 회사의 연간·분기 재무(억원). 한국 6자리 코드만 받고 같은 빌드 안에서는 한 번만 받는다. */
export function companyFinance(code: string): Promise<CompanyFinance> {
	if (!isKrStockCode(code)) return Promise.resolve({ annual: null, quarterly: null });
	let hit = finances.get(code);
	if (!hit) {
		hit = loadCompanyFinance(code);
		finances.set(code, hit);
	}
	return hit;
}

/** 첫 화면의 결론과 이유를 작성하는 분기별 금액. 받지 못하면 null 이고 화면은 분석 자료에 있는 금액만 쓴다. */
export const companyLedger = (code: string) => readParquetWholeFile<RawRow>(`dart/finance/${code}.parquet`, { columns: FINANCE_COLUMNS }).then((rows) => rows && ledgerOf(rows)).catch(() => null);

/** 기업 페이지의 연간 재무. 값은 한국 회사가 억원, 미국 회사가 억 달러다(둘 다 1억 단위). */
export interface CompanyAnnual {
	annual: CompanyAnnualFinance | null;
	currency: Currency;
}

/**
 * 기업 페이지의 연간 재무. 한국 회사는 블로그 글과 같은 재무(companyFinance)를 나눠 쓰고, 미국 회사는
 * 터미널과 같은 EDGAR 표준 재무(edgar/financeStmt/<티커>.parquet, 한국 재무와 같은 열)를 같은 방법으로 묶는다.
 * 블로그 글의 재무 섹션은 억원 표시라 미국 회사 재무는 기업 페이지에서만 받는다.
 */
export async function companyAnnual(code: string): Promise<CompanyAnnual> {
	const market = resolveMarket(code);
	if (market.market !== 'US' || !market.ticker) return { annual: (await companyFinance(code)).annual, currency: 'KRW' };
	const ticker = market.ticker;
	const rows = await readParquetWholeFile<RawRow>(`edgar/financeStmt/${ticker}.parquet`, { columns: FINANCE_COLUMNS }).catch((e) => {
		console.warn('[company/finance] EDGAR finance parquet load failed', ticker, e);
		return null;
	});
	return { annual: rows?.length ? buildAnnualFromRows(ticker, rows) : null, currency: 'USD' };
}

/** 기업 페이지에 싣는 카드뉴스 한 편. 첫 장들(leadCards)까지 실어 휴대폰에서 바로 넘겨 보게 한다. */
export interface CompanyCard {
	code: string;
	slug: string;
	name: string;
	title: string;
	caption: string;
	pinnedComment: string;
	date: string;
	leadCards: CarouselCard[];
}

let carouselIndex: Promise<CarouselContract[]> | null = null;
let cards: Promise<CompanyCard[]> | null = null;

/** 게시된 카드뉴스 목록(manifests/carousels.json) 전부. 빌드에서 한 번만 받고, 실패하면 빈 목록이다. */
function carousels(): Promise<CarouselContract[]> {
	carouselIndex ??= fetch(originUrl('hfMedia', 'manifests/carousels.json'))
		.then((response) => (response.ok ? (response.json() as Promise<ContractIndex>) : { posts: [] }))
		.then((index) => index.posts ?? [])
		.catch(() => [] as CarouselContract[]);
	return carouselIndex;
}

/** 첫 화면 카드뉴스 줄의 표지 한 장. */
export interface CardCover {
	slug: string;
	name: string;
	date: string;
	line: string;
	image: string | null;
}

/** 첫 화면 카드뉴스 줄. 회사 카드뉴스와 이슈 카드뉴스를 모두 최신순으로 담고, 첫 장 그림과 첫 장 문장을 쓴다. */
export async function cardCovers(limit = 12): Promise<{ total: number; covers: CardCover[] }> {
	const posts = [...(await carousels())].sort((a, b) => (b.date ?? '').localeCompare(a.date ?? ''));
	const covers = posts.slice(0, limit).map((post) => {
		const first = post.slides?.[0];
		const line = (first?.line ?? '').replace(/\[\[|\]\]/g, '').replace(/\s*\n\s*/g, ' ').trim();
		return {
			slug: post.slug,
			name: post.name,
			date: post.date ?? '',
			line: line || post.title || post.name,
			image: resolveSlideImage(first?.image) ?? null
		};
	});
	return { total: posts.length, covers };
}

/** 게시된 회사 카드뉴스 전부(최신순). 이슈 카드뉴스(standalone)는 뺀다. */
export function companyCards(): Promise<CompanyCard[]> {
	cards ??= carousels()
		.then((posts) =>
			posts
				.filter((post: CarouselContract) => !!post.code && !post.standalone)
				.map((post: CarouselContract) => ({
					code: post.code,
					slug: post.slug,
					name: post.name,
					title: post.title ?? '',
					caption: post.caption ?? '',
					pinnedComment: post.pinnedComment ?? '',
					date: post.date ?? '',
					leadCards: contractToCards(post)
				}))
		)
		.catch(() => [] as CompanyCard[]);
	return cards;
}

/**
 * 기업 페이지에는 공시 분석, 글, 카드뉴스, 게시한 릴스 중 하나 이상이 필요합니다.
 * 미리 만들기와 첫 화면 검색이 같이 쓴다. 게시물 설명 글과 카드뉴스 창이 이 기업 페이지로 연결된다.
 */
export async function companyPageCodes(): Promise<string[]> {
	const codes = new Set(getCompanyCodes());
	for (const { code } of profiles) codes.add(code);
	for (const card of await companyCards()) codes.add(card.code);
	for (const item of [...PUBLISHED_CARD_NEWS, ...PUBLISHED_REELS]) codes.add(item.code);
	return [...codes];
}

interface IndustryStatsRow {
	name: string;
	count: number;
	distribution: Record<string, { n: number; p25: number; median: number; p75: number; p90: number }>;
}

/** 산업지도의 공급사 한 곳. */
export interface MapSupplier {
	code: string;
	name: string;
}

/** 업종 지도에서 그 회사가 속한 업종과, 그 업종 안에서 영업이익률이 어디쯤인지, 공급사 앞 5곳과 전체 수. */
export interface IndustryPlace {
	id: string;
	name: string;
	count: number;
	opMargin: { value: number; median: number; compared: number; band: string } | null;
	suppliers: MapSupplier[];
	supplierCount: number;
}

interface MapCompanyNode {
	ego?: { industry?: string };
	suppliers?: { stockCode?: string; corpName?: string }[];
	supplyInsights?: { supplierCount?: number };
}

let industryStats: Promise<Record<string, IndustryStatsRow> | null> | null = null;

/** 산업지도의 업종 수(map/industryStats.json 의 업종 수). 받지 못하면 null. */
export async function industryCount(fetchFn: FetchLike): Promise<number | null> {
	industryStats ??= loadJson<Record<string, IndustryStatsRow>>('map/industryStats.json', { fetchFn });
	const stats = await industryStats;
	if (!stats) industryStats = null;
	return stats ? Object.keys(stats).length : null;
}

function marginBand(value: number, d: IndustryStatsRow['distribution'][string]): string {
	if (value >= d.p90) return '상위 10% 안';
	if (value >= d.p75) return '상위 25% 안';
	if (value >= d.median) return '가운데보다 위';
	if (value >= d.p25) return '가운데보다 아래';
	return '하위 25%';
}

/** 업종 지도(map/companies, map/industryStats)에서 업종 이름과 영업이익률 위치를 고른다. 없으면 null. */
export async function industryPlace(code: string, opMargin: number | null, fetchFn: FetchLike): Promise<IndustryPlace | null> {
	if (!isKrStockCode(code)) return null;
	const node = await loadJson<MapCompanyNode>(`map/companies/${code}.json`, { fetchFn });
	const id = node?.ego?.industry;
	if (!id) return null;
	industryStats ??= loadJson<Record<string, IndustryStatsRow>>('map/industryStats.json', { fetchFn });
	const stats = await industryStats;
	// 받기에 실패하면(null) 다음 회사에서 다시 받는다. 실패 하나로 나머지 기업 페이지의 업종 위치가 모두 빠지지 않게 한다.
	if (!stats) industryStats = null;
	const row = stats?.[id];
	if (!row) return null;
	const d = row.distribution?.opMargin;
	const suppliers = (node?.suppliers ?? [])
		.filter((s): s is { stockCode: string; corpName: string } => !!s.stockCode && !!s.corpName)
		.slice(0, 5)
		.map((s) => ({ code: s.stockCode, name: s.corpName }));
	return {
		id,
		name: row.name,
		count: row.count,
		opMargin: d && opMargin != null ? { value: opMargin, median: d.median, compared: d.n, band: marginBand(opMargin, d) } : null,
		suppliers,
		supplierCount: Math.max(node?.supplyInsights?.supplierCount ?? 0, suppliers.length)
	};
}

let markets: Promise<Record<string, string> | null> | null = null;

const MARKET_LABEL: Record<string, string> = { KOSPI: '코스피', KOSDAQ: '코스닥', 'KOSDAQ GLOBAL': '코스닥', KONEX: '코넥스' };

/** 한국 회사의 상장시장 이름(코스피, 코스닥, 코넥스). 산업지도의 시장 목록(map/markets.json)을 빌드에서 한 번 받는다. */
export async function companyMarket(code: string, fetchFn: FetchLike): Promise<string | null> {
	if (!isKrStockCode(code)) return null;
	markets ??= loadJson<Record<string, string>>('map/markets.json', { fetchFn });
	const table = await markets;
	if (!table) markets = null;
	const raw = table?.[code];
	return raw ? (MARKET_LABEL[raw] ?? null) : null;
}
