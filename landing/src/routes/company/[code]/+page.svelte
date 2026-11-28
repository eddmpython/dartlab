<script lang="ts">
	// 기업 페이지 · 한 회사의 이야기 글, 카드뉴스, 핵심 숫자, 짧은 보고서, 업종 위치, 그 회사를 연 채로 가는
	// 공시뷰어·터미널·보고서 링크를 한 페이지에 모은다. 숫자·글·카드뉴스 목록은 빌드할 때 HTML 에 들어가고,
	// 짧은 보고서와 카드뉴스 넘겨 보기만 화면을 연 뒤 브라우저가 만든다.
	import { base } from '$app/paths';
	import { onMount } from 'svelte';
	import { ArrowRight, BookOpen, FileText, LayoutGrid, Map as MapIcon, Terminal, Images } from 'lucide-svelte';
	import { setStaticBase } from '@dartlab/ui-runtime/data/dartlabData';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import PostCard from '$lib/components/home/PostCard.svelte';
	import ComboChart from '$lib/components/blog/ComboChart.svelte';
	import SubjectHub from '$lib/subjects/SubjectHub.svelte';
	import FeedCard from '$lib/cards/FeedCard.svelte';
	import PostModal from '$lib/cards/PostModal.svelte';
	import { loadMediaIndex } from '$lib/cards/media';
	import type { MediaIndex } from '$lib/cards/model';
	import { getPublicRuntime } from '$lib/runtime/publicRuntime';
	import { buildReport } from '$lib/report/build';
	import { isSkipped, type ReportModel } from '$lib/report/model';
	import { clean } from '$lib/report/render';
	import { buildAbsoluteUrl, buildBreadcrumbJsonLd, buildOrganizationJsonLd } from '$lib/seo';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	setStaticBase(base);
	const rt = getPublicRuntime();

	const pageUrl = $derived(buildAbsoluteUrl(`company/${data.code}`));
	const title = $derived(`${data.corpName} 기업 페이지 · 이야기, 카드뉴스, 핵심 숫자 | DartLab`);
	const description = $derived(
		data.story?.description
			? `${data.corpName}(${data.code}) · ${data.story.description}`
			: `${data.corpName}(${data.code})의 기업이야기, 카드뉴스, 공시 재무 숫자를 한 페이지에서 봅니다.`
	);
	const jsonLd = $derived(
		JSON.stringify([
			buildOrganizationJsonLd(),
			buildBreadcrumbJsonLd([
				{ name: 'DartLab', url: buildAbsoluteUrl('') },
				{ name: `${data.corpName} 기업 페이지`, url: pageUrl }
			])
		])
	);

	// 맨 위에는 가장 최근 카드뉴스 한 편, 나머지는 아래 카드뉴스 목록에 둔다.
	const leadCard = $derived(data.cards[0] ?? null);
	const moreCards = $derived(data.cards.slice(1));

	let media = $state<MediaIndex | null>(null);
	let post = $state<{ code: string; slug: string; corpName: string } | null>(null);
	let report = $state<ReportModel | null>(null);
	let reportState = $state<'loading' | 'ready' | 'none'>('loading');

	let chartBox = $state<HTMLDivElement | null>(null);

	onMount(() => {
		// 휴대폰에서 그래프가 옆으로 넘칠 때 처음에는 최근 연도(오른쪽 끝)를 보인다.
		const wrap = chartBox?.querySelector<HTMLElement>('.chart-wrap');
		if (wrap) wrap.scrollLeft = wrap.scrollWidth;
		loadMediaIndex().then((m) => (media = m));
		// 보고서 문장의 금액은 원화(조·억) 표시라 미국 회사는 짧은 보고서를 만들지 않는다(보고서 전체는 아래 링크로 연다).
		if (!data.kr) return;
		buildReport(rt, data.code, 'earningsPower')
			.then((r) => {
				if (r && !isSkipped(r) && !r.pending && r.conclusion) {
					report = r;
					reportState = 'ready';
				} else reportState = 'none';
			})
			.catch(() => (reportState = 'none'));
	});

	// 짧은 보고서는 결론의 첫 문장과 핵심 발견 3줄이다. 첫 문장이 이미 말한 '실적' 줄과, 아래 '업종 지도 위치'가
	// 업종 지도 기준으로 따로 말하는 '업종비교' 줄은 뺀다.
	const REPORT_SKIP = new Set(['실적', '업종비교']);
	function firstSentence(text: string): string {
		return text.match(/^.+?[다요]\.(?=\s|$)/)?.[0] ?? text;
	}
	const reportPoints = $derived((report?.keyFindings ?? []).filter((finding) => !REPORT_SKIP.has(finding.key)).slice(0, 3));

	function formatDate(iso: string): string {
		return iso ? new Date(iso).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' }) : '';
	}

	const deepLinks = $derived(
		[
			// 공시뷰어는 한국(DART)과 미국(EDGAR) 원문을 모두 연다. 기업 페이지 173곳 모두 원문 자료가 있다(11-28 확인).
			{ href: `${base}/viewer/company/${data.code}`, icon: FileText, name: '공시뷰어', desc: data.kr ? '사업보고서 원문을 장별로 읽기' : '미국 공시 원문을 장별로 읽기' },
			{ href: `${base}/terminal?sym=${encodeURIComponent(data.code)}`, icon: Terminal, name: '터미널', desc: '재무, 주가, 공시를 한 화면에서 보기' },
			{ href: `${base}/report?sym=${encodeURIComponent(data.code)}`, icon: LayoutGrid, name: '보고서', desc: '수익성, 재무안정성, 주주환원을 관점별로 보기' },
			data.cards.length > 0 && { href: `${base}/cards?sym=${encodeURIComponent(data.code)}`, icon: Images, name: '카드뉴스', desc: '이 회사 카드뉴스를 피드로 보기' },
			data.place && { href: `${base}/map?focus=${data.code}`, icon: MapIcon, name: '업종 지도', desc: '거래처와 같은 업종 회사 보기' }
		].filter((link): link is { href: string; icon: typeof FileText; name: string; desc: string } => !!link)
	);
