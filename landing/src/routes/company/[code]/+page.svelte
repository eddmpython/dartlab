<script lang="ts">
	// 공시 해설이 있는 기업은 공용 머리글에서 분석 조건을 전달하고 본문에 회사와 기간을 표시합니다.
	import { base } from '$site';
	import { encodeScanPayload } from '@dartlab/ui-surfaces/scan';
	import StudyView from '$lib/companyStudy/StudyView.svelte';
	import { onMount } from 'svelte';
	import { ChevronRight, FileText, LayoutGrid, Terminal, Factory } from 'lucide-svelte';
	import { setStaticBase } from '@dartlab/ui-runtime/data/dartlabData';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import CompanyBar from '$lib/components/company/CompanyBar.svelte';
	import { useCompanyCondition } from '$lib/companyCondition.svelte';
	import { companyHrefs } from '$lib/companyScreens';
	import YearBars from '$lib/components/company/YearBars.svelte';
	import SupplierMap from '$lib/components/company/SupplierMap.svelte';
	import PostCard from '$lib/components/home/PostCard.svelte';
	import SubjectHub from '$lib/subjects/SubjectHub.svelte';
	import CoverThumb from '$lib/cards/CoverThumb.svelte';
	import PostModal from '$lib/cards/PostModal.svelte';
	import ImagePostModal from '$lib/cards/ImagePostModal.svelte';
	import { heroUrl, loadMediaIndex } from '$lib/cards/media';
	import type { MediaIndex } from '$lib/cards/model';
	import { getPublicRuntime } from '$lib/runtime/publicRuntime';
	import { cardNewsOf, reelsOf, type PublishedCardNews } from '$lib/instagram';
	import { buildReport } from '$lib/report/build';
	import { isSkipped, type ReportModel } from '$lib/report/model';
	import { clean } from '$lib/report/render';
	import { buildAbsoluteUrl, buildBreadcrumbJsonLd, buildOrganizationJsonLd } from '$lib/seo';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	setStaticBase(base);
	const rt = getPublicRuntime();

	const pageUrl = $derived(buildAbsoluteUrl(`company/${data.code}`));
	const title = $derived(data.study ? `${data.corpName} 기업 한눈에 · 공시 분석과 기업 비교 | DartLab` : `${data.corpName} 기업 페이지 · 이야기, 카드뉴스, 핵심 숫자 | DartLab`);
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

	const sym = $derived(encodeURIComponent(data.code));
	const condition = useCompanyCondition();
	const current = $derived({ ...condition.current, period: condition.current.period || data.study?.periods[0] || '' });
	const hrefs = $derived(companyHrefs(base, data.code, current));
	let scan = $state(`${base}/scan`);
	$effect(() => {
		if (!data.study) return;
		const q = encodeScanPayload({ v: 2, i: [], c: [], s: [{ key: 'opMargin', dir: 'desc' }], cols: ['opMargin'], sel: data.code });
		scan = `${base}/scan?` + new URLSearchParams({ q, period: current.period, vs: current.vs.join(',') });
	});

	// 맨 위 오른쪽은 가장 최근 카드뉴스 표지 한 장, 나머지 카드뉴스는 아래 콘텐츠 칸에 둔다. 인스타그램에 게시한
	// 새 카드뉴스(다 그린 장 그림)가 있으면 그 편이 맨 위에 오고 지난 카드뉴스는 모두 콘텐츠 칸으로 간다.
	const fresh = $derived(cardNewsOf(data.code));
	const freshLead = $derived(fresh[0] ?? null);
	const leadCard = $derived(freshLead ? null : (data.cards[0] ?? null));
	const moreFresh = $derived(fresh.slice(1));
	const moreCards = $derived(freshLead ? data.cards : data.cards.slice(1));

	// 글 제목 앞의 '회사 (코드)'와 그 다음 구분 기호는 회사 이름이 이미 위에 있어 지운다. 이야기 글 제목은 구분 기호로
	// 긴 줄표를 쓰므로 그 문자를 코드 값으로 넣는다(저장소 글에 줄표 문자를 쓰지 않는다).
	const DASHES = String.fromCharCode(0x2014, 0x2013);
	const TITLE_HEAD = new RegExp(`^[^(]{0,40}\\(\\s*[\\w.]+\\s*\\)\\s*(?:[${DASHES}\\-:|·]\\s*)?`);
	function storyHeadline(text: string): string {
		return text.replace(TITLE_HEAD, '').trim() || text;
	}

	function formatDate(iso: string): string {
		return iso ? new Date(iso).toLocaleDateString('ko-KR', { year: 'numeric', month: 'long', day: 'numeric' }) : '';
	}

	const hero = $derived(
		data.story
			? {
					kicker: `${data.story.category === 'company-reports' ? '기업이야기' : data.story.categoryLabel} · ${formatDate(data.story.date)}`,
					headline: storyHeadline(data.story.title),
					desc: data.story.description ?? ''
				}
			: freshLead
				? { kicker: `카드뉴스 · ${formatDate(freshLead.date)}`, headline: freshLead.title, desc: '' }
				: leadCard
					? { kicker: `카드뉴스 · ${formatDate(leadCard.date)}`, headline: leadCard.title, desc: '' }
					: null
	);

	let media = $state<MediaIndex | null>(null);
	let post = $state<{ code: string; slug: string; corpName: string } | null>(null);
	let imagePost = $state<PublishedCardNews | null>(null);
	let report = $state<ReportModel | null>(null);
	let reportState = $state<'loading' | 'ready' | 'none'>('loading');

	onMount(() => {
		loadMediaIndex().then((m) => (media = m));
		// 분기 자료가 없는 회사(미국 회사 포함)만 오른쪽 칸에 짧은 보고서를 만든다. 미국 회사 금액은 '억 달러'로 나온다.
		if (data.quarter) return;
		buildReport(rt, data.code, 'earningsPower', data.corpName)
			.then((r) => {
				if (r && !isSkipped(r) && !r.pending && r.conclusion) {
					report = r;
					reportState = 'ready';
				} else reportState = 'none';
			})
			.catch(() => (reportState = 'none'));
	});

	// 짧은 보고서는 결론의 첫 문장과 핵심 발견 3줄이다. 첫 문장이 이미 말한 '실적' 줄과, 아래 산업지도 칸이
	// 따로 말하는 '업종비교' 줄은 뺀다.
	const REPORT_SKIP = new Set(['실적', '업종비교']);
	function firstSentence(text: string): string {
		return text.match(/^.+?[다요]\.(?=\s|$)/)?.[0] ?? text;
	}
	const reportPoints = $derived((report?.keyFindings ?? []).filter((finding) => !REPORT_SKIP.has(finding.key)).slice(0, 3));

	const ARROW = { up: '▲', down: '▼', flat: '' } as const;

	/** 최근 분기 요약 문장 · 매출과 전년 같은 분기 대비 변화. */
	const quarterLine = $derived.by(() => {
		const q = data.quarter;
		if (!q) return '';
		if (!q.change) return `${q.label} 매출은 ${q.revenue}입니다.`;
		if (q.change.dir === 'flat') return `${q.label} 매출은 ${q.revenue}${q.revenueRo} 전년 같은 분기와 비슷합니다.`;
		const verb = q.change.dir === 'up' ? '늘었습니다' : '줄었습니다';
		return `${q.label} 매출은 ${q.revenue}${q.revenueRo} 전년 같은 분기보다 ${q.change.text} ${verb}.`;
	});

	const basis = $derived(
		data.numbers
			? data.kr
				? `${data.numbers.year}년 사업보고서 ${data.numbers.scope} 기준${data.quarter ? ` · 최근 분기 ${data.quarter.label}` : ''}`
				: `${data.numbers.year}년 연간 공시 기준`
			: ''
	);

	const deepLinks = $derived(
		[
			// 공시뷰어는 한국(DART)과 미국(EDGAR) 원문을 모두 연다.
			{ href: hrefs.viewer, icon: FileText, name: '공시뷰어', desc: data.kr ? '사업보고서 원문을 장별로 읽기' : '미국 공시 원문을 장별로 읽기' },
			{ href: hrefs.terminal, icon: Terminal, name: '터미널', desc: '재무, 주가, 공시를 한 화면에서 보기' },
			{ href: hrefs.report, icon: LayoutGrid, name: '보고서', desc: '수익성, 재무안정성, 주주환원을 관점별로 보기' },
			data.place && { href: `${base}/industry/${data.place.id}`, icon: Factory, name: data.place.name, desc: '같은 업종 회사와 숫자 비교' }
		].filter((link): link is { href: string; icon: typeof FileText; name: string; desc: string } => !!link)
	);

	// 맨 위에 둔 이야기 글은 콘텐츠 칸에 다시 싣지 않는다.
	const morePosts = $derived(data.story ? data.posts.filter((item) => item.slug !== data.story?.slug) : data.posts);
	const reels = $derived(reelsOf(data.code));
	const hasContents = $derived(morePosts.length > 0 || moreCards.length > 0 || moreFresh.length > 0 || reels.length > 0);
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

