<script lang="ts">
	import { base } from '$app/paths';
	import { ArrowLeftRight, Plus } from 'lucide-svelte';
	import { useCompanyCondition } from '$lib/companyCondition.svelte';
	import { companyScreens, type ScreenKey } from '$lib/companyScreens';

	let {
		code,
		name,
		market = null,
		active = 'overview',
		hasMap = true,
		hasOverview = true,
		switchTo = null
	}: {
		code: string;
		name: string;
		market?: string | null;
		active?: ScreenKey;
		hasMap?: boolean;
		hasOverview?: boolean;
		switchTo?: string | null;
	} = $props();

	const condition = useCompanyCondition();
	const tabs = $derived(companyScreens(base, code, condition.current, { overview: hasOverview, map: hasMap }));
	const comparable = $derived(tabs.some((tab) => tab.key === 'compare'));

	function openCompare() {
		window.dispatchEvent(new CustomEvent('open-command-palette', { detail: { compareWith: [code, ...condition.current.vs], compareName: name } }));
	}

	function openSearch() {
		window.dispatchEvent(new CustomEvent('open-command-palette', { detail: switchTo ? { switchTo } : null }));
	}
</script>

<div class="companyBar">
	<div class="inner">
		<b class="name">{name}</b>
		<span class="code">{code}{market ? ` · ${market}` : ''}</span>
		<nav class="tabs" aria-label="{name} 화면">
			{#each tabs as tab (tab.key)}
				<a href={tab.href} class:on={tab.key === active} aria-current={tab.key === active ? 'page' : undefined}>{tab.label}</a>
			{/each}
		</nav>
		<span class="right">
			{#if comparable}
				<button type="button" class="compare" onclick={openCompare}><Plus size={15} /> 비교</button>
			{/if}
			<button type="button" class="iconBtn" onclick={openSearch} title="다른 회사" aria-label="다른 회사">
				<ArrowLeftRight size={17} />
			</button>
		</span>
	</div>
</div>

<style>
	.companyBar {
		position: sticky;
		top: 56px;
		z-index: 40;
		margin-top: 56px;
		background: var(--dl-mkt-card);
		border-bottom: 1px solid var(--dl-mkt-border);
	}
	.inner {
		max-width: 1248px;
		margin: 0 auto;
		padding: 0 24px;
		height: 54px;
		display: flex;
		align-items: center;
		gap: 18px;
	}
	.name {
		font-size: 18px;
		font-weight: 800;
		letter-spacing: -0.02em;
		color: var(--dl-ink);
		white-space: nowrap;
	}
	.code {
		font-size: 14px;
		color: var(--dl-ink-dim);
		white-space: nowrap;
		font-variant-numeric: tabular-nums;
	}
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
		color: var(--dl-ink-mute);
		text-decoration: none;
		white-space: nowrap;
		border-bottom: 2px solid transparent;
		margin-bottom: -1px;
		transition: color 0.15s ease;
	}
	.tabs a:hover {
		color: var(--dl-ink);
	}
	.tabs a.on {
		color: var(--dl-ink);
		border-bottom-color: var(--dl-accent);
	}
	.right {
		margin-left: auto;
		display: flex;
		align-items: center;
		gap: 6px;
	}
	.compare {
		display: inline-flex;
		align-items: center;
		gap: 4px;
		height: 34px;
		padding: 0 12px;
		border-radius: 8px;
		border: 1px solid var(--dl-mkt-border);
		background: var(--dl-mkt-card);
		color: var(--dl-ink);
		font-size: 14px;
		font-weight: 700;
		cursor: pointer;
		white-space: nowrap;
	}
	.compare:hover {
		border-color: var(--dl-accent);
	}
	.iconBtn {
		width: 38px;
		height: 38px;
		border-radius: 10px;
		display: inline-grid;
		place-items: center;
		color: var(--dl-ink-mute);
		background: none;
		border: 0;
		cursor: pointer;
	}
	.iconBtn:hover {
		background: var(--dl-mkt-card-2);
		color: var(--dl-ink);
	}
	/* 휴대폰 폭: 이름과 코드를 두 줄로, 탭은 아래 줄에서 옆으로 밀어 본다. 두 줄이라 화면을 가리지 않게 붙어 다니지 않는다. */
	@media (max-width: 760px) {
		.companyBar {
			position: relative;
			top: 0;
		}
		.inner {
			height: auto;
			display: grid;
			grid-template-columns: minmax(0, 1fr) auto;
			gap: 0 8px;
			padding: 10px 16px 0;
		}
		.name {
			font-size: 17px;
			overflow: hidden;
			text-overflow: ellipsis;
		}
		.code {
			grid-column: 1;
			grid-row: 2;
			font-size: 13px;
		}
		.right {
			grid-column: 2;
			grid-row: 1 / 3;
		}
		.compare {
			display: none;
		}
		.tabs {
			grid-column: 1 / 3;
			margin: 6px 0 0;
			height: 42px;
			gap: 16px;
		}
	}
</style>
