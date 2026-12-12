// 첫 화면 자료는 빌드할 때 서버에서 골라 HTML 에 넣는다. 화면 코드가 글 목록 모듈을 직접 import 하면
// 전체 목록이 첫 화면 자바스크립트에 다시 실린다. 사이트는 매일 밤과 산업지도 빌드 다음에 다시 만들어져
// 숫자 변화(map/movers.json)와 업종 수는 빌드 자료로 충분하다. 오늘의 공시만 브라우저에서 받는다(TodayFilings).
import { getCategoryGroups, getFeedPage, getStoryStrip, type FeedItem } from '$lib/blog/posts';
import { cardCovers, companyPageCodes, industryCount } from '$lib/server/companyData';
import { loadJson } from '@dartlab/ui-runtime/data/dartlabData';
import type { MoverEntry, MoverTab, PostShelf } from '$lib/components/home/homeTypes';

export const prerender = true;

const MOVER_TABS: { key: string; label: string }[] = [
	{ key: 'profitImprove', label: '수익성 개선' },
	{ key: 'profitDecline', label: '수익성 악화' },
	{ key: 'revenueSpike', label: '매출 급증' },
	{ key: 'revenueDrop', label: '매출 급락' },
	{ key: 'debtStress', label: '부채 부담' }
];

interface MoversFile {
	asOf?: string;
	categories?: Record<string, { entries?: MoverEntry[] }>;
}

function shelfItem(post: FeedItem) {
	return {
		slug: post.slug,
		title: post.title,
		date: post.date,
		categoryLabel: post.categoryLabel,
		corpName: post.corpName,
		cardPreview: post.cardPreview,
		cardPreviewWebp: post.cardPreviewWebp
	};
}

export async function load({ fetch }) {
	const [codes, cards, industries, movers] = await Promise.all([
		companyPageCodes(),
		cardCovers(12),
		industryCount(fetch),
		loadJson<MoversFile>('map/movers.json', { fetchFn: fetch }).catch(() => null)
	]);

	const moverTabs: MoverTab[] = MOVER_TABS.map((tab) => ({
		...tab,
		entries: (movers?.categories?.[tab.key]?.entries ?? []).slice(0, 6).map((e) => ({
			stockCode: e.stockCode,
			corpName: e.corpName,
			industryName: e.industryName,
			roeDelta: e.roeDelta ?? null,
			revenueYoyPct: e.revenueYoyPct ?? null,
			debtRatio: e.debtRatio ?? null,
			debtRatioDelta: e.debtRatioDelta ?? null
		}))
	})).filter((tab) => tab.entries.length > 0);

	const groups = getCategoryGroups();
	const stories = getStoryStrip(12);
	const storyCount = groups.find((group) => group.id === 'company-reports')?.postCount ?? stories.length;

	// 첫 섹션 회사 알약: 기업 페이지가 있는 한국 회사 가운데 기업이야기가 최근인 6곳(같은 회사는 한 번).
	// 넓은 화면에서 한 줄에 들어가는 수다.
	const pageCodes = new Set(codes);
	const storyCompanies: { code: string; name: string }[] = [];
	for (const post of getStoryStrip(60)) {
		const code = post.stockCode;
		if (!code || !post.corpName || !/^\d{6}$/.test(code) || !pageCodes.has(code)) continue;
		if (storyCompanies.some((c) => c.code === code)) continue;
		storyCompanies.push({ code, name: post.corpName });
		if (storyCompanies.length >= 6) break;
	}

	// 글 찾기: '전체'와 분류마다 최신 8편. 분류를 누르면 그 자리에서 바뀐다.
	// '전체'는 바로 위 기업이야기 줄에 이미 보인 글을 빼고 채운다(같은 글이 첫 화면에 두 번 나오지 않게).
	const shownStories = new Set(stories.map((post) => post.slug));
	const shelves: PostShelf[] = [
		{
			id: 'all',
			label: '전체',
			href: '/blog',
			count: groups.reduce((sum, group) => sum + group.postCount, 0),
			posts: [...getFeedPage(1), ...getFeedPage(2), ...getFeedPage(3)]
				.filter((post) => !shownStories.has(post.slug))
				.slice(0, 8)
				.map(shelfItem)
		},
		...groups.map((group) => ({
			id: group.id,
			label: group.label,
			href: `/blog/category/${group.slug}`,
			count: group.postCount,
			posts: group.posts.slice(0, 8).map((post) => shelfItem(post as FeedItem))
		}))
	];

	return {
		companyCodes: codes,
		storyCompanies,
		moversAsOf: movers?.asOf ?? null,
		moverTabs,
		industryCount: industries,
		stories: stories.map(shelfItem),
		storyCount,
		cards: cards.covers,
		cardCount: cards.total,
		shelves
	};
}
