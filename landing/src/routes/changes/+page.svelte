<script lang="ts">
	import { companyHref, companyPageCodes, loadCompanyPageCodes } from '$lib/companyLink';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import { base } from '$site';
	import { FreshnessBadge } from '@dartlab/ui-surfaces/map';
	import type { PageData } from './$types';

	let { data }: { data: PageData } = $props();

	type CategoryKey =
		| 'profitImprove'
		| 'profitDecline'
		| 'revenueSpike'
		| 'revenueDrop'
		| 'debtStress'
		| 'extremeWarning';

	const CATEGORY_ORDER: CategoryKey[] = [
		'profitImprove',
		'profitDecline',
		'revenueSpike',
		'revenueDrop',
		'debtStress',
		'extremeWarning'
	];

	const CATEGORY_COLORS: Record<CategoryKey, string> = {
		profitImprove: 'var(--dl-up)',
		profitDecline: 'var(--dl-down)',
		revenueSpike: 'var(--dl-accent)',
		revenueDrop: 'var(--dl-orange)',
		debtStress: 'var(--dl-warn)',
		extremeWarning: 'var(--dl-tool-ink-mute)'
	};

	let activeTab: CategoryKey = $state('profitImprove');

	function mdRow(e: any): string {
		const cells = [
			e.corpName,
			e.stockCode,
			e.industryName,
			(e.roe ?? '-') !== '-' ? `${e.roe}%` : '-',
			(e.roeDelta ?? '-') !== '-' ? `${e.roeDelta > 0 ? '+' : ''}${e.roeDelta}%p` : '-',
			(e.revenueYoyPct ?? '-') !== '-' ? `${e.revenueYoyPct > 0 ? '+' : ''}${e.revenueYoyPct}%` : '-',
			(e.signal || '').replace(/\|/g, '-')
		];
		return `| ${cells.join(' | ')} |`;
	}

	function copyMarkdown(entries: any[], title: string) {
		const header = `# ${title} · dartlab ${data.movers.asOf}\n\n`;
		const tableHead =
			'| 회사 | 종목코드 | 산업 | ROE | ROE YoY | 분기 매출 YoY | 신호 |\n' +
			'|---|---|---|---|---|---|---|\n';
		const rows = entries.map(mdRow).join('\n');
		const footer = `\n\n> 출처: dartlab ${base || ''}/changes · ${data.movers.disclaimer}\n`;
		navigator.clipboard.writeText(header + tableHead + rows + footer);
	}
	loadCompanyPageCodes();
</script>

<svelte:head>
	<title>변화 감지 | dartlab 전자공시</title>
	<meta
		name="description"
		content="한국 상장사 이번 분기 급변 Top N. ROE 개선/악화, 매출 급증/급락, 부채 스트레스, 극단 이상치."
	/>
	<meta property="og:type" content="website" />
	<meta property="og:title" content="변화 감지 · dartlab" />
	<meta
		property="og:description"
		content="한국 상장사 최근 1년 급변 Top. ROE·매출·부채 6 카테고리 자동 감지."
	/>
	<meta property="og:image" content="https://eddmpython.github.io/dartlab/og-image.png" />
	<meta property="og:image:width" content="1200" />
	<meta property="og:image:height" content="630" />
	<meta name="twitter:card" content="summary_large_image" />
	<link rel="alternate" type="application/rss+xml" title="dartlab 변화 감지 RSS" href="{base}/feed/movers.xml" />
</svelte:head>

<Header />
<!-- 머리글은 화면 위에 고정되어 그 높이만큼 비운다 -->
<div style="height: 56px" aria-hidden="true"></div>

