// 빌드할 때 기업 페이지와 블로그 글이 같이 쓰는 회사 자료. 같은 회사 재무는 한 빌드에서 한 번만 받는다.
// 서버 load 에서만 쓴다(미리 만들기 때 한 번 돌고 결과가 HTML 에 들어간다).
import { isKrStockCode, resolveMarket } from '@dartlab/ui-contracts';
import { FINANCE_COLUMNS, type RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { buildAnnualFromRows, loadCompanyFinance, type CompanyAnnualFinance, type CompanyFinance } from '@dartlab/ui-runtime/data/finance/annual';
import { loadJson, type FetchLike } from '@dartlab/ui-runtime/data/dartlabData';
import { readParquetWholeFile } from '@dartlab/ui-runtime/data/parquet/hfRange';
import { originUrl } from '@dartlab/ui-runtime/data/origins/registry';
import { getCompanyCodes } from '$lib/blog/posts';
import { contractToCards } from '$lib/cards/contract';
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

let cards: Promise<CompanyCard[]> | null = null;

/** 게시된 회사 카드뉴스 전부(최신순). hfMedia 목록 한 파일을 빌드에서 한 번만 받고, 실패하면 빈 목록이다. */
export function companyCards(): Promise<CompanyCard[]> {
	cards ??= fetch(originUrl('hfMedia', 'manifests/carousels.json'))
		.then((response) => (response.ok ? (response.json() as Promise<ContractIndex>) : { posts: [] }))
		.then((index) =>
			(index.posts ?? [])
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

/** 기업 페이지가 있는 회사 = 글이 있는 회사와 카드뉴스가 있는 회사를 합친 것. 미리 만들기와 첫 화면 검색이 같이 쓴다. */
export async function companyPageCodes(): Promise<string[]> {
	const codes = new Set(getCompanyCodes());
	for (const card of await companyCards()) codes.add(card.code);
	return [...codes];
}

interface IndustryStatsRow {
	name: string;
	count: number;
	distribution: Record<string, { n: number; p25: number; median: number; p75: number; p90: number }>;
}

/** 업종 지도에서 그 회사가 속한 업종과, 그 업종 안에서 영업이익률이 어디쯤인지. */
export interface IndustryPlace {
	id: string;
	name: string;
	count: number;
	opMargin: { value: number; median: number; compared: number; band: string } | null;
}

let industryStats: Promise<Record<string, IndustryStatsRow> | null> | null = null;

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
	const node = await loadJson<{ ego?: { industry?: string } }>(`map/companies/${code}.json`, { fetchFn });
	const id = node?.ego?.industry;
	if (!id) return null;
	industryStats ??= loadJson<Record<string, IndustryStatsRow>>('map/industryStats.json', { fetchFn });
	const stats = await industryStats;
	// 받기에 실패하면(null) 다음 회사에서 다시 받는다. 실패 하나로 나머지 기업 페이지의 업종 위치가 모두 빠지지 않게 한다.
	if (!stats) industryStats = null;
	const row = stats?.[id];
	if (!row) return null;
	const d = row.distribution?.opMargin;
	return {
		id,
		name: row.name,
		count: row.count,
		opMargin: d && opMargin != null ? { value: opMargin, median: d.median, compared: d.n, band: marginBand(opMargin, d) } : null
	};
}
