// 다트랩 인스타그램에 게시한 기업스토리 릴스 목록. 첫 화면 릴스 줄과 기업 페이지 콘텐츠 칸이 이 목록을 읽고,
// 목록이 비어 있으면 두 곳 모두 릴스 자리를 숨긴다. 게시를 마친 릴스만 추가한다(게시 전 영상은 넣지 않는다).
// 표지 그림(9:16)은 static/reels/ 아래에 두고 cover 에는 '/reels/<파일 이름>'을 쓴다.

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

export const PUBLISHED_REELS: PublishedReel[] = [];

/** 게시일 최신순 릴스 목록. */
export function latestReels(limit = 12): PublishedReel[] {
	return [...PUBLISHED_REELS].sort((a, b) => b.date.localeCompare(a.date)).slice(0, limit);
}

/** 한 회사의 릴스(게시일 최신순). */
export function reelsOf(code: string): PublishedReel[] {
	return latestReels(PUBLISHED_REELS.length).filter((reel) => reel.code === code);
}