<Header companyLinks={data.study ? { ...hrefs, scan } : undefined} />
{#if !data.study}
	<CompanyBar code={data.code} name={data.corpName} market={data.market} hasMap={!!data.place} />
{/if}

<main class={['company', { studied: !!data.study }]}>
	{#if data.study}
		<div class="wrap">
			{#key data.code}
				<StudyView study={data.study} market={data.market} condition={current} {scan} />
			{/key}
		</div>
	{/if}
	<div class="wrap" id="companyContent">
		{#if hero}
			<section class={['hero', { solo: !leadCard && !freshLead }]}>
				<div class="heroText">
					<p class="kicker">{hero.kicker}</p>
					{#if !data.study}<h1>{data.corpName}</h1>{/if}
					<h2 class="headline">{hero.headline}</h2>
					{#if hero.desc}<p class="desc">{hero.desc}</p>{/if}
					<div class="actions">
						{#if data.story}
							<a class="btn primary" href="{base}/blog/{data.story.slug}">기업이야기 읽기</a>
						{/if}
						{#if freshLead}
							<button type="button" class="btn" onclick={() => (imagePost = freshLead)}>카드뉴스 보기</button>
						{:else if leadCard}
							<button type="button" class="btn" onclick={() => (post = { code: leadCard.code, slug: leadCard.slug, corpName: data.corpName })}>카드뉴스 보기</button>
						{/if}
					</div>
				</div>
				{#if freshLead}
					<div class="heroCard">
						<button type="button" class="cover freshCover" onclick={() => (imagePost = freshLead)} aria-label="{data.corpName} 카드뉴스 보기">
							<img src="{base}{freshLead.images[0]}" alt="" decoding="async" />
						</button>
					</div>
				{:else if leadCard}
					<div class="heroCard">
						<div class="cover">
							<CoverThumb {rt} code={leadCard.code} slug={leadCard.slug} corpName={data.corpName} {base} {media} onOpen={() => (post = { code: leadCard.code, slug: leadCard.slug, corpName: data.corpName })} />
						</div>
					</div>
				{/if}
			</section>
		{/if}

		{#if data.numbers}
			<section class="numbersBlock" aria-label="핵심 숫자">
				<div class="numbers">
					{#each data.numbers.items as item (item.label)}
						<div class="number">
							<span class="numLabel">{item.label}</span>
							<b class="numValue">{item.value}</b>
							{#if item.change}
								<span class="numChange {item.change.dir}">{ARROW[item.change.dir]} {item.change.text} <em>전년 대비</em></span>
							{/if}
						</div>
					{/each}
				</div>
				<p class="basis">{basis}</p>
			</section>
		{/if}

		{#if (data.chart && data.chart.length > 1) || data.quarter || !data.kr}
			<section class="split">
				{#if data.chart && data.chart.length > 1}
					<div class="panel">
						<div class="panelHead">
							<h2>5년 숫자</h2>
							<a class="more" href={hrefs.terminal}>터미널에서 보기 <ChevronRight size={15} /></a>
						</div>
						<YearBars data={data.chart.slice(-5)} unit={data.amountUnit} />
					</div>
				{/if}
				<div class="panel">
					{#if data.quarter}
						<div class="panelHead">
							<h2>최근 분기 요약</h2>
							<a class="more" href={hrefs.report}>보고서 <ChevronRight size={15} /></a>
						</div>
						<p class="lead">
							{quarterLine}
							{#if data.quarter.opMargin != null}영업이익률은 {data.quarter.opMargin.toFixed(1)}%입니다.{/if}
						</p>
						<table class="qTable">
							<thead>
								<tr><th>분기</th><th>매출</th><th>영업이익</th><th>이익률</th></tr>
							</thead>
							<tbody>
								{#each data.quarter.rows as row (row.label)}
									<tr>
										<td>{row.label}</td>
										<td>{row.revenue}</td>
										<td class={{ neg: row.op.startsWith('-') }}>{row.op}</td>
										<td>{row.opMargin == null ? '-' : `${row.opMargin.toFixed(1)}%`}</td>
									</tr>
								{/each}
							</tbody>
						</table>
						<a class="sub" href={hrefs.viewer}>공시뷰어에서 원문 보기 <ChevronRight size={14} /></a>
					{:else}
						<div class="panelHead">
							<h2>짧은 보고서</h2>
							<a class="more" href={hrefs.report}>보고서 <ChevronRight size={15} /></a>
						</div>
						{#if reportState === 'ready' && report}
							<p class="lead">{firstSentence(clean(report.conclusion))}</p>
							{#if reportPoints.length}
								<ul class="points">
									{#each reportPoints as finding (finding.key)}
										<li><b>{finding.key}</b> {clean(finding.finding)}</li>
									{/each}
								</ul>
							{/if}
						{:else if reportState === 'loading'}
							<p class="wait">공시 재무로 보고서를 만드는 중입니다...</p>
						{:else}
							<p class="wait">이 회사는 아직 보고서를 만들 재무 자료가 없습니다.</p>
						{/if}
						<a class="sub" href={hrefs.viewer}>공시뷰어에서 원문 보기 <ChevronRight size={14} /></a>
					{/if}
				</div>
			</section>
		{/if}

		{#if data.place}
			<section class={['mapBlock', { noFigure: !data.place.suppliers.length }]}>
				{#if data.place.suppliers.length}
					<div class="mapFigure">
						<SupplierMap code={data.code} name={data.corpName} suppliers={data.place.suppliers} />
					</div>
				{/if}
				<div class="mapText">
					<h2>산업지도에서 본 {data.corpName}</h2>
					{#if data.place.supplierCount}
						<p>{data.corpName}의 공급사 {data.place.supplierCount.toLocaleString('ko-KR')}곳이 산업지도에 연결되어 있습니다.</p>
					{/if}
					<p>
						<a href="{base}/industry/{data.place.id}">{data.place.name}</a> 업종 {data.place.count.toLocaleString('ko-KR')}곳 가운데
						{#if data.place.opMargin}
							영업이익률 {data.place.opMargin.value.toFixed(1)}%는 가운데 값 {data.place.opMargin.median.toFixed(1)}%와 비교하면 <b>{data.place.opMargin.band}</b>입니다.
						{:else}
							한 곳입니다.
						{/if}
					</p>
					<a class="btn primary" href={hrefs.map}>산업지도에서 보기</a>
				</div>
			</section>
		{/if}

		{#if hasContents}
			<section class="block" aria-labelledby="contents-title">
				<div class="blockHead">
					<h2 id="contents-title">{data.corpName} 콘텐츠</h2>
					{#if data.cards.length || fresh.length}
						<a class="more" href="{base}/cards?sym={sym}">카드뉴스 피드로 보기 <ChevronRight size={15} /></a>
					{/if}
				</div>
				<div class="contentGrid">
					{#each reels as reel (reel.url)}
						<a class="cardTile" href={reel.url} target="_blank" rel="noopener">
							<span class="tileImg" style="background-image:url('{base}{reel.cover}')"></span>
							<span class="tileBody">
								<span class="tileKicker">릴스 · {formatDate(reel.date)}</span>
								<span class="tileTitle">{reel.title}</span>
							</span>
						</a>
					{/each}
					{#each moreFresh as item (item.slug)}
						<button type="button" class="cardTile" onclick={() => (imagePost = item)}>
							<span class="tileImg freshImg" style="background-image:url('{base}{item.images[0]}')"></span>
							<span class="tileBody">
								<span class="tileKicker">카드뉴스 · {formatDate(item.date)}</span>
								<span class="tileTitle">{item.title}</span>
							</span>
						</button>
					{/each}
					{#each morePosts as item (item.slug)}
						<PostCard post={item} />
					{/each}
					{#each moreCards as card (card.slug)}
						{const bg = $derived(card.leadCards[0]?.bg ?? heroUrl(media, card.code))}
						<button type="button" class="cardTile" onclick={() => (post = { code: card.code, slug: card.slug, corpName: data.corpName })}>
							<span class="tileImg" style={bg ? `background-image:url('${bg}')` : undefined}></span>
							<span class="tileBody">
								<span class="tileKicker">카드뉴스 · {formatDate(card.date)}</span>
								<span class="tileTitle">{card.title}</span>
							</span>
						</button>
					{/each}
				</div>
			</section>
		{/if}

		<section class="block" aria-labelledby="deep-title">
			<div class="blockHead">
				<h2 id="deep-title">더 깊이 보기</h2>
			</div>
			<div class="deepGrid" style="--n:{deepLinks.length}">
				{#each deepLinks as link (link.href)}
					<a class="deep" href={link.href}>
						<span class="deepIcon"><link.icon size={18} /></span>
						<span class="deepName">{link.name}</span>
						<span class="deepDesc">{link.desc}</span>
					</a>
				{/each}
			</div>
		</section>

		<div class="podcast"><SubjectHub stockCode={data.code} /></div>

		<p class="notice">공시 숫자를 정리한 화면이며 매수·매도를 권유하지 않습니다.</p>
	</div>
	<Footer />
</main>

{#if post}
	<PostModal {rt} code={post.code} slug={post.slug} corpName={post.corpName} {media} {base} tone="light" companyLink={false} onClose={() => (post = null)} />
{/if}
{#if imagePost}
	<ImagePostModal post={imagePost} {base} companyLink={false} onClose={() => (imagePost = null)} />
{/if}

<style>
	.company {
		overflow-x: clip;
		color: var(--dl-ink);
		background: var(--dl-paper);
	}
	.studied {
		background: var(--dl-mkt-bg);
		padding-top: 56px;
	}
	#companyContent { scroll-margin-top: 66px; }
	.wrap {
		max-width: 1248px;
		margin: 0 auto;
		padding: 0 24px;
	}

	/* 맨 위 · 이야기와 카드뉴스 표지 */
	.hero {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 380px);
		gap: 48px;
		align-items: center;
		padding: 40px 0 32px;
	}
	.hero.solo {
		grid-template-columns: minmax(0, 1fr);
	}
	.kicker {
		margin: 0 0 10px;
		font-size: 13px;
		font-weight: 700;
		color: var(--dl-accent);
	}
	h1 {
		margin: 0;
		font-size: clamp(34px, 4.6vw, 52px);
		font-weight: 800;
		line-height: 1.08;
		letter-spacing: -0.02em;
		color: var(--dl-ink);
	}
	.headline {
		margin: 14px 0 0;
		font-size: clamp(19px, 2vw, 24px);
		font-weight: 700;
		line-height: 1.45;
		color: var(--dl-ink);
	}
	.desc {
		margin: 12px 0 0;
		max-width: 620px;
		font-size: 15.5px;
		line-height: 1.7;
		color: var(--dl-ink-mute);
		display: -webkit-box;
		-webkit-line-clamp: 3;
		line-clamp: 3;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 10px;
		margin-top: 24px;
	}
	.btn {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		height: 44px;
		padding: 0 20px;
		border-radius: 10px;
		border: 1.5px solid var(--dl-ink);
		background: #fff;
		font: inherit;
		font-size: 15px;
		font-weight: 700;
		color: var(--dl-ink);
		text-decoration: none;
		cursor: pointer;
		transition:
			background 0.15s ease,
			border-color 0.15s ease;
	}
	.btn:hover {
		background: var(--dl-accent-soft);
	}
	.btn.primary {
		background: var(--dl-accent);
		border-color: var(--dl-accent);
		color: #fff;
	}
	.btn.primary:hover {
		background: var(--dl-red-deep);
		border-color: var(--dl-red-deep);
	}
	.heroCard {
		padding: 22px;
		border-radius: 18px;
		border: 1px solid var(--dl-mkt-border);
		background-color: #fff;
		background-image: radial-gradient(var(--dl-grid-dot) 1px, transparent 1px);
		background-size: 14px 14px;
	}
	.cover {
		max-width: 300px;
		margin: 0 auto;
	}
	.freshCover {
		display: block;
		width: 100%;
		padding: 0;
		border: 0;
		border-radius: 14px;
		overflow: hidden;
		aspect-ratio: 4 / 5;
		background: var(--dl-bg-deep);
		box-shadow: 0 0 0 1px var(--dl-line);
		cursor: pointer;
	}
	.freshCover img {
		display: block;
		width: 100%;
		height: 100%;
		object-fit: cover;
	}
	.freshImg {
		background-position: center top;
	}

	/* 핵심 숫자 4개 */
	.numbersBlock {
		padding: 8px 0 28px;
	}
	.numbers {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		border: 1px solid var(--dl-mkt-border);
		border-radius: 16px;
		background: #fff;
		overflow: hidden;
	}
	.number {
		display: flex;
		flex-direction: column;
		gap: 6px;
		padding: 20px 22px;
	}
	.number + .number {
		border-left: 1px solid var(--dl-mkt-border);
	}
	.numLabel {
		font-size: 13.5px;
		font-weight: 600;
		color: var(--dl-ink-mute);
	}
	.numValue {
		font-size: 26px;
		font-weight: 800;
		letter-spacing: -0.01em;
		color: var(--dl-ink);
		font-variant-numeric: tabular-nums;
	}
	.numChange {
		font-size: 13.5px;
		font-weight: 700;
		color: var(--dl-ink-dim);
		font-variant-numeric: tabular-nums;
	}
	.numChange.up {
		color: var(--dl-up);
	}
	.numChange.down {
		color: var(--dl-down);
	}
	.numChange em {
		margin-left: 2px;
		font-style: normal;
		font-weight: 500;
		color: var(--dl-ink-dim);
	}
	.basis {
		margin: 10px 2px 0;
		font-size: 12.5px;
		color: var(--dl-ink-dim);
	}

	/* 5년 숫자와 최근 분기 */
	.split {
		display: grid;
		grid-template-columns: 7fr 5fr;
		gap: 20px;
		padding-bottom: 28px;
	}
	.split:has(> .panel:only-child) {
		grid-template-columns: minmax(0, 1fr);
	}
	.panel {
		display: flex;
		flex-direction: column;
		min-width: 0;
		padding: 22px 24px;
		border: 1px solid var(--dl-mkt-border);
		border-radius: 16px;
		background: #fff;
	}
	.panelHead,
	.blockHead {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 8px 16px;
		flex-wrap: wrap;
		margin-bottom: 14px;
	}
	h2 {
		margin: 0;
		font-size: 19px;
		font-weight: 800;
		color: var(--dl-ink);
	}
	.more {
		display: inline-flex;
		align-items: center;
		gap: 2px;
		font-size: 14px;
		font-weight: 700;
		color: var(--dl-accent);
		text-decoration: none;
	}
	.more:hover {
		color: var(--dl-red-deep);
	}
	.lead {
		margin: 0 0 14px;
		font-size: 15.5px;
		line-height: 1.7;
		color: var(--dl-ink);
	}
	.qTable {
		width: 100%;
		border-collapse: collapse;
		font-size: 14px;
		font-variant-numeric: tabular-nums;
	}
	.qTable th {
		padding: 0 0 8px;
		text-align: right;
		font-size: 12.5px;
		font-weight: 600;
		color: var(--dl-ink-dim);
		border-bottom: 1px solid var(--dl-mkt-border);
	}
	.qTable td {
		padding: 10px 0;
		text-align: right;
		color: var(--dl-ink);
		border-bottom: 1px solid var(--dl-mkt-border);
	}
	.qTable th:first-child,
	.qTable td:first-child {
		text-align: left;
		color: var(--dl-ink-mute);
	}
	.qTable tbody tr:first-child td {
		font-weight: 700;
	}
	.qTable td.neg {
		color: var(--dl-down);
	}
	.points {
		margin: 0;
		padding-left: 18px;
		display: flex;
		flex-direction: column;
		gap: 6px;
		font-size: 14.5px;
		line-height: 1.65;
		color: var(--dl-ink-mute);
	}
	.points b {
		margin-right: 4px;
		color: var(--dl-ink);
	}
	.wait {
		margin: 0;
		font-size: 14.5px;
		color: var(--dl-ink-dim);
	}
	.sub {
		display: inline-flex;
		align-items: center;
		gap: 2px;
		margin-top: auto;
		padding-top: 14px;
		font-size: 13.5px;
		font-weight: 600;
		color: var(--dl-ink-mute);
		text-decoration: none;
	}
	.sub:hover {
		color: var(--dl-accent);
	}

	/* 산업지도 칸 */
	.mapBlock {
		display: grid;
		grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
		gap: 28px;
		align-items: center;
		margin-bottom: 36px;
		padding: 24px 28px;
		border: 1px solid var(--dl-mkt-border);
		border-radius: 16px;
		background-color: #fff;
		background-image: radial-gradient(var(--dl-grid-dot) 1px, transparent 1px);
		background-size: 14px 14px;
	}
	.mapBlock.noFigure {
		grid-template-columns: minmax(0, 1fr);
	}
	.mapText h2 {
		margin-bottom: 10px;
	}
	.mapText p {
		margin: 0 0 8px;
		font-size: 15px;
		line-height: 1.7;
		color: var(--dl-ink-mute);
	}
	.mapText p a {
		font-weight: 700;
		color: var(--dl-ink);
	}
	.mapText p b {
		color: var(--dl-accent);
	}
	.mapText .btn {
		margin-top: 10px;
	}

	/* 콘텐츠와 더 깊이 보기 */
	.block {
		padding: 28px 0;
		border-top: 1px solid var(--dl-mkt-border);
	}
	.contentGrid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 24px 20px;
		align-items: start;
	}
	.cardTile {
		display: flex;
		flex-direction: column;
		gap: 10px;
		padding: 0;
		border: none;
		background: none;
		font: inherit;
		text-align: left;
		text-decoration: none;
		cursor: pointer;
	}
	.tileImg {
		display: block;
		width: 100%;
		aspect-ratio: 1200 / 630;
		border-radius: 12px;
		border: 1px solid var(--dl-mkt-border);
		background-color: var(--dl-red-deep);
		background-size: cover;
		background-position: center;
		transition: transform 0.15s ease;
	}
	.cardTile:hover .tileImg {
		transform: translateY(-2px);
	}
	.tileBody {
		display: flex;
		flex-direction: column;
		gap: 4px;
	}
	.tileKicker {
		font-size: 12.5px;
		font-weight: 700;
		color: var(--dl-accent);
	}
	.tileTitle {
		font-size: 16px;
		font-weight: 700;
		line-height: 1.45;
		color: var(--dl-ink);
	}
	.deepGrid {
		display: grid;
		grid-template-columns: repeat(var(--n, 4), minmax(0, 1fr));
		gap: 14px;
	}
	.deep {
		display: grid;
		grid-template-columns: auto 1fr;
		align-items: center;
		gap: 6px 12px;
		padding: 16px 18px;
		border: 1px solid var(--dl-mkt-border);
		border-radius: 14px;
		background: #fff;
		text-decoration: none;
		transition: border-color 0.15s ease;
	}
	.deep:hover {
		border-color: var(--dl-accent);
	}
	.deepIcon {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		width: 36px;
		height: 36px;
		border-radius: 10px;
		background: var(--dl-accent-soft);
		color: var(--dl-accent);
	}
	.deepName {
		font-size: 16px;
		font-weight: 800;
		color: var(--dl-ink);
	}
	.deepDesc {
		grid-column: 1 / -1;
		font-size: 13.5px;
		line-height: 1.5;
		color: var(--dl-ink-mute);
	}
	.podcast {
		margin-top: 8px;
	}
	.notice {
		margin: 20px 0 40px;
		font-size: 12.5px;
		color: var(--dl-ink-dim);
	}

	@media (max-width: 1024px) {
		.hero {
			grid-template-columns: minmax(0, 1fr) minmax(0, 300px);
			gap: 32px;
		}
		.numbers {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.number:nth-child(3) {
			border-left: none;
		}
		.number:nth-child(n + 3) {
			border-top: 1px solid var(--dl-mkt-border);
		}
		.split,
		.mapBlock {
			grid-template-columns: minmax(0, 1fr);
		}
		.contentGrid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.deepGrid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 760px) {
		.wrap {
			padding: 0 16px;
		}
		.hero {
			grid-template-columns: minmax(0, 1fr);
			gap: 24px;
			padding-top: 24px;
		}
		.heroCard {
			padding: 18px 18px 12px;
		}
		.cover {
			max-width: 260px;
		}
		.btn {
			flex: 1 1 0;
		}
		.number {
			padding: 16px;
		}
		.numValue {
			font-size: 21px;
		}
		.numChange em {
			display: none;
		}
		.panel {
			padding: 18px 16px;
		}
		.mapBlock {
			padding: 18px 16px;
			gap: 16px;
		}
		.mapText .btn {
			width: 100%;
		}
		.contentGrid {
			grid-template-columns: minmax(0, 1fr);
		}
		.deepGrid {
			grid-template-columns: minmax(0, 1fr);
		}
	}
</style>
