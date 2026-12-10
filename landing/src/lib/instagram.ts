// 다트랩 인스타그램에 게시한 기업스토리 릴스와 카드뉴스 목록. 첫 화면, 카드뉴스 화면, 기업 페이지가 이 목록을 읽고,
// 목록이 비어 있으면 그 자리를 숨긴다. 인스타그램에 게시를 마친 것만 추가한다(게시 전 영상과 카드뉴스는 넣지 않는다).
// 릴스 표지(9:16)는 static/reels/ 아래에 두고 cover 에 '/reels/<파일 이름>'을 쓴다.
// 카드뉴스 장 그림(4:5, 1080x1350)은 static/cardnews/<slug>/ 아래에 01.jpg 부터 차례로 두고 images 에 그 경로를 쓴다.

export interface PublishedReel {
	/** 종목코드 6자리. 기업 페이지가 이 값으로 그 회사의 릴스를 찾는다. */
	code: string;
	corpName: string;
	/** 릴스 첫 화면의 문장. */
	title: string;
	/** 인스타그램 게시물 주소. */
	url: string;
	/** static 아래 표지 그림 경로. */
	cover: string;
	/** 게시일 YYYY-MM-DD. */
	date: string;
}

export interface PublishedCardNews {
	/** 카드뉴스 화면의 딥링크(/cards?post=<slug>)와 장 그림 폴더 이름. 지난 카드뉴스 slug 와 겹치지 않게 날짜를 앞에 둔다. */
	slug: string;
	/** 종목코드 6자리. 기업 페이지가 이 값으로 그 회사의 카드뉴스를 찾는다. */
	code: string;
	corpName: string;
	/** 첫 장의 문장. */
	title: string;
	/** 인스타그램 설명 글. 빈 줄로 문단을 나눈다. */
	caption: string;
	/** 인스타그램 게시물 주소. */
	url: string;
	/** static 아래 장 그림 경로(첫 장이 표지). */
	images: string[];
	/** 게시일 YYYY-MM-DD. */
	date: string;
}

export const PUBLISHED_REELS: PublishedReel[] = [];

export const PUBLISHED_CARD_NEWS: PublishedCardNews[] = [];

function byDateDesc<T extends { date: string }>(items: T[]): T[] {
	return [...items].sort((a, b) => b.date.localeCompare(a.date));
}

/** 게시일 최신순 릴스 목록. */
export function latestReels(limit = 12): PublishedReel[] {
	return byDateDesc(PUBLISHED_REELS).slice(0, limit);
}

/** 한 회사의 릴스(게시일 최신순). */
export function reelsOf(code: string): PublishedReel[] {
	return byDateDesc(PUBLISHED_REELS).filter((reel) => reel.code === code);
}

/** 게시일 최신순 카드뉴스 목록. */
export function latestCardNews(limit = PUBLISHED_CARD_NEWS.length): PublishedCardNews[] {
	return byDateDesc(PUBLISHED_CARD_NEWS).slice(0, limit);
}

/** 한 회사의 카드뉴스(게시일 최신순). */
export function cardNewsOf(code: string): PublishedCardNews[] {
	return byDateDesc(PUBLISHED_CARD_NEWS).filter((post) => post.code === code);
}

/** slug 로 카드뉴스 한 편을 찾는다. 없으면 null 이다(지난 카드뉴스는 이 목록에 없다). */
export function cardNewsBySlug(slug: string): PublishedCardNews | null {
	return PUBLISHED_CARD_NEWS.find((post) => post.slug === slug) ?? null;
}
