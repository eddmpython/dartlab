<script lang="ts">
	import { companyHref, companyPageCodes, loadCompanyPageCodes } from '$lib/companyLink';
	import Header from '$lib/components/sections/Header.svelte';
	import Footer from '$lib/components/sections/Footer.svelte';
	import type { PageData } from './$types';
	import { base } from '$app/paths';
	import { FreshnessBadge, rollupProfitPool } from '@dartlab/ui-surfaces/map';

	let { data }: { data: PageData } = $props();
	let ind = $derived(data.data);
	let stages = $derived(ind.stages || []);
	let edges = $derived(ind.edges || []);

	// Profit-pool 격자 · "이익은 어느 공정 단계가 버나" (이익집중 ≠ 매출집중).
	// dual-source: 브라우저 표시용 롤업, 엔진 buildIndustrySummary 가 캐논 (07 §구멍1).
	let profitPool = $derived(rollupProfitPool(stages));
	// 마진 산출가능 stage 만 2D 플롯 (opMargin 결손 stage 는 격자 제외 · 0 채움 금지).
	let poolPlot = $derived.by(() => {
		const plottable = profitPool.filter((s) => s.opMarginPct !== null && s.revenue > 0);
		if (plottable.length === 0) return null;
		const revMax = Math.max(...plottable.map((s) => s.revenue));
		const margins = plottable.map((s) => s.opMarginPct as number);
		const yMin = Math.min(0, ...margins);
		const yMax = Math.max(0, ...margins);
		const yRange = yMax - yMin || 1;
		const cMax = Math.max(...plottable.map((s) => s.companyCount));
		const bubbles = plottable.map((s) => ({
			...s,
			xPct: revMax > 0 ? (s.revenue / revMax) * 100 : 0,
			yPct: (((s.opMarginPct as number) - yMin) / yRange) * 100,
			size: 22 + Math.sqrt(s.companyCount / (cMax || 1)) * 34
		}));
		return { bubbles, yMin, yMax, zeroPct: ((0 - yMin) / yRange) * 100 };
	});
	// 마진 결손 stage (플롯 제외 · 정직 가드)
	let poolMissing = $derived(profitPool.filter((s) => s.opMarginPct === null && s.companyCount > 0));
	function fmtMargin(v: number | null): string {
		return v === null ? '·' : `${v}%`;
	}

	// 산업 분포 밴드 (Phase C) · industryStats p10~p90. percentile 밴드만(mean±std 금지),
	// n<10 metric 숨김, 분포출처 ≠ 공식지수 라벨 (04 §3 #5/#8). 신규 계산 0.
	let distBands = $derived.by(() => {
		const dist = stats?.distribution;
		if (!dist) return [];
		const METRICS = [
			{ key: 'roe', label: 'ROE' },
			{ key: 'opMargin', label: '영업이익률' },
			{ key: 'netMargin', label: '순이익률' }
		];
		const out = [];
		for (const m of METRICS) {
			const d = dist[m.key];
			if (!d || d.n == null || d.n < 10) continue;
			const span = d.p90 - d.p10 || 1;
			const pos = (v: number) => Math.max(0, Math.min(100, ((v - d.p10) / span) * 100));
			out.push({
				label: m.label,
				n: d.n,
				p10: d.p10,
				p25: d.p25,
				median: d.median,
				p75: d.p75,
				p90: d.p90,
				p25Pct: pos(d.p25),
				medianPct: pos(d.median),
				p75Pct: pos(d.p75)
			});
		}
		return out;
	});
	let stats = $derived((data as any).stats);
	let indMovers = $derived((data as any).movers || {});
	let meta = $derived((data as any).meta);

	// Movers 총 건수 (이 산업)
	let indMoversTotal = $derived(
		(Object.values(indMovers) as any[]).reduce((s, arr: any) => s + (arr?.length || 0), 0)
	);

	function formatRev(v: number): string {
		if (v >= 10000) return `${(v / 10000).toFixed(1)}조원`;
		return `${v.toLocaleString()}억원`;
	}

	function formatAmount(v: number | null | undefined): string {
		if (!v) return '';
		if (v >= 10000) return `${(v / 10000).toFixed(1)}조`;
		return `${v.toLocaleString()}억`;
	}

	// edge: stockCode → corpName 맵핑
	let nameMap = $derived.by(() => {
		const m: Record<string, string> = {};
		for (const stage of stages) {
			for (const node of stage.nodes || []) {
				m[node.stockCode] = node.corpName;
			}
		}
		return m;
	});

	// 정밀 엣지 (amount 있는) top 20
	let preciseEdges = $derived(
		[...edges]
			.filter((e: any) => e.amount)
			.sort((a: any, b: any) => (b.amount || 0) - (a.amount || 0))
			.slice(0, 20)
	);

	loadCompanyPageCodes();
