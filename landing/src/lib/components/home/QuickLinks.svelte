<script lang="ts">
	// 첫 섹션 아래 빠른 이동 4칸. 오늘 공시 건수는 브라우저가 받은 공시(TodayFilings 와 같은 자료)로 채운다.
	import { base } from '$app/paths';
	import { ChartColumn, ChevronRight, FileText, Network, TrendingUp } from 'lucide-svelte';
	import { shortDate, type HomeFilings } from './homeTypes';

	let { filings, industryCount }: { filings: HomeFilings | null; industryCount: number } = $props();

	const filingDesc = $derived(
		filings && filings.total > 0 ? `${shortDate(filings.date)} 주요 공시 ${filings.total}건` : '계약·배당·증자 공시'
	);
</script>

<nav class="quick" aria-label="빠른 이동">
	<a class="q" href="{base}/terminal">
		<span class="qi"><FileText size={20} strokeWidth={1.8} /></span>
		<span class="t"><small class="k">매일 갱신</small><b>오늘 나온 공시</b><small class="d">{filingDesc}</small></span>
		<ChevronRight class="chev" size={18} />
	</a>
	<a class="q" href="{base}/changes">
		<span class="qi"><TrendingUp size={20} strokeWidth={1.8} /></span>
		<span class="t"><small class="k">실적 변화</small><b>숫자가 크게 변한 회사</b><small class="d">수익성·매출·부채</small></span>
		<ChevronRight class="chev" size={18} />
	</a>
	<a class="q" href="{base}/map">
		<span class="qi"><Network size={20} strokeWidth={1.8} /></span>
		<span class="t">
			<small class="k">{industryCount > 0 ? `업종 ${industryCount}개` : '공급망'}</small><b>산업지도</b><small class="d">공급망으로 연결된 회사</small>
		</span>
		<ChevronRight class="chev" size={18} />
	</a>
	<a class="q" href="{base}/compare?codes=005930,000660">
		<span class="qi"><ChartColumn size={20} strokeWidth={1.8} /></span>
		<span class="t"><small class="k">재무 비교</small><b>두 회사 비교</b><small class="d">삼성전자와 SK하이닉스</small></span>
		<ChevronRight class="chev" size={18} />
	</a>
</nav>

<style>
	.quick {
		position: relative;
		z-index: 1;
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		max-width: 1152px;
		margin: -32px auto 0;
		background: var(--dl-bg-raised);
		border-radius: 20px;
		box-shadow: 0 8px 30px rgba(23, 22, 29, 0.07);
	}
	.q {
		display: flex;
		gap: 12px;
		align-items: center;
		padding: 20px 18px;
		border-left: 1px solid var(--dl-line);
		color: var(--dl-ink);
		text-decoration: none;
		min-width: 0;
	}
	.q:first-child {
		border-left: 0;
	}
	.qi {
		flex: none;
		display: grid;
		place-items: center;
		width: 40px;
		height: 40px;
		border-radius: 10px;
		background: var(--dl-red-deep);
		color: #fff;
		transition: background 0.15s ease;
	}
	.q:hover .qi {
		background: var(--dl-accent);
	}
	.t {
		flex: 1;
		min-width: 0;
	}
	.k {
		display: block;
		color: var(--dl-accent);
		font-size: 12.5px;
		font-weight: 700;
	}
	.t b {
		display: block;
		font-size: 16px;
		letter-spacing: -0.02em;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.d {
		display: block;
		color: var(--dl-ink-dim);
		font-size: 13px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.quick :global(.chev) {
		flex: none;
		color: var(--dl-ink-dim);
	}
	@media (max-width: 1200px) {
		.quick {
			margin-left: 24px;
			margin-right: 24px;
		}
	}
	/* 4칸이면 제목이 한 글자씩 줄바꿈되는 폭부터 2칸 2줄로 둔다. */
	@media (max-width: 1080px) {
		.quick {
			grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		}
		.q {
			border-left: 0;
			border-top: 1px solid var(--dl-line);
		}
		.q:nth-child(-n + 2) {
			border-top: 0;
		}
		.q:nth-child(even) {
			border-left: 1px solid var(--dl-line);
		}
	}
	@media (max-width: 760px) {
		.quick {
			margin: -20px 16px 0;
		}
		.q {
			flex-direction: column;
			align-items: flex-start;
			gap: 10px;
			padding: 16px;
		}
		.qi {
			width: 42px;
			height: 42px;
		}
		.t b {
			font-size: 15px;
		}
		.d {
			font-size: 12.5px;
			white-space: normal;
		}
		.quick :global(.chev) {
			display: none;
		}
	}
</style>
