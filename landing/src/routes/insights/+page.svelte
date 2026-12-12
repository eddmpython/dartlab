<script lang="ts">
	import { companyHref, companyPageCodes, loadCompanyPageCodes } from '$lib/companyLink';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import type { PageData } from './$types';
	import { base } from '$app/paths';

	let { data }: { data: PageData } = $props();
	let rankings = $derived(data.data.rankings);
	let total = $derived(data.data.totalCompanies);

	let order = [
		'concentrated',
		'diversified',
		'connected',
		'diverseIndustries',
		'dependent',
	];

	function formatRev(v: number): string {
		if (!v) return '-';
		if (v >= 10000) return `${(v / 10000).toFixed(1)}조원`;
		return `${v.toLocaleString()}억원`;
	}

	function hhiColor(hhi: number): string {
		if (hhi >= 2500) return 'var(--dl-down)';
		if (hhi >= 1500) return 'var(--dl-orange)';
		if (hhi > 0) return 'var(--dl-up)';
		return 'var(--dl-tool-ink-dim)';
	}
	loadCompanyPageCodes();
</script>

<svelte:head>
	<title>인사이트 랭킹 · 공급망 집중도 · 허브 기업 | dartlab 전자공시</title>
	<meta
		name="description"
		content={`한국 상장사 ${total}개 공급망 인사이트 랭킹. 집중도, 분산도, 허브 기업, 의존도 위험.`}
	/>
</svelte:head>

<Header />
<!-- 머리글은 화면 위에 고정되어 그 높이만큼 비운다 -->
<div style="height: 56px" aria-hidden="true"></div>

<div class="wrap">
	<nav class="breadcrumb">
		<a href="{base}/map">산업지도</a>
		<span>›</span>
		<span>인사이트 랭킹</span>
	</nav>

	<header class="head">
		<h1>공급망 인사이트 랭킹</h1>
		<p class="sub">상위 {total}사 공시 기반 자동 생성. 주 1회 갱신.</p>
	</header>

	{#each order as key}
		{#if rankings[key]}
			<section class="sec">
				<header class="sec-head">
					<h2>{rankings[key].title}</h2>
					<p class="desc">{rankings[key].description}</p>
				</header>
				<div class="rank-list">
					{#each rankings[key].entries as e, i}
						<a href={companyHref(e.stockCode, $companyPageCodes)} class="rank-item">
							<div class="rank-num">{i + 1}</div>
							<div class="rank-body">
								<div class="rank-name">{e.corpName}</div>
								<div class="rank-meta">
									<span class="industry">{e.industry}</span>
									<span class="sep">·</span>
									<span>{formatRev(e.revenue)}</span>
								</div>
							</div>
							<div class="rank-metric">
								{#if key === 'concentrated' || key === 'diversified'}
									<div class="m-val" style="color: {hhiColor(e.hhi)}">
										HHI {e.hhi.toLocaleString()}
									</div>
									<div class="m-sub">Top3 {e.top3Ratio}%</div>
								{:else if key === 'connected'}
									<div class="m-val">{e.supplierCount + e.customerCount}관계</div>
									<div class="m-sub">공급 {e.supplierCount} · 고객 {e.customerCount}</div>
								{:else if key === 'diverseIndustries'}
									<div class="m-val">{e.industryDiversity}산업</div>
									<div class="m-sub">공급사 {e.supplierCount}사</div>
								{:else if key === 'dependent'}
									<div class="m-val" style="color: var(--dl-down)">{e.top1Ratio}%</div>
									<div class="m-sub">단일 공급사 비중</div>
								{/if}
							</div>
						</a>
					{/each}
				</div>
			</section>
		{/if}
	{/each}

	<footer class="foot">
		<a href="{base}/map" class="btn">전체 산업지도 →</a>
	</footer>
</div>

<Footer />

<style>
	.wrap {
		max-width: 1100px;
		margin: 0 auto;
		padding: 24px 16px;
		background: var(--dl-bg-base);
		color: var(--dl-tool-ink-print);
		min-height: 100vh;
	}
	.breadcrumb {
		font-size: 13px;
		color: var(--dl-tool-ink-mute);
		margin-bottom: 16px;
	}
	.breadcrumb a {
		color: var(--dl-accent);
		text-decoration: none;
	}
	.breadcrumb span {
		margin: 0 6px;
	}

	.head {
		margin-bottom: 32px;
	}
	h1 {
		margin: 0 0 6px;
		font-size: 32px;
	}
	.sub {
		margin: 0;
		font-size: 13px;
		color: var(--dl-tool-ink-mute);
	}

	.sec {
		margin-bottom: 32px;
	}
	.sec-head {
		margin-bottom: 12px;
	}
	h2 {
		margin: 0 0 4px;
		font-size: 16px;
		color: var(--dl-tool-ink-print);
	}
	.desc {
		margin: 0;
		font-size: 12px;
		color: var(--dl-tool-ink-mute);
	}

	.rank-list {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
		gap: 8px;
	}
	.rank-item {
		display: flex;
		gap: 12px;
		align-items: center;
		padding: 10px 14px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
		text-decoration: none;
		color: inherit;
		transition: border-color 0.15s;
	}
	.rank-item:hover {
		border-color: var(--dl-accent);
	}
	.rank-num {
		font-size: 18px;
		font-weight: 700;
		color: var(--dl-tool-ink-faint);
		width: 24px;
		text-align: right;
	}
	.rank-body {
		flex: 1;
		min-width: 0;
	}
	.rank-name {
		font-size: 14px;
		font-weight: 600;
		color: var(--dl-tool-ink-print);
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.rank-meta {
		font-size: 11px;
		color: var(--dl-tool-ink-mute);
		margin-top: 2px;
	}
	.industry {
		color: var(--dl-accent);
	}
	.sep {
		margin: 0 4px;
		color: var(--dl-tool-ink-faint);
	}
	.rank-metric {
		text-align: right;
	}
	.m-val {
		font-size: 13px;
		font-weight: 700;
		color: var(--dl-tool-ink-print);
	}
	.m-sub {
		font-size: 10px;
		color: var(--dl-tool-ink-dim);
		margin-top: 2px;
	}

	.foot {
		margin-top: 24px;
		text-align: center;
	}
	.btn {
		display: inline-block;
		padding: 10px 20px;
		background: var(--dl-accent);
		color: var(--dl-bg-base);
		border-radius: 6px;
		text-decoration: none;
		font-weight: 600;
		font-size: 13px;
	}
	.btn:hover {
		background: var(--dl-accent);
	}
</style>