</script>

<svelte:head>
	<title>{ind.name} 산업지도 · 공정별 · 공급망 | dartlab 전자공시</title>
	<meta
		name="description"
		content={`${ind.name} 산업 ${ind.nodeCount}사의 공정별 구조, 공급망 엣지 ${edges.length}건, 총 매출 ${formatRev(ind.totalRevenue)}`}
	/>
	<meta property="og:type" content="website" />
	<meta property="og:title" content={`${ind.name} 산업지도 · dartlab`} />
	<meta
		property="og:description"
		content={`${ind.nodeCount}사 · 총매출 ${formatRev(ind.totalRevenue)} · Top ROE/성장/위험 + 공급망`}
	/>
	<meta property="og:image" content="https://eddmpython.github.io/dartlab/og-image.png" />
	<meta property="og:image:width" content="1200" />
	<meta property="og:image:height" content="630" />
	<meta name="twitter:card" content="summary_large_image" />
	<link
		rel="alternate"
		type="application/rss+xml"
		title={`${ind.name} 변화 감지 RSS`}
		href={`${base}/feed/industry/${data.id}.xml`}
	/>
</svelte:head>

<Header />
<!-- 머리글은 화면 위에 고정되어 그 높이만큼 비운다 -->
<div style="height: 56px" aria-hidden="true"></div>

