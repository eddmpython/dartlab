<script lang="ts">
	// 숫자가 크게 변한 회사: 탭 5개(수익성 개선·악화, 매출 급증·급락, 부채 부담)와 카드 6장.
	// 큰 숫자는 탭의 기준 지표이고 오르면 빨강, 내리면 파랑이다. 카드는 기업 페이지(없으면 터미널)로 간다.
	import { base } from '$app/paths';
	import SectionHead from './SectionHead.svelte';
	import { shortDate, type MoverEntry, type MoverTab } from './homeTypes';

	let { tabs, asOf, companyCodes }: { tabs: MoverTab[]; asOf: string | null; companyCodes: Set<string> } = $props();

	type Metric = 'roe' | 'revenue' | 'debtDelta' | 'debt';
	const MAIN: Record<string, Metric> = {
		profitImprove: 'roe',
		profitDecline: 'roe',
		revenueSpike: 'revenue',
		revenueDrop: 'revenue',
		debtStress: 'debtDelta'
	};
	const LABEL: Record<Metric, string> = {
		roe: 'ROE 변화(전년 대비)',
		revenue: '매출 변화(전년 대비)',
		debtDelta: '부채비율 변화(전년 대비)',
		debt: '부채비율'
	};
	const SHORT: Record<Metric, string> = { roe: 'ROE', revenue: '매출', debtDelta: '부채비율 변화', debt: '부채비율' };
	const REST: Record<Metric, Metric[]> = {
		roe: ['revenue', 'debt'],
		revenue: ['roe', 'debt'],
		debtDelta: ['debt', 'revenue'],
		debt: ['roe', 'revenue']
	};

	let activeKey = $state('');
	const active = $derived(tabs.find((tab) => tab.key === activeKey) ?? tabs[0]);
	const main = $derived<Metric>(MAIN[active?.key ?? ''] ?? 'roe');

	function raw(entry: MoverEntry, metric: Metric): number | null {
		if (metric === 'roe') return entry.roeDelta;
		if (metric === 'revenue') return entry.revenueYoyPct;
		if (metric === 'debtDelta') return entry.debtRatioDelta;
		return entry.debtRatio;
	}

	function text(entry: MoverEntry, metric: Metric): string {
		const v = raw(entry, metric);
		if (v === null || !Number.isFinite(v)) return '-';
		if (metric === 'debt') return `${Math.round(v).toLocaleString('ko-KR')}%`;
		const sign = v > 0 ? '+' : '';
		const num = Math.abs(v) >= 1000 ? Math.round(v).toLocaleString('ko-KR') : v.toFixed(1);
		return `${sign}${num}${metric === 'revenue' ? '%' : '%p'}`;
	}

	function tone(entry: MoverEntry, metric: Metric): string {
		const v = raw(entry, metric);
		if (metric === 'debt' || v === null || v === 0) return 'flat';
		return v > 0 ? 'up' : 'down';
	}

	function href(code: string) {
		return companyCodes.has(code) ? `${base}/company/${code}` : `${base}/viewer/company/${code}`;
	}
</script>

{#if tabs.length && active}
	<section class="home-sec">
		<SectionHead
			title="숫자가 크게 변한 회사"
			sub={asOf ? `${shortDate(asOf)}까지 나온 재무제표로 계산했습니다` : '최근 재무제표로 계산했습니다'}
			moreHref="{base}/changes"
			moreLabel="더 보기"
		/>
		<div class="tabs" role="tablist" aria-label="변화 종류">
			{#each tabs as tab (tab.key)}
				<button
					type="button"
					role="tab"
					class="tab"
					class:on={tab.key === active.key}
					aria-selected={tab.key === active.key}
					onclick={() => (activeKey = tab.key)}>{tab.label}</button
				>
			{/each}
		</div>
		<div class="movers" role="tabpanel">
			{#each active.entries as entry (entry.stockCode)}
				<a class="mover" href={href(entry.stockCode)}>
					<b class="name">{entry.corpName}</b>
					<small class="ind">{entry.industryName}</small>
					<div class="big {tone(entry, main)}">{text(entry, main)}</div>
					<div class="label">{LABEL[main]}</div>
					{#each REST[main] as metric (metric)}
						<div class="row"><span>{SHORT[metric]}</span><span class={tone(entry, metric)}>{text(entry, metric)}</span></div>
					{/each}
				</a>
			{/each}
		</div>
		<p class="note">숫자 변화만 계산한 결과이며 원인은 원본 공시에서 확인해야 합니다.</p>
	</section>
{/if}

<style>
	.tabs {
		display: flex;
		gap: 6px;
		margin-bottom: 14px;
		overflow-x: auto;
		scrollbar-width: none;
	}
	.tabs::-webkit-scrollbar {
		display: none;
	}
	.tab {
		flex: none;
		padding: 8px 16px;
		border-radius: 999px;
		background: var(--dl-bg-raised);
		border: 1px solid var(--dl-line);
		color: var(--dl-ink-mute);
		font: inherit;
		font-size: 14px;
		font-weight: 600;
		white-space: nowrap;
		cursor: pointer;
	}
	.tab:hover {
		color: var(--dl-ink);
	}
	.tab.on {
		background: var(--dl-red-deep);
		border-color: var(--dl-red-deep);
		color: #fff;
	}
	.movers {
		display: grid;
		grid-template-columns: repeat(6, minmax(0, 1fr));
		gap: 12px;
	}
	.mover {
		display: block;
		min-width: 0;
		padding: 16px;
		border-radius: 16px;
		background: var(--dl-bg-raised);
		box-shadow: 0 1px 0 var(--dl-line);
		color: var(--dl-ink);
		text-decoration: none;
		transition: box-shadow 0.15s ease;
	}
	.mover:hover {
		box-shadow: 0 0 0 1.5px var(--dl-accent);
	}
	.name {
		display: block;
		font-size: 15.5px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.ind {
		display: block;
		color: var(--dl-ink-dim);
		font-size: 12.5px;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
	}
	.big {
		margin-top: 12px;
		font-size: 25px;
		font-weight: 800;
		letter-spacing: -0.02em;
		font-variant-numeric: tabular-nums;
		white-space: nowrap;
	}
	.label {
		margin-bottom: 10px;
		color: var(--dl-ink-dim);
		font-size: 12px;
	}
	.row {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		margin-top: 6px;
		padding-top: 6px;
		border-top: 1px solid var(--dl-line);
		color: var(--dl-ink-mute);
		font-size: 13px;
		font-variant-numeric: tabular-nums;
	}
	.up {
		color: var(--dl-up);
	}
	.down {
		color: var(--dl-down);
	}
	.flat {
		color: var(--dl-ink-mute);
	}
	.note {
		margin: 10px 0 0;
		color: var(--dl-ink-dim);
		font-size: 12.5px;
	}
	@media (max-width: 1080px) {
		.movers {
			grid-template-columns: repeat(3, minmax(0, 1fr));
		}
	}
	@media (max-width: 760px) {
		.movers {
			display: flex;
			overflow-x: auto;
			scrollbar-width: none;
			margin-right: -16px;
			padding-right: 16px;
		}
		.movers::-webkit-scrollbar {
			display: none;
		}
		.mover {
			flex: none;
			width: 160px;
		}
		.big {
			font-size: 22px;
		}
	}
</style>
