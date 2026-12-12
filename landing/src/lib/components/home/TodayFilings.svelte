<script lang="ts">
	// 오늘의 주요 공시 2열 10줄. 회사 이름은 기업 페이지(없으면 터미널)로, 공시 이름은 DART 원문(새 탭)으로 간다.
	// 자료는 첫 화면(+page.svelte)이 loadTodayFilings 로 받아 첫 섹션 날짜, 빠른 이동과 함께 쓴다.
	import { base } from '$app/paths';
	import { ExternalLink } from 'lucide-svelte';
	import SectionHead from './SectionHead.svelte';
	import { shortDate, type HomeFilings } from './homeTypes';

	let {
		filings,
		status,
		companyCodes
	}: { filings: HomeFilings | null; status: 'loading' | 'ready' | 'failed'; companyCodes: Set<string> } = $props();

	const sub = $derived(
		filings ? `${shortDate(filings.date)} 계약·자사주·배당·증자처럼 회사 사정이 바로 보이는 공시만 모았습니다` : '계약·자사주·배당·증자처럼 회사 사정이 바로 보이는 공시만 모았습니다'
	);

	function companyHref(code: string) {
		return companyCodes.has(code) ? `${base}/company/${code}` : `${base}/viewer/company/${code}`;
	}
</script>

<section class="home-sec">
	<SectionHead title="오늘의 주요 공시" {sub} moreHref="{base}/terminal" moreLabel="전체 공시" />
	{#if status === 'loading'}
		<div class="filings" aria-busy="true">
			{#each Array(10) as _, i (i)}
				<div class="filing skel"><span></span><span></span><span></span></div>
			{/each}
		</div>
	{:else if filings && filings.rows.length}
		<ul class="filings">
			{#each filings.rows as row (row.rceptNo + row.category)}
				<li class="filing">
					<span class="tag" style="--c:{row.color}">{row.category}</span>
					<a class="corp" href={companyHref(row.stockCode)}>{row.corpName}</a>
					<a class="fnm" href={row.url} target="_blank" rel="noopener noreferrer" title="DART 원문 열기">
						<span class="fnm-text">{row.name}</span>
						{#if row.corrected}<em class="fix">정정</em>{/if}
						<ExternalLink class="ext" size={13} />
					</a>
				</li>
			{/each}
		</ul>
	{:else}
		<p class="empty">공시 목록을 받지 못했습니다. <a href="{base}/terminal">터미널</a>에서 전체 공시를 볼 수 있습니다.</p>
	{/if}
</section>

<style>
	.filings {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
		gap: 0 32px;
		margin: 0;
		padding: 8px 24px;
		list-style: none;
		background: var(--dl-bg-raised);
		border-radius: 16px;
		box-shadow: 0 1px 0 var(--dl-line);
	}
	.filing {
		display: grid;
		grid-template-columns: 78px 128px minmax(0, 1fr);
		align-items: center;
		gap: 12px;
		min-height: 52px;
		padding: 12px 0;
		border-bottom: 1px solid var(--dl-line);
		font-size: 14.5px;
	}
	.filing:nth-last-child(-n + 2) {
		border-bottom: 0;
	}
	.tag {
		justify-self: start;
		padding: 3px 9px;
		border-radius: 6px;
		font-size: 12.5px;
		font-weight: 700;
		color: var(--c);
		background: color-mix(in srgb, var(--c) 11%, #fff);
		white-space: nowrap;
	}
	.corp {
		font-weight: 700;
		color: var(--dl-ink);
		text-decoration: none;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.corp:hover {
		color: var(--dl-accent);
	}
	.fnm {
		display: flex;
		align-items: center;
		gap: 6px;
		min-width: 0;
		color: var(--dl-ink-mute);
		text-decoration: none;
	}
	.fnm-text {
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.fnm:hover {
		color: var(--dl-accent);
	}
	.fix {
		flex: none;
		font-style: normal;
		font-size: 12px;
		color: var(--dl-ink-dim);
		border: 1px solid var(--dl-line);
		padding: 0 5px;
		border-radius: 4px;
	}
	.fnm :global(.ext) {
		flex: none;
		color: var(--dl-ink-dim);
	}
	.fnm:hover :global(.ext) {
		color: var(--dl-accent);
	}
	.skel span {
		height: 14px;
		border-radius: 6px;
		background: linear-gradient(90deg, var(--dl-line), #f1efea, var(--dl-line));
		background-size: 200% 100%;
		animation: shimmer 1.2s linear infinite;
	}
	.skel span:first-child {
		width: 52px;
	}
	@keyframes shimmer {
		to {
			background-position: -200% 0;
		}
	}
	@media (prefers-reduced-motion: reduce) {
		.skel span {
			animation: none;
		}
	}
	.empty {
		margin: 0;
		padding: 22px 24px;
		border-radius: 16px;
		background: var(--dl-bg-raised);
		color: var(--dl-ink-mute);
		font-size: 14.5px;
	}
	.empty a {
		color: var(--dl-accent);
		font-weight: 700;
	}
	/* 두 칸으로 두면 공시 이름이 몇 글자만 남는 폭부터 한 칸으로 둔다. */
	@media (max-width: 1080px) {
		.filings {
			grid-template-columns: minmax(0, 1fr);
		}
		.filing:nth-last-child(2) {
			border-bottom: 1px solid var(--dl-line);
		}
	}
	@media (max-width: 760px) {
		.filings {
			padding: 4px 14px;
		}
		.filing {
			grid-template-columns: 68px minmax(0, 1fr);
			row-gap: 3px;
			min-height: 0;
		}
		.filing .fnm {
			grid-column: 2;
		}
		.skel span:last-child {
			display: none;
		}
	}
</style>
