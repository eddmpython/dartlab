<script lang="ts">
	import { onMount } from 'svelte';
	import { useDartLabRuntime } from '@dartlab/ui-runtime';

	let { code, corpName, onclose }: { code: string; corpName: string; onclose: () => void } = $props();
	const runtime = useDartLabRuntime();
	const request = $derived(runtime.finance.dcf?.(code));
	let dialog: HTMLDialogElement;
	onMount(() => dialog.showModal());

	const money = (value: number | null) => value == null ? '-' : value.toLocaleString('ko-KR', { maximumFractionDigits: 0 });
	const rate = (value: number | null) => value == null ? '-' : `${Number(value.toFixed(4))}%`;
	const accounts = [
		['operating_cashflow', '영업현금흐름'],
		['purchase_of_property_plant_and_equipment', '유형자산 취득']
	] as const;
</script>

{#snippet receipt(id: string | null | undefined)}
	{#if id && /^\d{14}$/.test(id)}
		<a target="_blank" rel="noopener noreferrer" href={`https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${id}`}>{id} ↗</a>
	{:else}
		<span>접수번호 미확인</span>
	{/if}
{/snippet}

<dialog bind:this={dialog} {onclose} aria-labelledby="dcf-title" data-qa="terminal-dcf-dialog">
	<header>
		<div>
			<small>{corpName} · {code}</small>
			<h2 id="dcf-title">현금흐름 할인 평가</h2>
		</div>
		<button type="button" data-qa="terminal-dcf-close" onclick={() => dialog.close()}>닫기</button>
	</header>
	{#await request}
		<p role="status">공시 자료와 민감도 표를 계산하고 있습니다.</p>
	{:then result}
		{#if !result || result.stockCode !== code}
			<p role="alert">로컬 서버에서 이 회사의 평가 자료를 불러오지 못했습니다.</p>
		{:else}
			{const basis = $derived(result.basis)}
			<p class="period">기준 {basis.basePeriod ?? '미확인'}{basis.basis === 'ttm' ? ' · 최근 4분기' : basis.basis === 'annual' ? ' · 결산 연도' : ''}</p>
			{#if result.status !== 'usable'}
				<p class="blocked" role="status" data-qa="terminal-dcf-blocked">평가 보류 · {result.blockedReason}</p>
			{:else}
				<p data-qa="terminal-dcf-flow" class={{ blocked: basis.flowBasis !== 'FCFF' }}>
					{#if basis.flowBasis === 'FCFF'}기업 잉여현금흐름(FCFF) 전망
					{:else if basis.flowBasis === 'operatingCashflowLessCapexProxy'}영업현금흐름에서 설비투자를 차감한 대용치
					{:else}현금흐름 기준 미확인{/if}
					{#if basis.projectionYears != null} · 예측 기간 {basis.projectionYears}년{/if}
				</p>
				<div class="values">
					<div><small>주당 가치</small><strong>{money(result.perShareValue)} {result.currency}</strong></div>
					<div><small>할인율</small><strong>{rate(result.discountRate)}</strong></div>
					<div><small>영구성장률</small><strong>{rate(result.terminalGrowth)}</strong></div>
				</div>
				{#each result.warnings ?? [] as warning}
					<p class="blocked">{warning}</p>
				{/each}
				{#if basis.waccEvidence && basis.waccSource === 'companyWacc'}
					{const evidence = $derived(basis.waccEvidence)}
					<p class="weights">
						{#if evidence.marketCap != null && evidence.marketCap > 0}
							시가총액 {money(evidence.marketCap)} {result.currency} 기준
						{:else}
							시가총액 미확인 · 장부자본 기준
						{/if}
						{#if evidence.beta != null}
							· {evidence.betaSource === 'regression' ? '회귀 베타' : '베타'} {Number(evidence.beta.toFixed(4))}
							{#if evidence.betaSource === 'regression' && evidence.betaR2 != null} (R² {Number(evidence.betaR2.toFixed(3))}){/if}
						{/if}
						{#if evidence.isStale} · 과거 시세 적용{/if}
						{#if evidence.totalDebt != null} · 총차입금 {money(evidence.totalDebt)} {result.currency}{/if}
					</p>
				{:else if basis.waccSource === 'company.sectorParams'}
					<p class="weights">업종 할인율 적용</p>
				{:else if basis.waccSource === 'dcf.default'}
					<p class="weights">기본 할인율 적용</p>
				{/if}
				<h3>주당 가치 민감도</h3>
				<p>행은 할인율, 열은 영구성장률입니다. 강조한 칸이 기준값입니다.</p>
				<div class="matrix">
					<table data-qa="terminal-dcf-grid">
						<thead><tr><th scope="col">{result.currency}</th>
							{#each result.grid.filter((cell) => cell.row === 0) as cell}
								<th scope="col">{rate(cell.terminalGrowth)}</th>
							{/each}
						</tr></thead>
						<tbody>
							{#each result.grid.filter((cell) => cell.col === 0) as first}
								<tr>
									<th scope="row">{rate(first.wacc)}</th>
									{#each result.grid.filter((cell) => cell.row === first.row) as cell}
										<td class={{ base: cell.wacc === result.discountRate && cell.terminalGrowth === result.terminalGrowth }}
											title={cell.blockedReason ?? undefined}>{cell.status === 'usable' ? money(cell.perShareValue) : '-'}</td>
									{/each}
								</tr>
							{/each}
						</tbody>
					</table>
				</div>
				{#if result.grid.some((cell) => cell.status !== 'usable')}
					{#each new Set(result.grid.map((cell) => cell.blockedReason).filter(Boolean)) as reason}
						<p>- {reason}</p>
					{/each}
				{/if}
			{/if}
			{#if basis.sharesInput || basis.netDebt != null}
				<h3>주당 가치 환산 근거</h3>
				{#if result.enterpriseValue != null}
					<div class="detail">기업가치 {money(result.enterpriseValue)} {result.currency}</div>
				{/if}
				{#if basis.nci != null}
					<div class="detail" data-qa="terminal-dcf-nci">
						비지배지분 {money(basis.nci)} {result.currency} ·
						{basis.nciBasis === 'bookValue' ? '장부금액' : basis.nciBasis === 'equityDifference' ? '자본 차액' : basis.nciBasis === 'assumedZero' ? '금액 미확인으로 0 가정' : '산출 기준 미확인'}
					</div>
				{/if}
				{#if result.equityValue != null}
					<div class="detail">순차입금과 비지배지분 차감 후 주주가치 {money(result.equityValue)} {result.currency}</div>
				{/if}
				{#if basis.sharesInput}
					<div class="detail">{basis.sharesInput.shareClass === 'common' ? '유통 보통주' : '주식 수'} {money(basis.sharesInput.value)}주 · 기준일 {basis.sharesInput.period ?? '미확인'}
						{@render receipt(basis.sharesInput.rceptNo)}
					</div>
				{/if}
				{#if basis.netDebt != null}
					<details>
						<summary data-qa="terminal-dcf-debt">순차입금 {money(basis.netDebt)} {result.currency}</summary>
						{#each Object.values(basis.debtEvidence ?? {}) as item}
							<div>{item.period} · {item.accountNm} {money(item.amount)} {result.currency} {@render receipt(item.rceptNo)}</div>
						{:else}
							<div>{basis.netDebtBasis === 'balanceSheet' ? '기말 재무상태표 계정 적용' : '공시 계정별 원문 미확인'}</div>
						{/each}
					</details>
				{/if}
			{/if}
			{#if basis.flowPeriods?.length}
				<h3>분기별 공시 근거</h3>
				{#each basis.flowPeriods as period}
					<section>
						<b>{period}</b>
						{#each accounts as [key, label]}
							{const entry = $derived(basis.flowEvidence?.[period]?.[key])}
							<div class="account">
								<div>{label} · {money(entry?.value ?? null)} {entry?.currency ?? ''}</div>
								{#each entry?.operands ?? [] as item, i}
									<div class="source">
										{item.period}{i ? ' 차감' : ''} {@render receipt(item.rceptNo)}
										{#if item.priorRceptNo}정정 전 {@render receipt(item.priorRceptNo)}{/if}
									</div>
								{/each}
							</div>
						{/each}
					</section>
				{/each}
			{/if}
		{/if}
	{:catch}
		<p role="alert">평가 자료를 불러오지 못했습니다.</p>
	{/await}
</dialog>

<style>
	dialog {
		margin: auto; padding: 0 22px 18px; width: min(740px, calc(100vw - 24px)); max-height: 88dvh;
		border: 1px solid var(--dl-line); border-radius: 14px; box-sizing: border-box;
		background: var(--dl-bg-modal); color: var(--dl-ink); font: 14px/1.55 var(--sans);
		font-variant-numeric: tabular-nums; overflow-y: auto;
	}
	dialog::backdrop { background: color-mix(in srgb, var(--dl-ink) 38%, transparent); }
	header { position: sticky; top: 0; display: flex; justify-content: space-between; align-items: center; background: var(--dl-bg-modal); padding: 16px 0 12px; border-bottom: 1px solid var(--dl-line); }
	button { cursor: pointer; color: var(--dl-accent); background: var(--dl-accent-soft); border: none; border-radius: 6px; min-height: 44px; padding: 0 16px; font: inherit; }
	h2 { font-size: 20px; margin: 0; }
	h3 { font-size: 16px; margin: 18px 0 2px; }
	p, small { font-size: 13px; color: var(--dl-ink-mute); margin: 0 0 10px; }
	.period, p[role] { margin-top: 12px; }
	.weights { margin-top: 8px; }
	.blocked { color: var(--dl-warn); }
	.values { display: flex; justify-content: space-between; gap: 6px; }
	strong { display: block; font-size: 18px; }
	.matrix { overflow-x: auto; }
	table { border-collapse: collapse; width: 100%; font-size: 13px; text-align: right; }
	th, td { border-bottom: 1px solid var(--dl-line); padding: 7px 8px; white-space: nowrap; }
	th { background: var(--dl-bg-base); font-weight: 600; }
	.base { background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; }
	section { display: grid; grid-template-columns: 80px 1fr 1fr; gap: 8px; padding: 10px 0; border-top: 1px solid var(--dl-line); font-size: 13px; }
	.source { color: var(--dl-ink-mute); }
	.detail, details { font-size: 13px; padding-block: 4px; }
	summary { cursor: pointer; }
	summary:hover { color: var(--dl-accent); }
	a { color: var(--dl-accent); text-decoration: underline; }
	@media (max-width: 640px) {
		dialog { padding-inline: 14px; }
		section { grid-template-columns: 1fr; gap: 4px; }
		strong { font-size: 15px; }
		th, td { font-size: 11px; padding: 8px 2px; }
	}
</style>
