<script lang="ts">
	import { siteColor } from '../../siteColors';
	import Sparkline from './Sparkline.svelte';
	import RadarChart from './RadarChart.svelte';
	import FreshnessBadge from './FreshnessBadge.svelte';
	import CompanyCardDeep from './CompanyCardDeep.svelte';
	import { supplyConcentration, supplyIndustryCounts } from '../supplyConcentration';

	interface Props {
		// ecosystem.json 노드 (기본 정보 + scan 지표 4종)
		node: any;
		// companies/{code}.json (있으면 풍부한 데이터, 없으면 null)
		detail: any | null;
		loading?: boolean;
		// industryStats.json[node.industry] · 업종 분포 통계
		industryStat?: any | null;
		industries?: { id: string; name: string }[];
		// meta.json.dataAsOf · 신선도 표시
		dataAsOf?: Record<string, string | null | undefined> | null;
		// 닫기
		onClose?: () => void;
		// "띄우기" · 플로팅 윈도우로 detach
		onDetach?: (stockCode: string) => void;
		compareDisabled?: boolean;
		// 플로팅 모드에선 "띄우기" 버튼 숨김
		detached?: boolean;
		// 충격 시뮬레이션
		onShock?: (stockCode: string) => void;
		// movers 이상 신호 (이 회사에 해당하면)
		moverSignal?: string | null;
		// 셸 base 경로(블로그 링크 등 에셋) · $app/paths 무결합(포터블 surface). 셸이 주입.
		basePath?: string;
		// 이 회사를 연 채로 이동하는 화면 · 셸이 이름과 주소를 준다(미주입이면 줄을 숨긴다)
		screens?: { key: string; label: string; href: string }[];
	}

	let {
		node,
		detail,
		loading = false,
		industryStat = null,
		industries = [],
		dataAsOf = null,
		onClose,
		onDetach,
		compareDisabled = false,
		detached = false,
		onShock,
		moverSignal = null,
		basePath = '',
		screens = []
	}: Props = $props();

	let aiExpanded = $state(false);
	let activeTab: 'summary' | 'deep' = $state('summary');

	function fmtKor(v: number | null | undefined, suffix = '원'): string {
		if (v === null || v === undefined || isNaN(v)) return '-';
		const abs = Math.abs(v);
		if (abs >= 1e12) return `${(v / 1e12).toFixed(1)}조${suffix}`;
		if (abs >= 1e8) return `${Math.round(v / 1e8).toLocaleString()}억${suffix}`;
		return `${v.toLocaleString()}${suffix}`;
	}

	function pct(v: number | null | undefined, digits = 1): string {
		if (v === null || v === undefined || isNaN(v)) return '-';
		return `${v.toFixed(digits)}%`;
	}

	// 5년 시계열 (있으면)
	let financials = $derived(detail?.financials5y || []);
	let years = $derived(financials.map((f: any) => String(f.year ?? '').slice(-2)));
	let salesSeries = $derived(financials.map((f: any) => f.sales ?? null));
	let opSeries = $derived(financials.map((f: any) => f.operating_profit ?? null));
	let netSeries = $derived(financials.map((f: any) => f.net_profit ?? null));
	let latest = $derived(financials.length ? financials[financials.length - 1] : null);

	// peer 분위 (industryRank 가 있으면 → percentile)
	let peerPct = $derived.by(() => {
		if (!node?.industryRank || !node?.industryPeerCount) return null;
		const rank = node.industryRank;
		const peer = node.industryPeerCount;
		// rank 1 = top → percentile 100, rank N = bottom → 0
		return Math.round(((peer - rank) / (peer - 1 || 1)) * 100);
	});

	// 5축 레이더 데이터 (수익성/성장/안정성/품질/지배구조)
	let radarAxes = $derived.by(() => {
		// 수익성: ROE → 0~100 (ROE -10=0, 20=100)
		const profitScore = node.roe != null ? Math.min(100, Math.max(0, ((node.roe + 10) / 30) * 100)) : 50;
		// 성장: CAGR → 0~100 (-10=0, 30=100)
		const growthScore = node.revCagr != null ? Math.min(100, Math.max(0, ((node.revCagr + 10) / 40) * 100)) : 50;
		// 안정성: 부채비율 역변환 (50=100, 400=0)
		const stabilityScore = node.debtRatio != null ? Math.min(100, Math.max(0, ((400 - node.debtRatio) / 350) * 100)) : 50;
		// 품질: 등급 → 점수
		const qMap: Record<string, number> = { '우수': 90, '양호': 70, '보통': 50, '주의': 30, '위험': 10 };
		const qualityScore = qMap[node.qualGrade] ?? 50;
		// 지배구조: 등급 → 점수
		const gMap: Record<string, number> = { 'A': 90, 'B': 70, 'C': 50, 'D': 30, 'E': 10 };
		const govScore = gMap[node.govGrade] ?? 50;

		return [
			{ label: '수익성', value: profitScore, benchmark: 50 },
			{ label: '성장', value: growthScore, benchmark: 50 },
			{ label: '안정성', value: stabilityScore, benchmark: 50 },
			{ label: '품질', value: qualityScore, benchmark: 50 },
			{ label: '지배구조', value: govScore, benchmark: 50 }
		];
	});

	// 레이더에 표시할 데이터가 있는지 확인
	let hasRadarData = $derived(
		node.roe != null || node.revCagr != null || node.debtRatio != null
	);

	let supplyInsights = $derived(detail?.supplyInsights || {});
	let aiInsight = $derived(detail?.aiInsight || null);
	let blogPosts = $derived(detail?.blogPosts || []);

	// 정밀 거래 Top 5 (amount 큰 순)
	let topPreciseEdges = $derived.by(() => {
		const all: any[] = [];
		for (const s of detail?.suppliers || []) {
			if (s.amount && s.amount > 0) all.push({ ...s, kind: '공급' });
		}
		for (const c of detail?.customers || []) {
			if (c.amount && c.amount > 0) all.push({ ...c, kind: '고객' });
		}
		all.sort((a, b) => (b.amount || 0) - (a.amount || 0));
		return all.slice(0, 5);
	});

	function colorByMetric(value: number | null, kind: 'roe' | 'op' | 'debt' | 'cagr'): string {
		if (value === null || value === undefined) return 'var(--cc-muted)';
		if (kind === 'debt') {
			if (value >= 200) return 'var(--cc-bad)';
			if (value >= 100) return 'var(--cc-warn)';
			return 'var(--cc-good)';
		}
		// roe/op/cagr: positive = good
		const thresholds = { roe: [0, 10, 20], op: [0, 10, 20], cagr: [0, 10, 20] }[kind];
		if (value >= thresholds[2]) return 'var(--cc-good)';
		if (value >= thresholds[1]) return 'var(--cc-fair)';
		if (value >= thresholds[0]) return 'var(--cc-warn)';
		return 'var(--cc-bad)';
	}

	// ── 업종 정규화 ──
	// industryStat.distribution[metric] = {n, p10, p25, median, p75, p90, mean, std}
	// 반환: 백분위(0~100), z-score, 색상 · 표본 작으면 null
	function normalize(
		value: number | null | undefined,
		metric: 'roe' | 'opMargin' | 'debtRatio' | 'revCagr'
	): { percentile: number; zScore: number; color: string; n: number } | null {
		if (value === null || value === undefined || isNaN(value)) return null;
		const dist = industryStat?.distribution?.[metric];
		if (!dist || dist.n < 3) return null;

		// 선형 보간 백분위 계산
		const quantiles = [
			{ q: 10, v: dist.p10 },
			{ q: 25, v: dist.p25 },
			{ q: 50, v: dist.median },
			{ q: 75, v: dist.p75 },
			{ q: 90, v: dist.p90 }
		];
		let percentile: number;
		if (value <= quantiles[0].v) percentile = 10 * (value / (quantiles[0].v || 1));
		else if (value >= quantiles[4].v) percentile = 90 + 10 * Math.min(1, (value - quantiles[4].v) / Math.abs(quantiles[4].v - quantiles[2].v || 1));
		else {
			percentile = 90;
			for (let i = 0; i < quantiles.length - 1; i++) {
				if (value >= quantiles[i].v && value <= quantiles[i + 1].v) {
					const span = quantiles[i + 1].v - quantiles[i].v || 1;
					percentile = quantiles[i].q + (value - quantiles[i].v) / span * (quantiles[i + 1].q - quantiles[i].q);
					break;
				}
			}
		}
		percentile = Math.max(0, Math.min(100, percentile));

		const zScore = dist.std > 0 ? (value - dist.mean) / dist.std : 0;

		// 역방향(debtRatio) 고려 · 낮을수록 좋음
		const invert = metric === 'debtRatio';
		const goodness = invert ? 100 - percentile : percentile;
		let color: string;
		if (goodness >= 80) color = 'var(--cc-good)';
		else if (goodness >= 50) color = 'var(--cc-fair)';
		else if (goodness >= 20) color = 'var(--cc-warn)';
		else color = 'var(--cc-bad)';

		return { percentile, zScore, color, n: dist.n };
	}

	// 거래금액이 확인되지 않으면 null · 낮은 집중도(분산)와 구분한다
	let concentration = $derived(supplyConcentration(supplyInsights));
	let supplyIndustries = $derived(supplyIndustryCounts(supplyInsights.topSupplyIndustries, industries));