<div class="page">
	<header class="head">
		<div class="head-left">
			<a class="back" href="{base}/map">← 산업지도</a>
			<h1>변화 감지</h1>
			<p class="lead">
				한국 상장사 중 최근 1년 사이 <strong>유의미하게 변한</strong> 회사를 카테고리별로. ROE는 최근 12개월과 1년 전 12개월, 매출은
				최신 분기와 작년 같은 분기, 부채비율은 최신 분기말과 작년 같은 분기말을 비교합니다.
			</p>
		</div>
		{#if data.meta?.dataAsOf}
			<FreshnessBadge dataAsOf={data.meta.dataAsOf} variant="compact" />
		{/if}
	</header>

	<!-- 카테고리 탭 -->
	<nav class="tabs">
		{#each CATEGORY_ORDER as key (key)}
			{const cat = $derived(data.movers.categories?.[key])}
			{#if cat}
				<button
					class={['tab', { active: activeTab === key }]}
					onclick={() => (activeTab = key)}
					style:border-bottom-color={activeTab === key ? CATEGORY_COLORS[key] : 'transparent'}
				>
					<span class="tab-title">{cat.title}</span>
					<span class="tab-count">{cat.entries.length}</span>
				</button>
			{/if}
		{/each}
	</nav>

	<!-- 설명 + 액션 -->
	{#if data.movers.categories?.[activeTab]}
		{const cat = $derived(data.movers.categories[activeTab])}
		<div class="cat-head">
			<p class="cat-desc">{cat.description}</p>
			<button class="copy-md" onclick={() => copyMarkdown(cat.entries, cat.title)}>
				Markdown 복사
			</button>
		</div>

		<!-- 테이블 -->
		<div class="table-wrap">
			<table>
				<thead>
					<tr>
						<th>회사</th>
						<th>산업</th>
						<th class="num">ROE</th>
						<th class="num">ROE Δ</th>
						<th class="num">분기 매출 YoY</th>
						<th class="num">부채 Δ</th>
						<th>신호</th>
						<th></th>
					</tr>
				</thead>
				<tbody>
					{#each cat.entries as e (e.stockCode)}
						<tr>
							<td>
								<div class="cell-main">
									<a href={companyHref(e.stockCode, $companyPageCodes)} class="name">{e.corpName}</a>
									<span class="code">{e.stockCode}</span>
								</div>
							</td>
							<td>
								<a href="{base}/map?industry={e.industry}" class="ind">{e.industryName}</a>
							</td>
							<td class="num">{e.roe !== null && e.roe !== undefined ? `${e.roe}%` : '-'}</td>
							<td class="num" style:color={e.roeDelta > 0 ? 'var(--dl-up)' : e.roeDelta < 0 ? 'var(--dl-down)' : 'var(--dl-tool-ink-dim)'}>
								{e.roeDelta !== null && e.roeDelta !== undefined
									? `${e.roeDelta > 0 ? '+' : ''}${e.roeDelta}%p`
									: '-'}
							</td>
							<td class="num" style:color={e.revenueYoyPct > 0 ? 'var(--dl-up)' : e.revenueYoyPct < 0 ? 'var(--dl-down)' : 'var(--dl-tool-ink-dim)'}>
								{e.revenueYoyPct !== null && e.revenueYoyPct !== undefined
									? `${e.revenueYoyPct > 0 ? '+' : ''}${e.revenueYoyPct}%`
									: '-'}
							</td>
							<td class="num" style:color={e.debtRatioDelta > 20 ? 'var(--dl-down)' : e.debtRatioDelta < 0 ? 'var(--dl-up)' : 'var(--dl-tool-ink-dim)'}>
								{e.debtRatioDelta !== null && e.debtRatioDelta !== undefined
									? `${e.debtRatioDelta > 0 ? '+' : ''}${e.debtRatioDelta}%p`
									: '-'}
							</td>
							<td class="signal">{e.signal || ''}</td>
							<td>
								<a href={companyHref(e.stockCode, $companyPageCodes)} class="open">→ 상세</a>
							</td>
						</tr>
						{#if e.note}
							<tr class="note-row">
								<td colspan="8" class="note-cell">
									<span class="note-label">해석 참고</span>
									{e.note}
								</td>
							</tr>
						{/if}
					{/each}
				</tbody>
			</table>
		</div>
	{/if}

	<div class="disclaimer">
		{data.movers.disclaimer || ''}
	</div>
</div>

<Footer />

<style>
	.page {
		max-width: 1200px;
		margin: 0 auto;
		padding: 32px 24px 80px;
		color: var(--dl-tool-ink-print);
	}
	.head {
		display: flex;
		justify-content: space-between;
		align-items: flex-start;
		gap: 24px;
		margin-bottom: 24px;
	}
	.head-left {
		flex: 1;
	}
	.back {
		font-size: 12px;
		color: var(--dl-accent);
		text-decoration: none;
		display: inline-block;
		margin-bottom: 8px;
	}
	.back:hover {
		text-decoration: underline;
	}
	.head h1 {
		margin: 0 0 6px;
		font-size: 28px;
		font-weight: 700;
	}
	.lead {
		margin: 0;
		font-size: 14px;
		color: var(--dl-tool-ink-2);
		max-width: 720px;
	}
	.lead strong {
		color: var(--dl-tool-ink-print);
	}

	.tabs {
		display: flex;
		gap: 4px;
		margin-bottom: 18px;
		border-bottom: 1px solid var(--dl-tool-line);
		overflow-x: auto;
	}
	.tab {
		display: flex;
		align-items: center;
		gap: 6px;
		padding: 10px 14px;
		background: transparent;
		border: none;
		border-bottom: 2px solid transparent;
		color: var(--dl-tool-ink-mute);
		cursor: pointer;
		font-size: 13px;
		white-space: nowrap;
	}
	.tab:hover:not(.active) {
		color: var(--dl-tool-ink-2);
		background: color-mix(in srgb, var(--dl-tool-line) 40%, transparent);
	}
	.tab.active {
		color: var(--dl-tool-ink-print);
		font-weight: 600;
	}
	.tab-count {
		font-size: 10px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		color: var(--dl-tool-ink-dim);
		background: var(--dl-bg-base);
		padding: 2px 6px;
		border-radius: 8px;
	}

	.cat-head {
		display: flex;
		justify-content: space-between;
		align-items: flex-end;
		gap: 16px;
		margin-bottom: 12px;
	}
	.cat-desc {
		margin: 0;
		color: var(--dl-tool-ink-mute);
		font-size: 13px;
		line-height: 1.6;
	}
	.copy-md {
		padding: 8px 12px;
		background: var(--dl-tool-line);
		border: 1px solid var(--dl-tool-line-3);
		border-radius: 6px;
		color: var(--dl-tool-ink-2);
		font-size: 12px;
		cursor: pointer;
		white-space: nowrap;
	}
	.copy-md:hover {
		background: var(--dl-tool-line-strong);
		color: var(--dl-tool-ink-print);
	}

	.table-wrap {
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
		overflow-x: auto;
	}
	/* 휴대폰 폭에서는 칸을 세로로 쪼개지 않고 표를 옆으로 넘겨 본다. */
	table {
		width: 100%;
		min-width: 880px;
		border-collapse: collapse;
		font-size: 13px;
	}
	th,
	td {
		word-break: keep-all;
	}
	thead th {
		text-align: left;
		padding: 10px 12px;
		font-size: 11px;
		font-weight: 600;
		color: var(--dl-tool-ink-mute);
		text-transform: uppercase;
		letter-spacing: 0.05em;
		border-bottom: 1px solid var(--dl-tool-line);
		background: var(--dl-bg-base);
		position: sticky;
		top: 0;
	}
	thead th.num {
		text-align: right;
	}
	tbody td {
		padding: 10px 12px;
		border-bottom: 1px solid var(--dl-tool-line);
		vertical-align: top;
	}
	tbody td.num {
		text-align: right;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-weight: 600;
	}
	tbody tr:last-child td {
		border-bottom: none;
	}
	.cell-main {
		display: flex;
		flex-direction: column;
		gap: 2px;
	}
	.name {
		color: var(--dl-tool-ink-print);
		font-weight: 600;
		text-decoration: none;
	}
	.name:hover {
		color: var(--dl-accent);
	}
	.code {
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-size: 10px;
		color: var(--dl-tool-ink-dim);
	}
	.ind {
		color: var(--dl-violet);
		text-decoration: none;
	}
	.ind:hover {
		text-decoration: underline;
	}
	.signal {
		color: var(--dl-tool-ink-2);
		font-size: 12px;
	}
	.open {
		color: var(--dl-accent);
		text-decoration: none;
		font-size: 12px;
		white-space: nowrap;
	}
	.open:hover {
		text-decoration: underline;
	}
	.note-row .note-cell {
		padding: 4px 12px 10px 12px;
		font-size: 11px;
		color: var(--dl-tool-ink-dim);
		background: color-mix(in srgb, var(--dl-tool-line) 25%, transparent);
		border-bottom: 1px solid var(--dl-tool-line);
	}
	.note-label {
		color: var(--dl-tool-ink-mute);
		font-weight: 600;
		margin-right: 6px;
	}

	.disclaimer {
		margin-top: 24px;
		padding: 12px 16px;
		background: color-mix(in srgb, var(--dl-warn) 8%, transparent);
		border: 1px solid color-mix(in srgb, var(--dl-warn) 25%, transparent);
		border-radius: 6px;
		font-size: 12px;
		color: var(--dl-warn);
		line-height: 1.6;
	}
</style>
