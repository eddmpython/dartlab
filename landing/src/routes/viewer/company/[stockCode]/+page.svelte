<script lang="ts">
	// 공시뷰어 라우트 · URL ↔ ViewerStudio 어댑터(한몸두입구의 라우트 입구).
	// 본체는 @dartlab/ui-surfaces/viewer 의 ViewerStudio(surface). 여기는 params/?vs= 를 props 로,
	// 스튜디오의 회사 이동·비교 변경(onNavigate)과 기간 선택을 URL 로만 되비춘다(딥링크·뒤로가기 보존).
	// 공개 셸이 surface 에 SvelteKit 결합을 주입: basePath(에셋)·repoUrl(이슈 링크)·header(사이트 Header 스니펫).
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { base } from '$site';
	import { page } from '$app/state';
	import { brand } from '$lib/brand';
	import Header from '$lib/components/sections/Header.svelte';
	import { replaceParams, useCompanyCondition } from '$lib/companyCondition.svelte';
	import { companyHrefs, companyScreens } from '$lib/companyScreens';
	import { ViewerStudio } from '@dartlab/ui-surfaces/viewer';

	let { data }: { data: { code: string; notice: string; vs?: string[]; vsRejected?: Array<{ code: string; reason: string }> } } = $props();

	// refreshAll: 같은 경로 + ?vs= 쿼리만 바뀌는 goto 가 load 를 다시 안 돌리는 케이스 방지.
	function onNavigate(code: string, vs: string[]) {
		return goto(companyHrefs(base, code, { period: page.url.searchParams.get('period') ?? '', vs }).viewer, { refreshAll: true });
	}

	// 기업 페이지가 있는 회사 목록 · 개요 탭은 기업 페이지가 있는 회사에만 보인다(없는 회사는 404 가 된다).
	let companyPages = $state<Set<string>>(new Set());
	onMount(() => {
		fetch(`${base}/company/codes.json`)
			.then((r) => (r.ok ? (r.json() as Promise<string[]>) : []))
			.then((codes) => (companyPages = new Set(codes)))
			.catch(() => {
				/* 목록을 못 받으면 개요 탭만 숨긴다 */
			});
	});

	let closedNotice = $state('');

	const condition = useCompanyCondition();
	const tabs = $derived(companyScreens(base, data.code, condition.current, { overview: companyPages.has(data.code) }));
</script>

{#snippet header()}
	<Header context="landing" />
{/snippet}

<!-- 회사 이름 옆 화면 탭 · 기업 페이지의 회사 줄(CompanyBar)과 같은 탭을 공시뷰어 위 줄에 둔다. -->
{#snippet nav()}
	<nav class="tabs" aria-label="{data.code} 화면">
		{#each tabs as tab (tab.key)}
			<a href={tab.href} class={{ on: tab.key === 'viewer' }} aria-current={tab.key === 'viewer' ? 'page' : undefined}>{tab.label}</a>
		{/each}
	</nav>
{/snippet}

<ViewerStudio
	code={data.code}
	vs={data.vs ?? []}
	bind:period={() => page.url.searchParams.get('period') ?? '', (period) => replaceParams({ period })}
	{onNavigate} basePath={base} repoUrl={brand.repo} {header} {nav} />

{#if data.notice && data.notice !== closedNotice}
	<div class="symNotice" role="status">
		<span>{data.notice}</span>
		<button type="button" onclick={() => (closedNotice = data.notice)}>닫기</button>
	</div>
{/if}

<style>
	.symNotice {
		position: fixed;
		z-index: 90;
		bottom: 20px;
		left: 50%;
		transform: translateX(-50%);
		display: flex;
		align-items: center;
		gap: 14px;
		width: max-content;
		max-width: calc(100vw - 32px);
		padding: 12px 16px;
		border: 1px solid var(--dl-mkt-border);
		border-radius: 12px;
		background: var(--dl-mkt-card);
		box-shadow: 0 8px 28px rgba(0, 0, 0, 0.16);
		color: var(--dl-ink);
		font-size: 14px;
		line-height: 1.5;
		word-break: keep-all;
	}
	.symNotice button {
		flex-shrink: 0;
		font: inherit;
		color: inherit;
		background: none;
		border: 1px solid var(--dl-mkt-border);
		border-radius: 8px;
		padding: 4px 12px;
		cursor: pointer;
	}
	/* 기업 페이지 회사 줄(CompanyBar)과 같은 크기·간격·밑줄이다. */
	.tabs {
		display: flex;
		align-self: stretch;
		gap: 22px;
		margin-left: 14px;
		font-size: 15px;
		font-weight: 600;
		min-width: 0;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.tabs::-webkit-scrollbar {
		display: none;
	}
	.tabs a {
		display: flex;
		align-items: center;
		margin-bottom: -1px;
		color: var(--dl-tool-ink-mute);
		text-decoration: none;
		white-space: nowrap;
		border-bottom: 2px solid transparent;
	}
	.tabs a:hover {
		color: var(--dl-tool-ink-print);
	}
	.tabs a.on {
		color: var(--dl-tool-ink-print);
		border-bottom-color: var(--dl-accent);
	}
	@media (max-width: 880px) {
		.tabs {
			flex: 1 0 100%;
			gap: 16px;
			margin-left: 0;
		}
	}
</style>
