<script lang="ts">
	// 첫 화면: 회사 검색, 빠른 이동, 오늘의 주요 공시, 숫자가 크게 변한 회사, 릴스(게시한 것이 있을 때), 산업지도,
	// 기업이야기, 카드뉴스, 글 찾기.
	// 공시만 브라우저에서 받고 나머지 자료는 +page.server.ts 가 빌드할 때 골라 넣는다.
	import { onMount } from 'svelte';
	import { base } from '$app/paths';
	import { brand } from '$lib/brand';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import HomeHero from '$lib/components/home/HomeHero.svelte';
	import QuickLinks from '$lib/components/home/QuickLinks.svelte';
	import TodayFilings from '$lib/components/home/TodayFilings.svelte';
	import MoversBoard from '$lib/components/home/MoversBoard.svelte';
	import ReelRow from '$lib/components/home/ReelRow.svelte';
	import MapBand from '$lib/components/home/MapBand.svelte';
	import StoryRow from '$lib/components/home/StoryRow.svelte';
	import CardRow from '$lib/components/home/CardRow.svelte';
	import PostFinder from '$lib/components/home/PostFinder.svelte';
	import { loadTodayFilings } from '$lib/components/home/todayFilings';
	import { latestReels, latestCardNews, PUBLISHED_CARD_NEWS } from '$lib/instagram';
	import type { HomeFilings } from '$lib/components/home/homeTypes';
	import { buildOrganizationJsonLd, buildSoftwareApplicationJsonLd, buildSourceCodeJsonLd, buildWebsiteJsonLd } from '$lib/seo';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	const homepageJsonLd = JSON.stringify([
		buildOrganizationJsonLd(),
		buildWebsiteJsonLd(),
		buildSoftwareApplicationJsonLd(),
		buildSourceCodeJsonLd()
	]);

	const codeSet = $derived(new Set(data.companyCodes));
	const reels = latestReels();
	// 카드뉴스 줄은 인스타그램에 게시한 새 카드뉴스를 맨 앞에 두고 지난 카드뉴스로 12편을 채운다.
	const cardCovers = $derived(
		[
			...latestCardNews(12).map((item) => ({ slug: item.slug, name: item.corpName, date: item.date, line: item.title, image: `${base}${item.images[0]}` })),
			...data.cards
		].slice(0, 12)
	);
	let filings = $state<HomeFilings | null>(null);
	let filingStatus = $state<'loading' | 'ready' | 'failed'>('loading');

	onMount(() => {
		loadTodayFilings(10)
			.then((result) => {
				filings = result;
				filingStatus = result ? 'ready' : 'failed';
			})
			.catch(() => {
				filingStatus = 'failed';
			});
	});
</script>

<svelte:head>
	<title>DartLab · {brand.description}</title>
	<meta name="description" content="기업의 이야기는 공시에 있다. DartLab 은 종목코드 하나로 한국 DART 와 미국 SEC EDGAR 공시를 구조화·비교 가능한 데이터로 만든다 · Python 한 줄." />
	<meta name="keywords" content="DART, OpenDART, EDGAR, financial analysis, annual report, Python, Korean stocks, disclosure parsing, dartlab, sections, company analysis, financial data, 전자공시, 사업보고서, 재무제표, 공시분석, 다트, DART전자공시, 한국주식분석" />
	<link rel="canonical" href="https://eddmpython.github.io/dartlab/" />

	<meta property="og:type" content="website" />
	<meta property="og:title" content="DartLab · {brand.description}" />
	<meta property="og:description" content="기업의 모든 진실은 공시에 있다. DartLab은 DART 전자공시와 EDGAR 공시를 읽을 수 있게 만든다. 종목코드 하나로 한국·미국 상장기업의 재무제표, 사업보고서를 구조화된 데이터로." />
	<meta property="og:url" content="https://eddmpython.github.io/dartlab/" />
	<meta property="og:site_name" content="DartLab" />
	<meta property="og:image" content="https://eddmpython.github.io/dartlab/og-image.png" />
	<meta property="og:image:width" content="1200" />
	<meta property="og:image:height" content="630" />
	<meta property="og:locale" content="ko_KR" />

	<meta name="twitter:card" content="summary_large_image" />
	<meta name="twitter:title" content="DartLab · {brand.description}" />
	<meta name="twitter:description" content="기업의 모든 진실은 공시에 있다. DartLab은 DART 전자공시와 EDGAR 공시를 읽을 수 있게 만든다. 종목코드 하나로 한국·미국 상장기업의 재무제표, 사업보고서를 구조화된 데이터로." />
	<meta name="twitter:image" content="https://eddmpython.github.io/dartlab/og-image.png" />

	{@html `<script type="application/ld+json">${homepageJsonLd}</script>`}
</svelte:head>

<Header />
<main class="home">
	<HomeHero companyCodes={data.companyCodes} storyCompanies={data.storyCompanies} asOf={filings?.date ?? data.moversAsOf} />
	<QuickLinks {filings} industryCount={data.industryCount ?? 0} />
	<div class="home-wrap">
		<TodayFilings {filings} status={filingStatus} companyCodes={codeSet} />
		<MoversBoard tabs={data.moverTabs} asOf={data.moversAsOf} companyCodes={codeSet} />
		<ReelRow reels={reels} companyCodes={codeSet} />
	</div>
	<MapBand industryCount={data.industryCount ?? 0} />
	<div class="home-wrap">
		<StoryRow stories={data.stories} count={data.storyCount} />
		<CardRow cards={cardCovers} count={data.cardCount + PUBLISHED_CARD_NEWS.length} />
		<PostFinder shelves={data.shelves} />
	</div>
	<div class="home-end"></div>
	<Footer />
</main>

<style>
	.home {
		overflow-x: hidden;
		background: var(--dl-bg-base);
	}
	.home-wrap {
		max-width: 1200px;
		margin: 0 auto;
		padding: 0 24px;
	}
	.home-wrap :global(.home-sec) {
		padding-top: 60px;
	}
	.home-end {
		height: 72px;
	}
	@media (max-width: 760px) {
		.home-wrap {
			padding: 0 16px;
		}
		.home-wrap :global(.home-sec) {
			padding-top: 44px;
		}
		.home-end {
			height: 48px;
		}
	}
</style>