<div class="wrap">
	<nav class="breadcrumb">
		<a href="{base}/map">산업지도</a>
		<span>›</span>
		<span>{ind.name}</span>
	</nav>

	<header class="head">
		<div class="head-top">
			<h1>{ind.name}</h1>
			{#if meta?.dataAsOf}
				<FreshnessBadge dataAsOf={meta.dataAsOf} variant="compact" />
			{/if}
		</div>
		<div class="stats">
			<div class="stat">
				<div class="label">기업 수</div>
				<div class="value">{ind.nodeCount}사</div>
			</div>
			<div class="stat">
				<div class="label">총 매출</div>
				<div class="value">{formatRev(ind.totalRevenue)}</div>
			</div>
			{#if stats?.avgRoe !== null && stats?.avgRoe !== undefined}
				<div class="stat">
					<div class="label">평균 ROE</div>
					<div class="value" class:pos={stats.avgRoe > 0} class:neg={stats.avgRoe < 0}>
						{stats.avgRoe}%
					</div>
				</div>
			{/if}
			{#if stats?.avgOpMargin !== null && stats?.avgOpMargin !== undefined}
				<div class="stat">
					<div class="label">평균 영업이익률</div>
					<div class="value" class:pos={stats.avgOpMargin > 0} class:neg={stats.avgOpMargin < 0}>
						{stats.avgOpMargin}%
					</div>
				</div>
			{/if}
			{#if stats?.avgCagr !== null && stats?.avgCagr !== undefined}
				<div class="stat">
					<div class="label">평균 CAGR 3Y</div>
					<div class="value" class:pos={stats.avgCagr > 0} class:neg={stats.avgCagr < 0}>
						{stats.avgCagr}%
					</div>
				</div>
			{/if}
			<div class="stat">
				<div class="label">공급망 엣지</div>
				<div class="value">{edges.length}건</div>
			</div>
		</div>
		{#if indMoversTotal > 0}
			<a class="movers-pill" href="{base}/changes">
				이 산업 이번 회계연도 급변 <strong>{indMoversTotal}건</strong> · 상세 보기 →
			</a>
		{/if}
	</header>

	<!-- Top 3 / 최고 성장 / 위험 신호 -->
	{#if stats && (stats.topRoe?.length || stats.topGrowth?.length || stats.riskFlags?.length)}
		<section class="sec rankings">
			<h2>산업 내 Top 랭킹</h2>
			<div class="rank-grid">
				{#if stats.topRoe?.length}
					<div class="rank-card">
						<div class="rank-head">
							
							<span class="rank-title">최고 수익성 (ROE)</span>
						</div>
						<ul>
							{#each stats.topRoe.slice(0, 5) as r, i (r.stockCode)}
								<li>
									<span class="rank-n">{i + 1}</span>
									<a href={companyHref(r.stockCode, $companyPageCodes)} class="rank-name">{r.corpName}</a>
									<span class="rank-val pos">{r.roe}%</span>
								</li>
							{/each}
						</ul>
					</div>
				{/if}
				{#if stats.topGrowth?.length}
					<div class="rank-card">
						<div class="rank-head">
							
							<span class="rank-title">최대 성장 (매출 CAGR)</span>
						</div>
						<ul>
							{#each stats.topGrowth.slice(0, 5) as r, i (r.stockCode)}
								<li>
									<span class="rank-n">{i + 1}</span>
									<a href={companyHref(r.stockCode, $companyPageCodes)} class="rank-name">{r.corpName}</a>
									<span class="rank-val pos">+{r.revCagr}%</span>
								</li>
							{/each}
						</ul>
					</div>
				{/if}
				{#if stats.riskFlags?.length}
					<div class="rank-card risk">
						<div class="rank-head">
							
							<span class="rank-title">위험 신호</span>
						</div>
						<ul>
							{#each stats.riskFlags.slice(0, 5) as r, i (r.stockCode)}
								<li>
									<span class="rank-n">{i + 1}</span>
									<a href={companyHref(r.stockCode, $companyPageCodes)} class="rank-name">{r.corpName}</a>
									<span class="rank-val neg">
										{r.roe !== null ? `ROE ${r.roe}%` : ''}
										{#if r.debtGrade}· {r.debtGrade}{/if}
									</span>
								</li>
							{/each}
						</ul>
					</div>
				{/if}
			</div>
		</section>
	{/if}

	<!-- 공급 흐름: 이 산업이 공급하는/받는 산업 Top 5 -->
	{#if stats && (stats.supplyTo?.length || stats.supplyFrom?.length)}
		<section class="sec flows-section">
			<h2>산업 간 공급 흐름</h2>
			<div class="flow-grid">
				{#if stats.supplyTo?.length}
					<div class="flow-col">
						<h3>이 산업이 공급하는 곳</h3>
						<ul>
							{#each stats.supplyTo as f (f.toIndustry)}
								<li>
									<a href="{base}/industry/{f.toIndustry}" class="flow-link">
										{f.toName} <span class="flow-arrow">↗</span>
									</a>
									<span class="flow-stat">{f.edgeCount}건 · {formatAmount(f.amount)}</span>
								</li>
							{/each}
						</ul>
					</div>
				{/if}
				{#if stats.supplyFrom?.length}
					<div class="flow-col">
						<h3>이 산업이 공급 받는 곳</h3>
						<ul>
							{#each stats.supplyFrom as f (f.fromIndustry)}
								<li>
									<a href="{base}/industry/{f.fromIndustry}" class="flow-link">
										↖ {f.fromName}
									</a>
									<span class="flow-stat">{f.edgeCount}건 · {formatAmount(f.amount)}</span>
								</li>
							{/each}
						</ul>
					</div>
				{/if}
			</div>
		</section>
	{/if}

	<!-- Profit-pool 격자 · 이익은 어느 단계가 버나 -->
	{#if poolPlot}
		<section class="sec">
			<h2>이익은 어느 공정 단계가 버나</h2>
			<p class="pool-sub">매출규모(가로) × 영업이익률(세로). 매출이 큰 단계가 이익률도 높은 건 아니다. 버블 크기 = 기업 수.</p>
			<div class="pool-plot" style="--zero:{poolPlot.zeroPct}%">
				<div class="pool-yaxis">
					<span>{poolPlot.yMax}%</span>
					<span class="pool-zero-label">0%</span>
					<span>{poolPlot.yMin}%</span>
				</div>
				<div class="pool-area">
					<div class="pool-zeroline"></div>
					{#each poolPlot.bubbles as b}
						<div
							class="pool-bubble"
							class:neg={(b.opMarginPct ?? 0) < 0}
							style="left:{b.xPct}%; bottom:{b.yPct}%; width:{b.size}px; height:{b.size}px"
							title="{b.name} · 영업이익률 {fmtMargin(b.opMarginPct)} · 매출 {formatRev(b.revenue)} · {b.companyCount}사 · 커버리지 {Math.round(b.coverageRatio * 100)}%"
						>
							<span class="pool-blabel">{b.name}<br /><strong>{fmtMargin(b.opMarginPct)}</strong></span>
						</div>
					{/each}
					<div class="pool-xlabel">매출규모 →</div>
				</div>
			</div>
			<p class="pool-caption">
				상장사 기준 · 영업이익률 = 매출가중(Σ영업이익/Σ매출) · 각 단계 커버리지(opMargin 산출가능 비율) 호버 표시.
				{#if poolMissing.length > 0}
					<br />마진 미상 단계(opMargin 결손, 격자 제외): {poolMissing.map((s) => `${s.name}(${s.companyCount}사)`).join(', ')}.
				{/if}
			</p>
		</section>
	{/if}

	<!-- 산업 분포 밴드 (Phase C) -->
	{#if distBands.length > 0}
		<section class="sec">
			<h2>산업 분포 (p10~p90)</h2>
			<p class="pool-sub">상자 = 중위 50%(p25~p75), 세로선 = 중앙값. 절대값보다 분포 위 위치가 핵심.</p>
			<div class="dist-rows">
				{#each distBands as b}
					<div class="dist-row">
						<div class="dist-label">{b.label} <span class="dist-n">n={b.n}</span></div>
						<div class="dist-track">
							<span class="dist-end dist-lo">{b.p10}</span>
							<div class="dist-bar">
								<div class="dist-iqr" style="left:{b.p25Pct}%; right:{100 - b.p75Pct}%"></div>
								<div class="dist-median" style="left:{b.medianPct}%"></div>
							</div>
							<span class="dist-end dist-hi">{b.p90}</span>
						</div>
					</div>
				{/each}
			</div>
			<p class="pool-caption">
				분포출처: industryStats(KSIC 섹터·동일가중·상장 primary사) · KRX 시총가중 업종지수 아님.
				n&lt;10 지표는 표시 생략.
			</p>
		</section>
	{/if}

	<!-- 공정 흐름 -->
	{#if stages.length > 0}
		<section class="sec">
			<h2>공정 흐름</h2>
			<div class="flow">
				{#each stages as stage, i}
					<div class="stage-col">
						<div class="stage-header">
							<div class="stage-name">{stage.name}</div>
							<div class="stage-meta">{stage.nodes?.length || 0}사</div>
						</div>
						<ul class="stage-list">
							{#each (stage.nodes || []).slice(0, 8) as n}
								<li>
									<a href={companyHref(n.stockCode, $companyPageCodes)} class="stage-company">
										<span class="c-name">{n.corpName}</span>
										<span class="c-rev">{formatRev(n.revenue)}</span>
									</a>
								</li>
							{/each}
							{#if (stage.nodes?.length || 0) > 8}
								<li class="more">+{(stage.nodes?.length || 0) - 8}사 더</li>
							{/if}
						</ul>
					</div>
					{#if i < stages.length - 1}
						<div class="flow-arrow">→</div>
					{/if}
				{/each}
			</div>
		</section>
	{/if}

	<!-- 공정별 랭킹 카드 -->
	{#if stages.length > 0}
		<section class="sec">
			<h2>공정별 톱5</h2>
			<div class="rank-grid">
				{#each stages as stage}
					<div class="rank-card">
						<div class="rank-header">
							<span class="rank-name">{stage.name}</span>
							<span class="rank-count">{stage.nodes?.length || 0}사</span>
						</div>
						<ol class="rank-list">
							{#each (stage.nodes || []).slice(0, 5) as n, i}
								<li>
									<span class="rank-num">{i + 1}</span>
									<a href={companyHref(n.stockCode, $companyPageCodes)} class="rank-link">
										<span>{n.corpName}</span>
										<span class="rank-rev">{formatRev(n.revenue)}</span>
									</a>
								</li>
							{/each}
						</ol>
					</div>
				{/each}
			</div>
		</section>
	{/if}

	<!-- 정밀 공급망 엣지 top 20 -->
	{#if preciseEdges.length > 0}
		<section class="sec">
			<h2>주요 공급 관계 (거래금액 공개분 {preciseEdges.length}건)</h2>
			<div class="edge-table">
				<table>
					<thead>
						<tr>
							<th>공급사</th>
							<th></th>
							<th>고객사</th>
							<th>품목</th>
							<th class="num">거래금액</th>
							<th class="num">의존도</th>
							<th>출처</th>
						</tr>
					</thead>
					<tbody>
						{#each preciseEdges as e}
							<tr>
								<td>
									<a href={companyHref(e.from, $companyPageCodes)} class="e-link">
										{nameMap[e.from] || e.from}
									</a>
								</td>
								<td class="arrow">→</td>
								<td>
									<a href={companyHref(e.to, $companyPageCodes)} class="e-link">
										{nameMap[e.to] || e.to}
									</a>
								</td>
								<td class="product">{e.product || '-'}</td>
								<td class="num amount">{formatAmount(e.amount)}원</td>
								<td class="num dep">{e.ratio != null ? e.ratio.toFixed(1) + '%' : '·'}</td>
								<td>
									<span
										class="src-chip"
										class:strong={e.source === 'docs_table'}
										class:weak={e.source === 'docs'}
										title={e.source === 'docs_table' ? '공시 표 추출(강)' : e.source === 'docs' ? '본문 언급(약)' : e.source === 'network' ? '출자 관계' : e.source}
									>{e.source || '·'}</span>
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
			<p class="pool-caption">
				의존도 = 공급사가 신고한 매출처 의존도(사업보고서 「주요 매출처/매입처」 공시 추출). 추출 누락분은 '·'(0 채움 안 함).
				상장 그래프·금액 공개분 한정 · 전체 거래의 일부다.
			</p>
		</section>
	{/if}
</div>

<Footer />

<style>
	.wrap {
		max-width: 1200px;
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
	.breadcrumb a:hover {
		text-decoration: underline;
	}
	.breadcrumb span {
		margin: 0 6px;
	}

	h1 {
		margin: 0 0 16px;
		font-size: 32px;
		color: var(--dl-tool-ink-print);
	}
	h2 {
		font-size: 13px;
		color: var(--dl-tool-ink-mute);
		text-transform: uppercase;
		letter-spacing: 0.05em;
		margin: 0 0 12px;
		font-weight: 600;
	}

	.head-top {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 16px;
		flex-wrap: wrap;
		margin-bottom: 16px;
	}

	.stats {
		display: grid;
		grid-template-columns: repeat(6, minmax(0, 1fr));
		gap: 12px;
		padding: 16px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 10px;
	}
	.stat .label {
		font-size: 11px;
		color: var(--dl-tool-ink-mute);
		margin-bottom: 4px;
	}
	.stat .value {
		font-size: 18px;
		font-weight: 600;
		color: var(--dl-tool-ink-print);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.stat .value.pos {
		color: var(--dl-up);
	}
	.stat .value.neg {
		color: var(--dl-down);
	}

	.movers-pill {
		display: inline-block;
		margin-top: 12px;
		padding: 8px 14px;
		background: color-mix(in srgb, var(--dl-warn) 8%, transparent);
		border: 1px solid color-mix(in srgb, var(--dl-warn) 35%, transparent);
		border-radius: 999px;
		color: var(--dl-warn);
		text-decoration: none;
		font-size: 12px;
	}
	.movers-pill:hover {
		background: color-mix(in srgb, var(--dl-warn) 15%, transparent);
	}
	.movers-pill strong {
		color: var(--dl-tool-ink-print);
	}

	.sec {
		margin-top: 28px;
	}

	/* Top 랭킹 */
	.rank-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 12px;
	}
	.rank-card {
		padding: 14px 16px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
	}
	.rank-card.risk {
		border-color: color-mix(in srgb, var(--dl-bad) 30%, transparent);
	}
	.rank-head {
		display: flex;
		align-items: center;
		gap: 8px;
		margin-bottom: 10px;
	}
	.rank-icon {
		font-size: 18px;
	}
	.rank-title {
		font-size: 13px;
		font-weight: 600;
		color: var(--dl-tool-ink-print);
	}
	.rank-card ul {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	.rank-card li {
		display: grid;
		grid-template-columns: 20px 1fr auto;
		gap: 8px;
		align-items: center;
		padding: 5px 0;
		border-bottom: 1px dashed var(--dl-tool-line);
		font-size: 12px;
	}
	.rank-card li:last-child {
		border-bottom: none;
	}
	.rank-n {
		color: var(--dl-tool-ink-dim);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-size: 11px;
	}
	.rank-name {
		color: var(--dl-tool-ink-2);
		text-decoration: none;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.rank-name:hover {
		color: var(--dl-accent);
	}
	.rank-val {
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-weight: 600;
	}
	.rank-val.pos {
		color: var(--dl-up);
	}
	.rank-val.neg {
		color: var(--dl-down);
	}

	/* 공급 흐름 */
	.flows-section .flow-grid {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 12px;
	}
	.flow-col {
		padding: 14px 16px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
	}
	.flow-col h3 {
		margin: 0 0 10px;
		font-size: 12px;
		color: var(--dl-tool-ink-mute);
		text-transform: uppercase;
		letter-spacing: 0.05em;
	}
	.flow-col ul {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	.flow-col li {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 6px 0;
		border-bottom: 1px dashed var(--dl-tool-line);
	}
	.flow-col li:last-child {
		border-bottom: none;
	}
	.flow-link {
		color: var(--dl-accent);
		text-decoration: none;
		font-size: 13px;
	}
	.flow-link:hover {
		text-decoration: underline;
	}
	.flow-arrow {
		color: var(--dl-tool-ink-mute);
		font-size: 11px;
	}
	.flow-stat {
		color: var(--dl-tool-ink-mute);
		font-size: 11px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}

	@media (max-width: 900px) {
		.rank-grid,
		.flows-section .flow-grid {
			grid-template-columns: 1fr;
		}
	}

	/* 공정 흐름 */
	.flow {
		display: flex;
		gap: 4px;
		align-items: stretch;
		overflow-x: auto;
		padding: 16px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 10px;
	}
	.stage-col {
		flex: 1;
		min-width: 140px;
		background: var(--dl-bg-base);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
		padding: 10px;
	}
	.stage-header {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		padding-bottom: 8px;
		border-bottom: 1px solid var(--dl-tool-line);
		margin-bottom: 8px;
	}
	.stage-name {
		font-size: 14px;
		font-weight: 600;
		color: var(--dl-accent);
	}
	.stage-meta {
		font-size: 11px;
		color: var(--dl-tool-ink-dim);
	}
	.stage-list {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	.stage-list li {
		padding: 4px 0;
	}
	.stage-company {
		display: flex;
		justify-content: space-between;
		gap: 6px;
		font-size: 12px;
		text-decoration: none;
		color: var(--dl-tool-ink-2);
	}
	.stage-company:hover .c-name {
		color: var(--dl-accent);
	}
	.c-name {
		color: var(--dl-tool-ink-print);
		font-weight: 500;
	}
	.c-rev {
		color: var(--dl-accent);
		font-size: 10px;
	}
	.more {
		font-size: 11px;
		color: var(--dl-tool-ink-dim);
		font-style: italic;
		padding-top: 4px;
	}
	.flow-arrow {
		display: flex;
		align-items: center;
		color: var(--dl-tool-ink-faint);
		font-size: 18px;
		padding: 0 2px;
	}

	/* 공정별 랭킹 */
	.rank-grid {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
		gap: 12px;
	}
	.rank-card {
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 10px;
		padding: 14px;
	}
	.rank-header {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		margin-bottom: 8px;
	}
	.rank-name {
		font-size: 13px;
		font-weight: 600;
		color: var(--dl-tool-ink-print);
	}
	.rank-count {
		font-size: 11px;
		color: var(--dl-tool-ink-dim);
	}
	.rank-list {
		list-style: none;
		padding: 0;
		margin: 0;
		counter-reset: rank;
	}
	.rank-list li {
		display: flex;
		gap: 8px;
		padding: 4px 0;
		font-size: 12px;
		border-bottom: 1px solid var(--dl-tool-line);
	}
	.rank-list li:last-child {
		border-bottom: none;
	}
	.rank-num {
		color: var(--dl-tool-ink-faint);
		font-size: 11px;
		width: 16px;
		text-align: right;
	}
	.rank-link {
		display: flex;
		justify-content: space-between;
		flex: 1;
		text-decoration: none;
		color: var(--dl-tool-ink-2);
	}
	.rank-link:hover {
		color: var(--dl-accent);
	}
	.rank-rev {
		color: var(--dl-accent);
		font-size: 11px;
	}

	/* 엣지 테이블 */
	.edge-table {
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 10px;
		overflow: hidden;
	}
	table {
		width: 100%;
		border-collapse: collapse;
		font-size: 13px;
	}
	th {
		background: var(--dl-bg-base);
		text-align: left;
		padding: 10px 12px;
		color: var(--dl-tool-ink-mute);
		font-size: 11px;
		text-transform: uppercase;
		letter-spacing: 0.05em;
		font-weight: 600;
	}
	th.num,
	td.num {
		text-align: right;
	}
	td {
		padding: 8px 12px;
		border-top: 1px solid var(--dl-tool-line);
		color: var(--dl-tool-ink-2);
	}
	td.arrow {
		color: var(--dl-tool-ink-faint);
		text-align: center;
	}
	td.product {
		color: var(--dl-tool-ink-mute);
		font-size: 12px;
	}
	td.amount {
		color: var(--dl-accent);
		font-weight: 600;
	}
	.e-link {
		color: var(--dl-tool-ink-print);
		text-decoration: none;
	}
	.e-link:hover {
		color: var(--dl-accent);
	}

	@media (max-width: 768px) {
		.stats {
			grid-template-columns: repeat(2, 1fr);
		}
		h1 {
			font-size: 24px;
		}
		.flow {
			flex-direction: column;
		}
		.flow-arrow {
			transform: rotate(90deg);
			justify-content: center;
		}
		.pool-area {
			height: 220px;
		}
	}

	/* Profit-pool 격자 */
	.pool-sub {
		margin: 4px 0 14px;
		color: var(--dl-tool-ink-mute);
		font-size: 13px;
	}
	.pool-plot {
		display: flex;
		gap: 8px;
	}
	.pool-yaxis {
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		align-items: flex-end;
		width: 44px;
		padding: 6px 0 22px;
		color: var(--dl-tool-ink-dim);
		font-size: 11px;
		font-variant-numeric: tabular-nums;
	}
	.pool-zero-label {
		color: var(--dl-tool-ink-faint);
	}
	.pool-area {
		position: relative;
		flex: 1;
		height: 280px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
		margin-bottom: 18px;
	}
	.pool-zeroline {
		position: absolute;
		left: 0;
		right: 0;
		bottom: var(--zero, 50%);
		border-top: 1px dashed var(--dl-tool-line-strong);
	}
	.pool-bubble {
		position: absolute;
		transform: translate(-50%, 50%);
		border-radius: 50%;
		background: color-mix(in srgb, var(--dl-up) 22%, transparent);
		border: 1.5px solid var(--dl-up);
		display: flex;
		align-items: center;
		justify-content: center;
		text-align: center;
		cursor: default;
	}
	.pool-bubble.neg {
		background: color-mix(in srgb, var(--dl-down) 22%, transparent);
		border-color: var(--dl-down);
	}
	.pool-blabel {
		font-size: 10px;
		line-height: 1.15;
		color: var(--dl-tool-ink);
		white-space: nowrap;
		pointer-events: none;
	}
	.pool-blabel strong {
		font-size: 11px;
		font-variant-numeric: tabular-nums;
	}
	.pool-xlabel {
		position: absolute;
		right: 8px;
		bottom: 4px;
		color: var(--dl-tool-ink-dim);
		font-size: 11px;
	}
	.pool-caption {
		margin: 0;
		color: var(--dl-tool-ink-dim);
		font-size: 12px;
		line-height: 1.5;
	}

	/* 산업 분포 밴드 */
	.dist-rows {
		display: flex;
		flex-direction: column;
		gap: 14px;
		margin-bottom: 14px;
	}
	.dist-row {
		display: grid;
		grid-template-columns: 110px 1fr;
		align-items: center;
		gap: 12px;
	}
	.dist-label {
		font-size: 13px;
		color: var(--dl-tool-ink);
	}
	.dist-n {
		color: var(--dl-tool-ink-dim);
		font-size: 11px;
	}
	.dist-track {
		display: grid;
		grid-template-columns: 48px 1fr 48px;
		align-items: center;
		gap: 6px;
	}
	.dist-end {
		font-size: 11px;
		color: var(--dl-tool-ink-dim);
		font-variant-numeric: tabular-nums;
	}
	.dist-hi {
		text-align: right;
	}
	.dist-bar {
		position: relative;
		height: 18px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-tool-line);
		border-radius: 4px;
	}
	.dist-iqr {
		position: absolute;
		top: 0;
		bottom: 0;
		background: color-mix(in srgb, var(--dl-accent) 26%, transparent);
		border-left: 1px solid var(--dl-accent);
		border-right: 1px solid var(--dl-accent);
	}
	.dist-median {
		position: absolute;
		top: -2px;
		bottom: -2px;
		width: 2px;
		background: var(--dl-tool-ink);
		transform: translateX(-1px);
	}

	/* 공급 관계 의존도·출처 */
	.edge-table .dep {
		color: var(--dl-tool-ink-2);
		font-variant-numeric: tabular-nums;
	}
	.src-chip {
		display: inline-block;
		padding: 1px 6px;
		border-radius: 4px;
		font-size: 11px;
		background: var(--dl-tool-line);
		color: var(--dl-tool-ink-mute);
		border: 1px solid var(--dl-tool-line-strong);
	}
	.src-chip.strong {
		color: var(--dl-up);
		border-color: color-mix(in srgb, var(--dl-up) 40%, transparent);
	}
	.src-chip.weak {
		color: var(--dl-tool-ink-dim);
	}
</style>