</script>

<svelte:head>
	<title>{title}</title>
	<meta name="description" content={description} />
	<link rel="canonical" href={pageUrl} />
	<meta property="og:type" content="website" />
	<meta property="og:title" content={title} />
	<meta property="og:description" content={description} />
	<meta property="og:url" content={pageUrl} />
	<meta property="og:site_name" content="DartLab" />
	<meta property="og:locale" content="ko_KR" />
	{@html `<script type="application/ld+json">${jsonLd}</script>`}
</svelte:head>

<Header />
<main class="company">
	<section class="hero" class:solo={!leadCard}>
		<div class="hero-text">
			<p class="crumb"><a href="{base}/">DartLab</a> <span>/</span> 기업 페이지</p>
			<h1>{data.corpName}</h1>
			<p class="hero-meta">
				<span>{data.code}</span>
				<span>{data.kr ? '한국' : '미국'}</span>
				{#if data.place}<a href="{base}/industry/{data.place.id}">{data.place.name}</a>{/if}
			</p>
			{#if data.story}
				<a class="hero-story" href="{base}/blog/{data.story.slug}">
					<span class="hero-kicker"><BookOpen size={13} /> 기업이야기 · {formatDate(data.story.date)}</span>
					<strong>{data.story.title}</strong>
					{#if data.story.description}<span class="hero-desc">{data.story.description}</span>{/if}
					<span class="hero-go">이야기 읽기 <ArrowRight size={14} /></span>
				</a>
			{/if}
		</div>
		{#if leadCard}
			<div class="hero-card">
				<FeedCard {rt} code={leadCard.code} slug={leadCard.slug} corpName={data.corpName} title={leadCard.title} caption={leadCard.caption} pinnedComment={leadCard.pinnedComment} leadCards={leadCard.leadCards} {base} {media} onOpen={() => (post = { code: leadCard.code, slug: leadCard.slug, corpName: data.corpName })} />
			</div>
		{/if}
	</section>

	{#if data.numbers}
		<section class="block" aria-labelledby="numbers-title">
			<div class="block-head">
				<h2 id="numbers-title">핵심 숫자</h2>
				<span class="block-note">{data.numbers.year}년 · {data.numbers.scope} 기준</span>
			</div>
			<div class="numbers">
				{#each data.numbers.items as item (item.label)}
					<div class="number">
						<span class="number-label">{item.label}</span>
						<b class="number-value">{item.value}</b>
						{#if item.change}<span class="number-change" class:down={item.change.includes('-') || item.change === '적자 전환'}>{item.change}</span>{/if}
					</div>
				{/each}
			</div>
		</section>
	{/if}

	{#if data.kr}
	<section class="block" aria-labelledby="report-title">
		<div class="block-head">
			<h2 id="report-title">짧은 보고서</h2>
			<a class="block-more" href="{base}/report?sym={encodeURIComponent(data.code)}">보고서 전체 보기 <ArrowRight size={14} /></a>
		</div>
		{#if reportState === 'ready' && report}
			<p class="report-lead">{firstSentence(clean(report.conclusion))}</p>
			{#if reportPoints.length}
				<ul class="report-points">
					{#each reportPoints as finding (finding.key)}
						<li><b>{finding.key}</b> {clean(finding.finding)}</li>
					{/each}
				</ul>
			{/if}
		{:else if reportState === 'loading'}
			<p class="report-wait">공시 재무로 보고서를 만드는 중입니다...</p>
		{:else}
			<p class="report-wait">이 회사는 아직 보고서를 만들 재무 자료가 없습니다.</p>
		{/if}
		{#if data.chart && data.chart.length > 1}
			<!-- 제목은 그래프 상자 밖에 둔다. 휴대폰에서 그래프를 최근 연도 쪽으로 밀어 보여도 제목이 같이 밀려 나가지 않는다. -->
			<h3 class="chart-title">연간 매출과 이익 <span>억원</span></h3>
			<div class="chart" bind:this={chartBox}>
				<ComboChart data={data.chart} lineKeys={['매출액']} barKeys={['영업이익', '당기순이익']} lineColors={['#22c55e']} barColors={['#3b82f6', '#f59e0b']} unit="억원" />
			</div>
		{/if}
	</section>
	{/if}

	{#if data.place}
		<section class="block" aria-labelledby="place-title">
			<div class="block-head">
				<h2 id="place-title">업종 지도 위치</h2>
				<a class="block-more" href="{base}/map?focus={data.code}">업종 지도에서 보기 <ArrowRight size={14} /></a>
			</div>
			<p class="place-line">
				업종 지도에서 이 회사는 <a href="{base}/industry/{data.place.id}">{data.place.name}</a> 업종 {data.place.count.toLocaleString('ko-KR')}곳에 들어 있습니다.
			</p>
			{#if data.place.opMargin}
				<p class="place-line">
					영업이익률 {data.place.opMargin.value.toFixed(1)}%는 이 업종 {data.place.opMargin.compared.toLocaleString('ko-KR')}곳의 가운데 값 {data.place.opMargin.median.toFixed(1)}%와 비교하면
					<b>{data.place.opMargin.band}</b>입니다.
				</p>
			{/if}
		</section>
	{/if}

	<div class="block podcast"><SubjectHub stockCode={data.code} /></div>

	{#if data.posts.length}
		<section class="block" aria-labelledby="posts-title">
			<div class="block-head">
				<h2 id="posts-title">{data.corpName} 글</h2>
				<span class="block-note">{data.posts.length}편</span>
			</div>
			<div class="post-grid">
				{#each data.posts as item (item.slug)}
					<PostCard post={item} />
				{/each}
			</div>
		</section>
	{/if}

	{#if moreCards.length}
		<section class="block" aria-labelledby="cards-title">
			<div class="block-head">
				<h2 id="cards-title">카드뉴스</h2>
				<span class="block-note">{data.cards.length}편</span>
			</div>
			<div class="card-grid">
				{#each moreCards as card (card.slug)}
					<FeedCard {rt} code={card.code} slug={card.slug} corpName={data.corpName} title={card.title} caption={card.caption} pinnedComment={card.pinnedComment} leadCards={card.leadCards} {base} {media} onOpen={() => (post = { code: card.code, slug: card.slug, corpName: data.corpName })} />
				{/each}
			</div>
		</section>
	{/if}

	<section class="block" aria-labelledby="deep-title">
		<div class="block-head">
			<h2 id="deep-title">더 깊이 보기</h2>
			<span class="block-note">이 회사를 고른 채로 열립니다</span>
		</div>
		<div class="deep-grid">
			{#each deepLinks as link (link.name)}
				<a class="deep-link" href={link.href}>
					<link.icon size={18} />
					<span class="deep-name">{link.name}</span>
					<span class="deep-desc">{link.desc}</span>
				</a>
			{/each}
		</div>
	</section>

	<p class="notice">이 페이지는 특정 종목의 매수·매도를 권유하지 않습니다.</p>
	<Footer />
</main>

{#if post}
	<PostModal {rt} code={post.code} slug={post.slug} corpName={post.corpName} {media} {base} onClose={() => (post = null)} />
{/if}

<style>
	.company {
		overflow-x: hidden;
		color: var(--dl-ink);
	}
	.hero,
	.block,
	.notice {
		max-width: 72rem;
		margin: 0 auto;
		padding-left: 1.5rem;
		padding-right: 1.5rem;
	}
	.hero {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 24rem);
		gap: 2.5rem;
		align-items: center;
		padding-top: 6.5rem;
		padding-bottom: 2rem;
	}
	.hero.solo {
		grid-template-columns: minmax(0, 1fr);
	}
	.crumb {
		margin: 0 0 0.6rem;
		font-size: 0.8rem;
		color: var(--dl-ink-dim);
	}
	.crumb a {
		color: var(--dl-ink-mute);
		text-decoration: none;
	}
	.crumb span {
		margin: 0 0.3rem;
	}
	h1 {
		margin: 0;
		font-size: clamp(2rem, 4.5vw, 3.2rem);
		font-weight: 800;
		line-height: 1.1;
		color: var(--dl-ink);
	}
	.hero-meta {
		display: flex;
		flex-wrap: wrap;
		gap: 0.4rem;
		margin: 0.8rem 0 1.5rem;
	}
	.hero-meta > * {
		padding: 0.15rem 0.6rem;
		border-radius: 999px;
		border: 1px solid var(--dl-mkt-border);
		font-size: 0.78rem;
		font-weight: 600;
		color: var(--dl-ink-mute);
		text-decoration: none;
	}
	.hero-meta a:hover {
		color: var(--dl-red);
		border-color: var(--dl-red);
	}
	.hero-story {
		display: flex;
		flex-direction: column;
		gap: 0.5rem;
		padding: 1.2rem 1.3rem;
		border-radius: 14px;
		border: 1px solid var(--dl-mkt-border);
		background: var(--dl-mkt-card);
		color: inherit;
		text-decoration: none;
		transition: border-color 0.15s ease;
	}
	.hero-story:hover {
		border-color: var(--dl-red);
	}
	.hero-kicker {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
		font-size: 0.75rem;
		font-weight: 700;
		color: var(--dl-red);
	}
	.hero-story strong {
		font-size: 1.15rem;
		line-height: 1.45;
		color: var(--dl-ink);
	}
	.hero-desc {
		font-size: 0.9rem;
		line-height: 1.6;
		color: var(--dl-ink-mute);
	}
	.hero-go {
		display: inline-flex;
		align-items: center;
		gap: 0.3rem;
		margin-top: 0.2rem;
		font-size: 0.85rem;
		font-weight: 700;
		color: var(--dl-ink);
	}
	.block {
		padding-top: 1.75rem;
		padding-bottom: 1.75rem;
		border-top: 1px solid var(--dl-mkt-border);
	}
	.block.podcast {
		border-top: none;
		padding-top: 0;
		padding-bottom: 0;
	}
	.block-head {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 0.5rem 1rem;
		margin-bottom: 1rem;
	}
	h2 {
		margin: 0;
		font-size: 1.25rem;
		font-weight: 800;
		color: var(--dl-ink);
	}
	.block-note {
		font-size: 0.8rem;
		color: var(--dl-ink-dim);
	}
	.block-more {
		display: inline-flex;
		align-items: center;
		gap: 0.25rem;
		font-size: 0.85rem;
		font-weight: 600;
		color: var(--dl-ink-mute);
		text-decoration: none;
	}
	.block-more:hover {
		color: var(--dl-red);
	}
	.numbers {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 0.8rem;
	}
	.number {
		display: flex;
		flex-direction: column;
		gap: 0.3rem;
		padding: 1rem 1.1rem;
		border-radius: 12px;
		border: 1px solid var(--dl-mkt-border);
		background: var(--dl-mkt-card);
	}
	.number-label {
		font-size: 0.8rem;
		color: var(--dl-ink-dim);
	}
	.number-value {
		font-size: 1.35rem;
		font-weight: 800;
		color: var(--dl-ink);
		font-variant-numeric: tabular-nums;
	}
	.number-change {
		font-size: 0.8rem;
		font-weight: 600;
		color: #22c55e;
	}
	.number-change.down {
		color: var(--dl-red);
	}
	.report-lead {
		margin: 0 0 0.8rem;
		font-size: 1rem;
		line-height: 1.75;
		color: var(--dl-ink);
	}
	.report-points {
		margin: 0;
		padding-left: 1.1rem;
		display: flex;
		flex-direction: column;
		gap: 0.4rem;
		font-size: 0.9rem;
		line-height: 1.65;
		color: var(--dl-ink-mute);
	}
	.report-points b {
		color: var(--dl-ink);
		margin-right: 0.3rem;
	}
	.report-wait {
		margin: 0;
		font-size: 0.9rem;
		color: var(--dl-ink-dim);
	}
	.chart-title {
		margin: 1.5rem 0 0;
		font-size: 0.95rem;
		font-weight: 700;
		color: var(--dl-ink);
	}
	.chart-title span {
		margin-left: 0.3rem;
		font-size: 0.78rem;
		font-weight: 500;
		color: var(--dl-ink-dim);
	}
	.chart :global(.chart-wrap) {
		margin-top: 0.6rem;
	}
	.chart :global(svg) {
		display: block;
		margin-inline: auto;
	}
	.place-line {
		margin: 0 0 0.5rem;
		font-size: 0.95rem;
		line-height: 1.7;
		color: var(--dl-ink-mute);
	}
	.place-line a {
		color: var(--dl-ink);
		font-weight: 700;
	}
	.place-line b {
		color: var(--dl-ink);
	}
	.post-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 1.5rem 1.25rem;
	}
	.card-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
		gap: 1.5rem;
		align-items: start;
	}
	.deep-grid {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(13rem, 1fr));
		gap: 0.8rem;
	}
	.deep-link {
		display: grid;
		grid-template-columns: auto 1fr;
		align-items: center;
		gap: 0.2rem 0.6rem;
		padding: 0.9rem 1rem;
		border-radius: 12px;
		border: 1px solid var(--dl-mkt-border);
		background: var(--dl-mkt-card);
		color: var(--dl-ink-mute);
		text-decoration: none;
		transition: border-color 0.15s ease;
	}
	.deep-link:hover {
		border-color: var(--dl-red);
	}
	.deep-name {
		font-weight: 800;
		color: var(--dl-ink);
	}
	.deep-desc {
		grid-column: 1 / -1;
		font-size: 0.8rem;
		line-height: 1.5;
	}
	.notice {
		margin-top: 0.5rem;
		margin-bottom: 2.5rem;
		font-size: 0.78rem;
		color: var(--dl-ink-dim);
	}
	@media (max-width: 960px) {
		.hero {
			grid-template-columns: minmax(0, 1fr);
			gap: 1.5rem;
		}
		.hero-card {
			max-width: 26rem;
		}
		.numbers {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.post-grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 640px) {
		.hero,
		.block,
		.notice {
			padding-left: 1rem;
			padding-right: 1rem;
		}
		.hero {
			padding-top: 5.5rem;
		}
		.hero-card {
			max-width: none;
		}
		.post-grid {
			grid-template-columns: minmax(0, 1fr);
		}
		.number-value {
			font-size: 1.15rem;
		}
		/* 휴대폰 폭에서는 그래프 글자가 읽히게 넓게 그리고 옆으로 밀어 본다(그래프 상자가 가로 넘김을 맡고, 처음에는 최근 연도 쪽을 보인다). */
		.chart :global(svg) {
			min-width: 600px;
		}
	}
</style>