</script>

<div class="card">
	{#if !detached}
		<button class="close" onclick={() => onClose?.()} aria-label="닫기">✕</button>

		<!-- 1. Header -->
		<div class="head">
			<div class="head-title-row">
				<h2>{node.label}</h2>
				{#if dataAsOf}
					<FreshnessBadge {dataAsOf} variant="dot" />
				{/if}
			</div>
			<p class="code">{node.id}</p>
			<div class="badges">
				<span class="badge industry" style:background="{node.color}20" style:color={node.color}>
					{node.industryName}
				</span>
				{#if node.stageName || node.stage}
					<span class="badge stage">{node.stageName || node.stage}</span>
				{/if}
				{#if node.role}<span class="badge role">{node.role}</span>{/if}
				{#if node.stream}<span class="badge stream">{node.stream}</span>{/if}
			</div>
		</div>
	{:else}
		<!-- FloatingCard 안: 배지만 간결하게 -->
		<div class="badges" style="padding-top: 4px;">
			<span class="badge industry" style:background="{node.color}20" style:color={node.color}>
				{node.industryName}
			</span>
			{#if node.stageName || node.stage}
				<span class="badge stage">{node.stageName || node.stage}</span>
			{/if}
			{#if node.role}<span class="badge role">{node.role}</span>{/if}
			{#if node.stream}<span class="badge stream">{node.stream}</span>{/if}
		</div>
	{/if}

	{#if screens.length}
		<nav class="screens" aria-label="{node.label} 화면">
			{#each screens as screen (screen.key)}
				<a href={screen.href}>{screen.label}</a>
			{/each}
		</nav>
	{/if}

	{#if loading}
		<div class="loading">상세 데이터 로드 중…</div>
	{/if}

	<!-- T1: 3초 요약 (headline) -->
	<div class="t1-summary">
		<!-- 방향성 배지 -->
		{#if blogPosts[0]?.direction}
			{@const dir = blogPosts[0].direction}
			<span class="direction-badge {dir === '상승' || dir === 'bullish' ? 'up' : dir === '악화' || dir === 'bearish' ? 'down' : 'hold'}">
				{dir}
			</span>
		{/if}
		{#if aiInsight?.verdict || blogPosts[0]?.verdict}
			<div class="t1-verdict">
				{aiInsight?.verdict || blogPosts[0]?.verdict}
			</div>
		{:else if aiInsight?.strengths?.[0]}
			<div class="t1-verdict">
				{aiInsight.strengths[0]}
			</div>
		{:else}
			{@const normRoe = normalize(node.roe, 'roe')}
			<div class="t1-verdict auto">
				{#if node.roe !== null && node.roe !== undefined}ROE {pct(node.roe)}{#if normRoe} (상위 {(100 - normRoe.percentile).toFixed(0)}%){/if}{/if}{#if node.revenueYoyPct !== null && node.revenueYoyPct !== undefined} · 매출 YoY {node.revenueYoyPct > 0 ? '+' : ''}{node.revenueYoyPct.toFixed(1)}%{/if}{#if node.debtGrade} · {node.debtGrade}{/if}
			</div>
		{/if}
		<div class="t1-grid">
			{#if node.revenue}
				<div class="t1-cell">
					<div class="t1-k">매출</div>
					<div class="t1-v">{fmtKor(node.revenue)}</div>
					{#if node.revenueYoyPct !== null && node.revenueYoyPct !== undefined}
						<div class="t1-d" style:color={node.revenueYoyPct > 0 ? 'var(--cc-good)' : 'var(--cc-bad)'}>
							YoY {node.revenueYoyPct > 0 ? '+' : ''}{node.revenueYoyPct.toFixed(1)}%
						</div>
					{/if}
				</div>
			{/if}
			{#if node.roe !== null && node.roe !== undefined}
				<div class="t1-cell">
					<div class="t1-k">ROE</div>
					<div class="t1-v" style:color={colorByMetric(node.roe, 'roe')}>{pct(node.roe)}</div>
					{#if node.roeDelta !== null && node.roeDelta !== undefined}
						<div class="t1-d" style:color={node.roeDelta > 0 ? 'var(--cc-good)' : 'var(--cc-bad)'}>
							YoY {node.roeDelta > 0 ? '+' : ''}{node.roeDelta}%p
						</div>
					{/if}
				</div>
			{/if}
			{#if node.industryRank}
				<div class="t1-cell">
					<div class="t1-k">산업 내</div>
					<div class="t1-v">{node.industryRank}위</div>
					<div class="t1-d">/ {node.industryPeerCount}사</div>
				</div>
			{/if}
		</div>

		<!-- 신용등급 + movers 경고 (승격) -->
		<div class="priority-badges">
			{#if detail?.creditMetrics?.grade || detail?.creditMetrics?.creditGrade}
				{@const cg = detail.creditMetrics.grade || detail.creditMetrics.creditGrade}
				<span class="priority-badge credit" title="dartlab 신용등급 (dCR)">
					dCR {cg}
				</span>
			{/if}
			{#if moverSignal}
				{@const sigLabel = ({ profitImprove: '수익성 개선', profitDecline: '수익성 악화', revenueSpike: '매출 급증', revenueDrop: '매출 급락', debtStress: '부채 스트레스', extremeWarning: '극단 경고' })[moverSignal] || moverSignal}
				{@const sigType = moverSignal.includes('Improve') || moverSignal === 'revenueSpike' ? 'good' : moverSignal === 'extremeWarning' ? 'warn' : 'bad'}
				<span class="priority-badge mover {sigType}" title="이번 회계연도 급변 감지">
					⚡ {sigLabel}
				</span>
			{/if}
		</div>

		<!-- scan 배지행 -->
		<div class="scan-badges">
			{#if node.govGrade}<span class="scan-badge" title="지배구조 등급">G:{node.govGrade}</span>{/if}
			{#if node.cfPattern}<span class="scan-badge" title="현금흐름 패턴">CF:{node.cfPattern}</span>{/if}
			{#if node.auditRisk}<span class="scan-badge" title="감사 리스크">{node.auditRisk}</span>{/if}
			{#if node.qualGrade}<span class="scan-badge" title="이익 질">Q:{node.qualGrade}</span>{/if}
			{#if node.liqGrade}<span class="scan-badge" title="유동성">L:{node.liqGrade}</span>{/if}
			{#if node.capClass}<span class="scan-badge" title="주주환원 분류">{node.capClass}</span>{/if}
			{#if node.empCount}<span class="scan-badge" title="직원수">{node.empCount.toLocaleString()}명</span>{/if}
		</div>
	</div>

	<!-- 탭 바 -->
	<div class="tab-bar">
		<button class="tab-btn" class:active={activeTab === 'summary'} onclick={() => (activeTab = 'summary')}>요약</button>
		<button class="tab-btn" class:active={activeTab === 'deep'} onclick={() => (activeTab = 'deep')}>심층</button>
	</div>

	{#if activeTab === 'summary'}
	<!-- 블로그 포스트 (있으면 맨 위에 강조) -->
	{#if blogPosts.length > 0}
		<div class="blog-banner">
			<div class="banner-title">📝 이 회사 심층 분석 글</div>
			{#each blogPosts.slice(0, 2) as post}
				<a class="blog-card featured" href="{basePath}/blog/{post.slug}" target="_blank" rel="noopener">
					<div class="blog-title">{post.title}</div>
					{#if post.verdict}
						<div class="blog-verdict">{post.verdict}</div>
					{/if}
					<div class="blog-meta">
						{#if post.direction}<span class="blog-tag">{post.direction}</span>{/if}
						{#if post.archetype}<span class="blog-tag">{post.archetype}</span>{/if}
						<span class="blog-cta">읽으러 가기 →</span>
					</div>
				</a>
			{/each}
		</div>
	{/if}

	<!-- 2. 재무 한눈에 -->
	{#if latest}
		<div class="section">
			<h3>재무 한눈에 <span class="year">{latest.year}년</span></h3>
			<div class="fin-grid">
				<div class="fin-cell">
					<div class="fin-k">매출</div>
					<div class="fin-v">{fmtKor(latest.sales)}</div>
				</div>
				<div class="fin-cell">
					<div class="fin-k">영업이익</div>
					<div class="fin-v" style:color={latest.operating_profit < 0 ? 'var(--cc-bad)' : 'var(--cc-good)'}>
						{fmtKor(latest.operating_profit)}
					</div>
				</div>
				<div class="fin-cell">
					<div class="fin-k">순이익</div>
					<div class="fin-v" style:color={latest.net_profit < 0 ? 'var(--cc-bad)' : 'var(--cc-good)'}>
						{fmtKor(latest.net_profit)}
					</div>
				</div>
				<div class="fin-cell">
					<div class="fin-k">총자산</div>
					<div class="fin-v">{fmtKor(latest.total_assets)}</div>
				</div>
			</div>
		</div>

		<!-- 3. 5년 sparkline -->
		<div class="section">
			<h3>5년 추이</h3>
			<Sparkline
				labels={years}
				series={[
					{ label: '매출', color: siteColor('accent', '#3b82f6'), values: salesSeries },
					{ label: '영업이익', color: siteColor('warn', '#10b981'), values: opSeries },
					{ label: '순이익', color: siteColor('neutral', '#d97706'), values: netSeries }
				]}
				periodLabel={`${financials[0]?.year ?? ''}~${financials[financials.length - 1]?.year ?? ''} 연도말 기준 · 출처 DART`}
			/>
		</div>
	{:else if !loading}
		<!-- enriched JSON 없는 회사 (top500 외) · 노드 정보만 표시 -->
		{#if node.revenue}
			<div class="section">
				<h3>매출</h3>
				<div class="fin-cell">
					<div class="fin-v">{fmtKor(node.revenue)}</div>
				</div>
			</div>
		{/if}
	{/if}

	<!-- 3.5 레이더 차트 (5축 한눈에) -->
	{#if hasRadarData}
		<div class="section radar-section">
			<h3>체력 진단</h3>
			<div class="radar-wrap">
				<RadarChart axes={radarAxes} size={140} />
				<span class="radar-hint">업종 평균(회색) vs 이 회사(빨강)</span>
			</div>
		</div>
	{/if}

	<!-- 4. scan 스코어 + peer 분위 -->
	{#if node.roe !== null || node.opMargin !== null || node.debtRatio !== null || node.revCagr !== null}
		<div class="section">
			<h3>
				재무 스코어
				{#if peerPct !== null}
					<span class="peer">산업 분위 {peerPct}%</span>
				{/if}
			</h3>
			<div class="scan-grid">
				{#each [
					{ key: 'roe', metric: 'roe', label: 'ROE', val: node.roe, grade: node.profGrade, delta: node.roeDelta, deltaUnit: '%p', invertDelta: false, fmt: (v: number) => pct(v) },
					{ key: 'op', metric: 'opMargin', label: '영업이익률', val: node.opMargin, grade: '', delta: node.opMarginDelta, deltaUnit: '%p', invertDelta: false, fmt: (v: number) => pct(v) },
					{ key: 'debt', metric: 'debtRatio', label: '부채비율', val: node.debtRatio, grade: node.debtGrade, delta: node.debtRatioDelta, deltaUnit: '%p', invertDelta: true, fmt: (v: number) => pct(v, 0) },
					{ key: 'cagr', metric: 'revCagr', label: '매출 CAGR', val: node.revCagr, grade: node.growthGrade, delta: null, deltaUnit: '', invertDelta: false, fmt: (v: number) => pct(v) }
				] as row (row.key)}
					{#if row.val !== null && row.val !== undefined}
						{@const norm = normalize(row.val, row.metric as any)}
						{@const dExtreme = row.delta !== null && row.delta !== undefined && Math.abs(row.delta) > 50}
						{@const dGood = row.delta !== null && row.delta !== undefined && (row.invertDelta ? row.delta < 0 : row.delta > 0)}
						<div class="scan-row">
							<div class="scan-line1">
								<span class="scan-k">{row.label}</span>
								<span
									class="scan-v"
									style:color={norm?.color || colorByMetric(row.val, row.key as any)}
								>
									{row.fmt(row.val)}
								</span>
								{#if row.delta !== null && row.delta !== undefined}
									<span
										class="scan-delta {dExtreme ? 'extreme' : dGood ? 'good' : 'bad'}"
										title={dExtreme
											? `전년 대비 ${row.delta > 0 ? '+' : ''}${row.delta}${row.deltaUnit} · 극단적 변화, 1회성/재분류 가능성 확인`
											: `전년 대비 ${row.delta > 0 ? '+' : ''}${row.delta}${row.deltaUnit}`}
									>
										{dExtreme ? '⚠ ' : dGood ? '▲ ' : '▼ '}{row.delta > 0 ? '+' : ''}{row.delta}{row.deltaUnit}
									</span>
								{/if}
								{#if row.grade}<span class="scan-grade">{row.grade}</span>{/if}
								{#if norm}
									<span class="scan-pct" title={`업종 n=${norm.n} · z=${norm.zScore.toFixed(2)}σ`}>
										상위 {(100 - norm.percentile).toFixed(0)}%
									</span>
								{/if}
							</div>
							{#if norm}
								<div class="scan-gauge" title={`업종 percentile ${norm.percentile.toFixed(0)}`}>
									<div
										class="scan-gauge-fill"
										style:width="{row.metric === 'debtRatio' ? 100 - norm.percentile : norm.percentile}%"
										style:background={norm.color}
									></div>
								</div>
							{/if}
						</div>
					{/if}
				{/each}
				{#if node.revenueYoyPct !== null && node.revenueYoyPct !== undefined}
					<div class="scan-row">
						<div class="scan-line1">
							<span class="scan-k">매출 YoY</span>
							<span
								class="scan-v"
								style:color={node.revenueYoyPct > 0 ? 'var(--cc-good)' : 'var(--cc-bad)'}
							>
								{node.revenueYoyPct > 0 ? '+' : ''}{node.revenueYoyPct.toFixed(1)}%
							</span>
							<span class="scan-grade">
								{#if node.deltaYear}{node.deltaYear - 1}→{node.deltaYear}{/if}
							</span>
						</div>
					</div>
				{/if}
			</div>
			{#if node.industryRank}
				<div class="rank-line">
					{node.industryName} 매출 순위 <strong>{node.industryRank}위</strong>
					/ {node.industryPeerCount}사
					{#if node.marketShare}· 상장사매출비중 {node.marketShare.toFixed(1)}%{/if}
				</div>
			{/if}
		</div>
	{/if}

	<!-- 5. 공급망 분석 -->
	{#if detail && supplyInsights && (supplyInsights.hhi !== undefined || supplyInsights.supplierCount)}
		<div class="section">
			<h3>공급망 구조</h3>

			<div class="hhi-card">
				<div class="hhi-head">
					<span class="hhi-label">공급 집중도</span>
					{#if concentration}
						<span class="hhi-bucket" style:color={concentration.color}>
							{concentration.label ? `${concentration.label} · ` : ''}HHI {Math.round(concentration.hhi)}
						</span>
					{:else}
						<span class="hhi-missing">거래금액 자료 부족</span>
					{/if}
				</div>
				{#if concentration}
					<div class="gauge">
						<div class="gauge-fill" style:width="{Math.min(100, concentration.hhi / 100)}%" style:background={concentration.color}></div>
					</div>
					<div class="hhi-note">
						관측 금액 기준 · Top1 <strong>{pct(concentration.top1Ratio)}</strong> · Top3 <strong>{pct(concentration.top3Ratio)}</strong>
					</div>
				{/if}
			</div>

			<div class="sup-grid">
				<div class="sup-cell">
					<div class="sup-k">공급사</div>
					<div class="sup-v">{supplyInsights.supplierCount ?? '-'}사</div>
				</div>
				<div class="sup-cell">
					<div class="sup-k">고객사</div>
					<div class="sup-v">{supplyInsights.customerCount ?? '-'}사</div>
				</div>
				<div class="sup-cell">
					<div class="sup-k">정밀 엣지</div>
					<div class="sup-v">{supplyInsights.preciseEdgeCount != null ? `${supplyInsights.preciseEdgeCount}건` : '-'}</div>
				</div>
				<div class="sup-cell">
					<div class="sup-k">산업 다양성</div>
					<div class="sup-v">{supplyInsights.industryDiversity ?? '-'}</div>
				</div>
			</div>

			{#if supplyIndustries.length}
				<div class="bar-list">
					<div class="bar-title">상위 공급 산업</div>
					{#each supplyIndustries as item}
						<div class="bar-row">
							<span class="bar-name">{item.name}</span>
							<div class="bar-track">
								<div class="bar-fill" style:width="{(item.count / supplyIndustries[0].count) * 100}%"></div>
							</div>
							<span class="bar-val">{item.count}건</span>
						</div>
					{/each}
				</div>
			{/if}
		</div>
	{/if}

	<!-- 핵심 거래 Top 5 -->
	{#if topPreciseEdges.length > 0}
		<div class="section">
			<h3>핵심 거래 (정밀 Top 5)</h3>
			<ul class="edge-list">
				{#each topPreciseEdges as e}
					<li>
						<div class="edge-row">
							<span class="edge-kind {e.kind === '공급' ? 'sup' : 'cus'}">{e.kind}</span>
							<strong>{e.corpName || e.partner?.label || '-'}</strong>
							{#if e.product}<span class="edge-prod">· {e.product}</span>{/if}
						</div>
						<div class="edge-amt">
							{Math.round(e.amount).toLocaleString()}억원
							{#if e.ratio}<span class="edge-ratio">({e.ratio}%)</span>{/if}
						</div>
					</li>
				{/each}
			</ul>
		</div>
	{/if}

	<!-- 5.5 2-hop 공급망 (있으면) -->
	{#if detail?.hop2?.hop2Neighbors?.length}
		<div class="section">
			<h3>
				2-hop 공급망
				{#if detail.hop2.hub}<span class="hop2-hub-tag">허브 · 제한됨</span>{/if}
			</h3>
			<p class="hop2-note">1-hop 이웃을 통해 연결된 회사 Top 10 · "내 공급사의 공급사"</p>
			<ul class="hop2-list">
				{#each detail.hop2.hop2Neighbors.slice(0, 10) as h (h.stockCode)}
					<li>
						<button class="hop2-far" onclick={() => onDetach?.(h.stockCode)}>{h.corpName}</button>
						<span class="hop2-via">경유: {h.viaName}</span>
					</li>
				{/each}
			</ul>
		</div>
	{/if}

	<!-- 6. AI 인사이트 + 블로그 -->
	{#if aiInsight}
		<div class="section">
			<h3>AI 분석</h3>
			{#if aiInsight.strengths?.length}
				<div class="chips">
					{#each aiInsight.strengths.slice(0, 4) as s}
						<span class="chip strength">✓ {s}</span>
					{/each}
				</div>
			{/if}
			{#if aiInsight.weaknesses?.length}
				<div class="chips">
					{#each aiInsight.weaknesses.slice(0, 4) as w}
						<span class="chip weak">⚠ {w}</span>
					{/each}
				</div>
			{/if}
			{#if aiInsight.narrative}
				<div class="narrative" class:expanded={aiExpanded}>
					{aiInsight.narrative}
				</div>
				{#if aiInsight.narrative.length > 200}
					<button class="more" onclick={() => (aiExpanded = !aiExpanded)}>
						{aiExpanded ? '▲ 접기' : '▼ 더보기'}
					</button>
				{/if}
			{/if}
		</div>
	{/if}

	<!-- 추가 블로그 포스트 (2개 초과 시) -->
	{#if blogPosts.length > 2}
		<div class="section">
			<h3>다른 분석 글 ({blogPosts.length - 2})</h3>
			{#each blogPosts.slice(2) as post}
				<a class="blog-card" href="{basePath}/blog/{post.slug}" target="_blank" rel="noopener">
					<div class="blog-title">{post.title}</div>
					{#if post.verdict}
						<div class="blog-verdict">{post.verdict}</div>
					{/if}
					<div class="blog-meta">
						{#if post.direction}<span class="blog-tag">{post.direction}</span>{/if}
						{#if post.archetype}<span class="blog-tag">{post.archetype}</span>{/if}
					</div>
				</a>
			{/each}
		</div>
	{/if}

	<!-- 비슷한 3사 추천 -->
	{#if detail?.peers?.length}
		<div class="section peers-rec">
			<h3>비슷한 회사</h3>
			<div class="peers-list">
				{#each detail.peers.slice(0, 3) as p (p.stockCode)}
					<button class="peer-chip" onclick={() => onDetach?.(p.stockCode)}>
						<span class="peer-name">{p.corpName}</span>
						{#if p.revenue}<span class="peer-rev">{fmtKor(p.revenue * 1e8, '')}</span>{/if}
					</button>
				{/each}
			</div>
		</div>
	{/if}

	{:else}
	<CompanyCardDeep {node} {detail} {peerPct} />
	{/if}

	<!-- Disclaimer footer -->
	<div class="disclaimer">
		dartlab 은 공시·재무 데이터를 시각화합니다. 투자 자문 아님. 투자 결정은
		<a href="https://dart.fss.or.kr/" target="_blank" rel="noopener">DART 원본</a>
		과 증권사 리포트와 함께 내리세요.
		{#if dataAsOf?.dart || dataAsOf?.finance}
			<span class="src">· 데이터 최대 3h 지연</span>
		{/if}
	</div>
</div>

<style>
	.card {
		--cc-good: var(--dl-good);
		--cc-good-rgb: 52, 211, 153;
		--cc-fair: var(--dl-violet);
		--cc-warn: var(--dl-warn);
		--cc-warn-rgb: 251, 191, 36;
		--cc-bad: #f87171;
		--cc-bad-rgb: 239, 68, 68;
		--cc-info: var(--dl-info);
		--cc-info-rgb: 96, 165, 250;
		--cc-muted: #64748b;
		--cc-violet: var(--dl-violet);
		--cc-violet-rgb: 167, 139, 250;
		--cc-veil-rgb: 255, 255, 255;
	}
	:global(:root[data-theme='light']) .card {
		--cc-good: #0f8a5f;
		--cc-good-rgb: 15, 138, 95;
		--cc-fair: #5f8f12;
		--cc-warn: #b26a00;
		--cc-warn-rgb: 178, 106, 0;
		--cc-bad: #c8312f;
		--cc-bad-rgb: 200, 49, 47;
		--cc-info: #2f6fd6;
		--cc-info-rgb: 47, 111, 214;
		--cc-muted: #6b6a75;
		--cc-violet: #5b3fd0;
		--cc-violet-rgb: 91, 63, 208;
		--cc-veil-rgb: 23, 22, 29;
	}
	.card {
		display: flex;
		flex-direction: column;
		gap: 0;
		padding: 10px 12px 16px;
		color: var(--dl-tool-ink-print);
		position: relative;
	}
	.close {
		position: absolute;
		top: 12px;
		right: 12px;
		background: none;
		border: none;
		font-size: 18px;
		cursor: pointer;
		color: var(--dl-tool-ink-dim);
		z-index: 2;
	}
	.close:hover {
		color: var(--dl-tool-ink-print);
	}

	.head-title-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		/* 오른쪽 위 닫기 버튼 자리를 비워 신선도 점이 버튼 아래에 깔리지 않게 한다 */
		padding-right: 32px;
	}
	.head h2 {
		margin: 0;
		font-size: 16px;
		color: var(--dl-tool-ink-print);
	}
	.code {
		margin: 2px 0 8px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		color: var(--dl-tool-ink-dim);
		font-size: 12px;
	}
	.badges {
		display: flex;
		gap: 6px;
		flex-wrap: wrap;
		margin-bottom: 8px;
	}
	.screens {
		display: flex;
		gap: 6px;
		margin: 2px 0 12px;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.screens::-webkit-scrollbar {
		display: none;
	}
	.screens a {
		flex: 1 0 auto;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		height: 34px;
		padding: 0 12px;
		border: 1px solid var(--dl-mkt-border);
		border-radius: 8px;
		background: var(--dl-mkt-card);
		color: var(--dl-ink);
		font-size: 13px;
		font-weight: 700;
		text-decoration: none;
		white-space: nowrap;
	}
	.screens a:hover {
		border-color: var(--dl-accent);
		color: var(--dl-accent);
	}
	.badge {
		font-size: 11px;
		padding: 2px 8px;
		border-radius: 4px;
		font-weight: 500;
	}
	.badge.stage {
		background: rgba(var(--cc-good-rgb), 0.15);
		color: var(--cc-good);
	}
	.badge.role {
		background: rgba(var(--amber-rgb), 0.12);
		color: var(--amber);
	}
	.badge.stream {
		background: rgba(var(--cc-violet-rgb), 0.15);
		color: var(--cc-violet);
	}

	.loading {
		padding: 12px;
		color: var(--dl-tool-ink-dim);
		font-size: 12px;
		text-align: center;
	}

	/* T1: 3초 요약 · dartlab brand gradient */
	.t1-summary {
		margin-top: 12px;
		padding: 12px 14px;
		background: linear-gradient(135deg, rgba(var(--cc-bad-rgb), 0.06), rgba(var(--amber-rgb), 0.04));
		border: 1px solid rgba(var(--cc-bad-rgb), 0.15);
		border-radius: 8px;
	}
	.t1-verdict {
		font-size: 13px;
		line-height: 1.5;
		color: var(--dl-tool-ink-print);
		padding: 6px 0;
		margin-bottom: 8px;
		border-bottom: 1px dashed rgba(var(--cc-info-rgb), 0.2);
		font-weight: 500;
	}
	.t1-verdict.auto {
		color: var(--dl-tool-ink-2);
		font-size: 12px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.direction-badge {
		display: inline-block;
		font-size: 11px;
		font-weight: 700;
		padding: 2px 10px;
		border-radius: 999px;
		margin-bottom: 6px;
	}
	.direction-badge.up {
		background: rgba(var(--cc-good-rgb), 0.18);
		color: var(--cc-good);
	}
	.direction-badge.hold {
		background: rgba(var(--cc-warn-rgb), 0.18);
		color: var(--cc-warn);
	}
	.direction-badge.down {
		background: rgba(var(--cc-bad-rgb), 0.18);
		color: var(--cc-bad);
	}
	.priority-badges {
		display: flex;
		gap: 6px;
		flex-wrap: wrap;
		margin-top: 8px;
	}
	.priority-badge {
		font-size: 11px;
		font-weight: 600;
		padding: 3px 10px;
		border-radius: 4px;
	}
	.priority-badge.credit {
		background: rgba(var(--cc-info-rgb), 0.12);
		color: var(--dl-tool-info-ink);
		border: 1px solid rgba(var(--cc-info-rgb), 0.25);
	}
	.priority-badge.mover.good {
		background: rgba(var(--cc-good-rgb), 0.12);
		color: var(--dl-tool-good);
		border: 1px solid rgba(var(--cc-good-rgb), 0.25);
	}
	.priority-badge.mover.bad {
		background: rgba(var(--cc-bad-rgb), 0.12);
		color: var(--dl-tool-bad);
		border: 1px solid rgba(var(--cc-bad-rgb), 0.25);
	}
	.priority-badge.mover.warn {
		background: rgba(var(--cc-warn-rgb), 0.12);
		color: var(--dl-tool-warn);
		border: 1px solid rgba(var(--cc-warn-rgb), 0.25);
	}
	.radar-section {
		text-align: center;
	}
	.radar-wrap {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 4px;
	}
	.radar-hint {
		font-size: 9px;
		color: var(--dl-tool-ink-dim);
	}
	.scan-badges {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-top: 8px;
	}
	.scan-badge {
		font-size: 10px;
		padding: 2px 8px;
		border-radius: 4px;
		font-weight: 500;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		background: rgba(var(--cc-veil-rgb), 0.06);
		border: 1px solid var(--dl-tool-line);
		color: var(--dl-tool-ink-2);
		cursor: help;
	}
	.t1-grid {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 8px;
	}
	.t1-cell {
		text-align: center;
	}
	.t1-k {
		font-size: 10px;
		color: var(--dl-tool-ink-mute);
		margin-bottom: 2px;
	}
	.t1-v {
		font-size: 16px;
		font-weight: 700;
		color: var(--dl-tool-ink-print);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.t1-d {
		font-size: 10px;
		color: var(--dl-tool-ink-dim);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		margin-top: 2px;
	}

	.section {
		margin-top: 10px;
		padding-top: 10px;
		border-top: 1px solid var(--dl-tool-line);
	}
	.section:first-of-type {
		border-top: none;
	}
	.section h3 {
		font-size: 11px;
		font-weight: 600;
		color: var(--dl-tool-ink-mute);
		text-transform: uppercase;
		letter-spacing: 0.05em;
		margin: 0 0 8px;
		display: flex;
		justify-content: space-between;
		align-items: center;
	}
	.section h3 .year,
	.section h3 .peer {
		font-weight: 400;
		color: var(--dl-tool-ink-dim);
		text-transform: none;
	}

	.fin-grid {
		display: grid;
		grid-template-columns: repeat(4, 1fr);
		gap: 4px;
	}
	.sup-grid {
		display: grid;
		grid-template-columns: 1fr 1fr;
		gap: 6px;
	}
	.fin-cell,
	.sup-cell {
		background: var(--dl-tool-bg);
		border: 1px solid var(--dl-tool-line);
		border-radius: 6px;
		padding: 8px 10px;
	}
	.fin-k,
	.sup-k {
		font-size: 10px;
		color: var(--dl-tool-ink-mute);
		margin-bottom: 2px;
	}
	.fin-v {
		font-size: 14px;
		font-weight: 600;
		color: var(--dl-tool-ink-print);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.sup-v {
		font-size: 13px;
		font-weight: 600;
		color: var(--dl-tool-ink-print);
	}

	.scan-grid {
		display: flex;
		flex-direction: column;
		gap: 4px;
	}
	.scan-row {
		display: flex;
		flex-direction: column;
		gap: 4px;
		padding: 6px 8px;
		background: var(--dl-tool-bg);
		border: 1px solid var(--dl-tool-line);
		border-radius: 4px;
		font-size: 12px;
	}
	.scan-line1 {
		display: grid;
		grid-template-columns: 80px auto 1fr auto;
		align-items: center;
		gap: 8px;
	}
	.scan-k {
		color: var(--dl-tool-ink-mute);
	}
	.scan-v {
		font-weight: 600;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.scan-grade {
		color: var(--dl-tool-ink-dim);
		font-size: 11px;
	}
	.scan-pct {
		font-size: 10px;
		color: var(--dl-tool-ink-dim);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		text-align: right;
		cursor: help;
	}
	.scan-delta {
		font-size: 10px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-weight: 600;
		padding: 1px 6px;
		border-radius: 3px;
		cursor: help;
	}
	.scan-delta.good {
		background: rgba(var(--cc-good-rgb), 0.12);
		color: var(--cc-good);
	}
	.scan-delta.bad {
		background: rgba(var(--cc-bad-rgb), 0.12);
		color: var(--cc-bad);
	}
	.scan-delta.extreme {
		background: rgba(var(--cc-warn-rgb), 0.15);
		color: var(--cc-warn);
	}
	.scan-gauge {
		height: 4px;
		background: var(--dl-tool-line);
		border-radius: 2px;
		overflow: hidden;
	}
	.scan-gauge-fill {
		height: 100%;
		transition: width 0.3s;
	}
	.rank-line {
		margin-top: 8px;
		font-size: 11px;
		color: var(--dl-tool-ink-mute);
	}
	.rank-line strong {
		color: var(--dl-tool-ink-print);
	}

	.hhi-card {
		background: var(--dl-tool-bg);
		border: 1px solid var(--dl-tool-line);
		border-radius: 8px;
		padding: 10px 12px;
		margin-bottom: 8px;
	}
	.hhi-head {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		margin-bottom: 6px;
	}
	.hhi-head:last-child {
		margin-bottom: 0;
	}
	.hhi-label {
		font-size: 11px;
		color: var(--dl-tool-ink-mute);
	}
	.hhi-bucket {
		font-size: 13px;
		font-weight: 600;
	}
	.hhi-missing {
		font-size: 12px;
		color: var(--dl-tool-ink-mute);
	}
	.gauge {
		height: 6px;
		background: var(--dl-tool-line);
		border-radius: 3px;
		overflow: hidden;
	}
	.gauge-fill {
		height: 100%;
		transition: width 0.3s;
	}
	.hhi-note {
		margin-top: 6px;
		font-size: 11px;
		color: var(--dl-tool-ink-mute);
	}
	.hhi-note strong {
		color: var(--dl-tool-ink-print);
	}

	.bar-list {
		margin-top: 10px;
	}
	.bar-title {
		font-size: 10px;
		color: var(--dl-tool-ink-mute);
		text-transform: uppercase;
		margin-bottom: 4px;
	}
	.bar-row {
		display: grid;
		grid-template-columns: 80px 1fr 60px;
		align-items: center;
		gap: 6px;
		padding: 3px 0;
		font-size: 11px;
	}
	.bar-name {
		color: var(--dl-tool-ink-2);
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.bar-track {
		height: 6px;
		background: var(--dl-tool-line);
		border-radius: 3px;
		overflow: hidden;
	}
	.bar-fill {
		height: 100%;
		background: var(--cc-info);
	}
	.bar-val {
		text-align: right;
		color: var(--dl-tool-ink-print);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-size: 10px;
	}

	.edge-list {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	.edge-list li {
		padding: 6px 0;
		border-bottom: 1px solid var(--dl-tool-line);
	}
	.edge-list li:last-child {
		border-bottom: none;
	}
	.edge-row {
		display: flex;
		gap: 6px;
		align-items: baseline;
		font-size: 12px;
		color: var(--dl-tool-ink-2);
	}
	.edge-row strong {
		color: var(--dl-tool-ink-print);
	}
	.edge-kind {
		font-size: 10px;
		padding: 1px 5px;
		border-radius: 3px;
		font-weight: 600;
	}
	.edge-kind.sup {
		background: rgba(var(--amber-rgb), 0.15);
		color: var(--amber);
	}
	.edge-kind.cus {
		background: rgba(var(--cc-info-rgb), 0.15);
		color: var(--cc-info);
	}
	.edge-prod {
		color: var(--dl-tool-ink-mute);
		font-size: 11px;
	}
	.edge-amt {
		font-size: 12px;
		color: var(--cc-warn);
		margin-top: 2px;
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
	}
	.edge-ratio {
		color: var(--dl-tool-ink-dim);
		font-size: 10px;
		margin-left: 4px;
	}

	/* 2-hop 섹션 */
	.hop2-hub-tag {
		font-size: 9px;
		padding: 1px 6px;
		background: rgba(var(--cc-warn-rgb), 0.15);
		color: var(--cc-warn);
		border-radius: 3px;
		font-weight: 500;
		margin-left: 6px;
	}
	.hop2-note {
		margin: 0 0 8px;
		font-size: 11px;
		color: var(--dl-tool-ink-dim);
		line-height: 1.5;
	}
	.hop2-list {
		list-style: none;
		padding: 0;
		margin: 0;
	}
	.hop2-list li {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		padding: 5px 0;
		border-bottom: 1px dashed var(--dl-tool-line);
		font-size: 12px;
	}
	.hop2-list li:last-child {
		border-bottom: none;
	}
	.hop2-far {
		background: none;
		border: none;
		padding: 0;
		color: var(--dl-tool-info-ink);
		font-weight: 500;
		font-size: inherit;
		cursor: pointer;
		text-align: left;
	}
	.hop2-far:hover {
		text-decoration: underline;
	}
	.hop2-via {
		color: var(--dl-tool-ink-dim);
		font-size: 10px;
	}

	.chips {
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
		margin-bottom: 6px;
	}
	.chip {
		font-size: 11px;
		padding: 3px 7px;
		border-radius: 4px;
	}
	.chip.strength {
		background: rgba(var(--cc-good-rgb), 0.12);
		color: var(--cc-good);
	}
	.chip.weak {
		background: rgba(var(--cc-bad-rgb), 0.12);
		color: var(--cc-bad);
	}
	.narrative {
		font-size: 12px;
		color: var(--dl-tool-ink-2);
		line-height: 1.6;
		max-height: 80px;
		overflow: hidden;
		position: relative;
	}
	.narrative:not(.expanded)::after {
		content: '';
		position: absolute;
		bottom: 0;
		left: 0;
		right: 0;
		height: 20px;
		background: linear-gradient(transparent, var(--dl-tool-bg-3));
	}
	.narrative.expanded {
		max-height: none;
	}
	.more {
		background: none;
		border: none;
		color: var(--cc-info);
		font-size: 11px;
		cursor: pointer;
		padding: 4px 0;
	}

	.blog-banner {
		margin-top: 12px;
		padding: 10px 12px;
		background: linear-gradient(135deg, rgba(var(--cc-info-rgb), 0.12), rgba(var(--cc-good-rgb), 0.08));
		border: 1px solid rgba(var(--cc-info-rgb), 0.3);
		border-radius: 8px;
	}
	/* 종이 화면 · 색 그라데이션 상자 대신 흰 카드와 먹선 */
	:global(:root[data-theme='light']) .t1-summary,
	:global(:root[data-theme='light']) .blog-banner {
		background: #fff;
		border-color: var(--dl-tool-line);
	}
	.banner-title {
		font-size: 11px;
		color: var(--cc-info);
		font-weight: 600;
		text-transform: uppercase;
		letter-spacing: 0.03em;
		margin-bottom: 8px;
	}
	.blog-card {
		display: block;
		text-decoration: none;
		background: var(--dl-tool-bg);
		border: 1px solid var(--dl-tool-line);
		border-radius: 6px;
		padding: 10px 12px;
		margin-bottom: 6px;
		transition: border-color 0.15s, background 0.15s;
	}
	.blog-card:hover {
		border-color: var(--cc-info);
		background: var(--dl-tool-glass-strong);
	}
	.blog-card.featured {
		border-color: rgba(var(--cc-info-rgb), 0.4);
	}
	.blog-card.featured:hover {
		border-color: var(--cc-info);
		box-shadow: 0 0 0 1px var(--cc-info);
	}
	.blog-cta {
		color: var(--cc-info);
		font-weight: 600;
		font-size: 10px;
		margin-left: auto;
	}
	.blog-title {
		font-size: 13px;
		color: var(--dl-tool-ink-print);
		font-weight: 600;
	}
	.blog-verdict {
		margin-top: 4px;
		font-size: 11px;
		color: var(--dl-tool-ink-2);
		line-height: 1.4;
	}
	.blog-meta {
		display: flex;
		gap: 4px;
		margin-top: 6px;
	}
	.blog-tag {
		font-size: 10px;
		padding: 1px 6px;
		background: rgba(var(--cc-info-rgb), 0.12);
		color: var(--cc-info);
		border-radius: 3px;
	}

	/* 비슷한 회사 추천 */
	.peers-rec h3 {
		margin-bottom: 6px;
	}
	.peers-list {
		display: flex;
		gap: 4px;
		flex-wrap: wrap;
	}
	.peer-chip {
		display: inline-flex;
		gap: 4px;
		align-items: center;
		padding: 4px 10px;
		background: var(--dl-tool-bg);
		border: 1px solid var(--dl-tool-line);
		border-radius: 6px;
		color: var(--cc-info);
		font-size: 11px;
		cursor: pointer;
	}
	.peer-chip:hover {
		background: rgba(var(--cc-info-rgb), 0.08);
		border-color: var(--dl-tool-line-3);
	}
	.peer-rev {
		color: var(--dl-tool-ink-dim);
		font-family: var(--dl-font-ui);
		font-variant-numeric: tabular-nums;
		font-size: 10px;
	}

	.disclaimer {
		margin-top: 16px;
		padding-top: 12px;
		border-top: 1px dashed var(--dl-tool-line);
		font-size: 10px;
		line-height: 1.5;
		color: var(--dl-tool-ink-faint);
	}
	.disclaimer a {
		color: var(--cc-info);
		text-decoration: none;
	}
	.disclaimer a:hover {
		text-decoration: underline;
	}
	.disclaimer .src {
		color: var(--dl-tool-ink-dim);
	}

	/* 탭 바 */
	.tab-bar {
		display: flex;
		gap: 0;
		border-bottom: 1px solid var(--dl-tool-line);
		margin: 0 -16px;
		padding: 0 16px;
	}
	.tab-btn {
		flex: 1;
		background: none;
		border: none;
		border-bottom: 2px solid transparent;
		padding: 8px 0;
		font-size: 13px;
		font-weight: 600;
		color: var(--dl-tool-ink-dim);
		cursor: pointer;
		transition: all 0.15s;
	}
	.tab-btn:hover {
		color: var(--dl-tool-ink-mute);
	}
	.tab-btn.active {
		color: var(--dl-accent);
		border-bottom-color: var(--dl-accent);
	}

</style>
