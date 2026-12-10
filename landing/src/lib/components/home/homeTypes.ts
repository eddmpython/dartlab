// 첫 화면 부품이 같이 쓰는 자료 모양. 서버(+page.server.ts)가 빌드할 때 이 모양으로 골라 넣는다.

/** 숫자가 크게 변한 회사 한 곳(map/movers.json 의 한 줄에서 첫 화면이 쓰는 값만). */
export interface MoverEntry {
	stockCode: string;
	corpName: string;
	industryName: string;
	roeDelta: number | null;
	revenueYoyPct: number | null;
	debtRatio: number | null;
	debtRatioDelta: number | null;
}

/** 숫자가 크게 변한 회사의 탭 하나(수익성 개선, 매출 급증 같은). */
export interface MoverTab {
	key: string;
	label: string;
	entries: MoverEntry[];
}

/** 첫 화면 글 카드 한 장. */
export interface ShelfPost {
	slug: string;
	title: string;
	date: string;
	categoryLabel: string;
	corpName?: string;
	cardPreview: string;
	cardPreviewWebp?: string;
}

/** 글 찾기의 분류 하나와 그 분류 최신 글. */
export interface PostShelf {
	id: string;
	label: string;
	href: string;
	count: number;
	posts: ShelfPost[];
}

/** 오늘의 주요 공시 한 줄. */
export interface HomeFiling {
	rceptNo: string;
	stockCode: string;
	corpName: string;
	category: string;
	color: string;
	name: string;
	corrected: boolean;
	url: string;
}

/** 오늘의 주요 공시 묶음. date 는 가장 최근 공시 날짜(YYYY-MM-DD). */
export interface HomeFilings {
	date: string;
	total: number;
	rows: HomeFiling[];
}

/** 2026-07-13 을 7월 13일로 쓴다. */
export function shortDate(iso: string | null | undefined): string {
	const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? '');
	return m ? `${Number(m[2])}월 ${Number(m[3])}일` : '';
}

/** 자산 경로(/blog/...)에 사이트 base 를 붙인다. 이미 주소면 그대로. */
export function assetUrl(base: string, path: string): string {
	return /^https?:\/\//i.test(path) ? path : `${base}${path}`;
}
