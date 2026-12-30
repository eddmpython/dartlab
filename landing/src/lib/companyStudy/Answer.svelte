<script lang="ts">
	import { FileText } from 'lucide-svelte';
	import { profileFor } from './companies';
	import { margin, number, states, yearOf, type Question, type Report, type Study } from './study';

	let { study, report, question, comparing }: { study: Study; report: Report; question: Question; comparing: boolean } = $props();
	const id = $derived(question.id);
	const answer = $derived(report.answers[id]);
	const level = $derived(answer[0]);
	const comparedMargin = $derived(comparing && id === '15');
	const refs = $derived(comparedMargin ? [report.id + '/isheet'] : answer[2]);
	const year = $derived(yearOf(report));
	const change = $derived(margin(report) - margin(report, 1));
	const plan = $derived(id === '40' && report.charts && 'before' in report.charts ? report.charts : null);
	const redemption = $derived(id === 'K6' && report.charts && 'repayment' in report.charts ? report.charts.repayment : 0);
	const restated = $derived(report.code === '284740' && year === 2026 && (id === '15' || id === '30'));
</script>

<div class={['answer', { comparing }]} data-owner={report.code}>
	<div class="status">
		{#if comparing}<strong>{profileFor(report.code)?.name}</strong>{/if}
		<span class={level}>{states[level]}</span>
	</div>
	{#if id === '15' || id === '55'}
		<div class="bars">
			<span>영업이익률 · 1~9월</span>
			{#each [1, 0] as index}
				{const rate = $derived(margin(report, index))}
				<a href={study.sources[report.id + '/isheet'][2]} target="_blank" rel="noopener noreferrer">
					{year - index}년 <i><b style:width={rate * 100 / 30 + '%'}></b></i><strong>{number(rate, 1)}%</strong>
				</a>
			{/each}
		</div>
	{/if}
	{#if plan}
		<div class="steps">
			<a href={study.sources[refs[0]][2]} target="_blank" rel="noopener noreferrer">2024.12.18<b>생산라인 {plan.before}개</b>약 {number(plan.former)}억 원</a>
			<a href={study.sources[refs[1]][2]} target="_blank" rel="noopener noreferrer">2025.11.19<b>생산라인 {plan.after}개</b>약 {number(plan.amount)}억 원</a>
		</div>
	{:else if redemption}
		<div class="steps">
			<a href={study.sources[refs[1]][2]} target="_blank" rel="noopener noreferrer">2025년 1~9월<b>자기주식 처분</b>51,566주</a>
			<a href={study.sources[refs[0]][2]} target="_blank" rel="noopener noreferrer">2026년 1~9월<b>현금 상환</b>{number(redemption / 1e8, 2)}억 원</a>
		</div>
	{/if}
	<p>
		{#if comparedMargin}
			전년 동기보다 {number(Math.abs(change), 2)}%p {change > 0 ? '상승' : '하락'}했습니다.
		{:else if plan}
			중국 자싱 공장의 계획 생산라인 수는 {number((plan.after / plan.before - 1) * 100, 1)}%, 예상 투자액은 약 {number((plan.amount / plan.former - 1) * 100, 1)}% 증가했습니다.
		{:else}
			{answer[1]}
		{/if}
		{#if restated}전년 동기 영업이익은 재작성 금액입니다.{/if}
	</p>
	{#if answer[3] && !comparedMargin}<p class="limit">{answer[3]}</p>{/if}
	{#if level === 'need'}<p class="limit"><b>확인할 자료</b> {question.source}</p>{/if}
	{#if refs.length}
		<div class="citations">
			{#each refs as key}
				{const ref = $derived(study.sources[key])}
				<a href={ref[2]} target="_blank" rel="noopener noreferrer" title={profileFor(ref[3])?.name + ' · ' + ref[0] + ' · ' + ref[1]}>
					<FileText size={14} />
					<span>{ref[3] === report.code ? '' : profileFor(ref[3])?.name + ' '}{ref[0].startsWith(String(year)) ? '' : ref[0].slice(0, 4) + '년 '}{ref[1].replace(/^[\dIVX]+(?:-\d+)?\.\s*/, '')}</span>
				</a>
			{/each}
		</div>
	{/if}
</div>

<style>
	.answer { min-width: 0; line-height: 1.64; }
	.status, .status span, .citations, .citations a, .bars a { display: flex; align-items: center; }
	.status { gap: 2px 10px; flex-wrap: wrap; font-size: 1.02rem; margin-bottom: 6px; }
	.status span { font-size: .8125rem; color: var(--dl-ink-mute); font-weight: 650; gap: 5px; }
	.status .fact { color: var(--dl-accent); }
	.status span::before { content: ''; display: block; width: 11px; height: 11px; border: 1px solid; border-radius: 50%; }
	.fact::before { background: currentColor; }
	.part::before { background: linear-gradient(to right, currentColor 50%, transparent 50%); }
	.self::before { border-radius: 2px; }
	.limit { font-size: .9125rem; color: var(--dl-ink-mute); margin-top: 6px; }
	.citations { gap: 0 16px; flex-wrap: wrap; }
	.citations a { gap: 4px; min-height: 44px; color: var(--dl-ink-mute); font-size: .855rem; font-weight: 550; line-height: 1.45; }
	.citations :global(svg) { flex-shrink: 0; }
	a:hover { color: var(--dl-accent); text-decoration: underline; text-underline-offset: 3px; }
	.bars { font-size: .875rem; color: var(--dl-ink-mute); margin: 8px 0; }
	.bars a { gap: 14px; min-height: 38px; }
	.bars strong { min-width: 54px; font-size: 1rem; color: var(--dl-ink); text-align: right; }
	i { background: var(--dl-mkt-bg); flex: 1; border-radius: 2px; height: 8px; }
	i b { display: block; height: 100%; background: var(--dl-ink-mute); border-radius: 2px; }
	a:last-child i { background: var(--dl-accent-soft); }
	a:last-child i b { background: var(--dl-accent); }
	.steps { display: flex; background: var(--dl-mkt-bg); padding: 13px; margin-block: 12px; font-size: .875rem; gap: 12px; border-radius: 10px; }
	.steps a { flex: 1; }
	.steps b { display: block; font-size: 1rem; }
	@media (max-width: 760px) {
		.answer { font-size: .938rem; }
		.limit { font-size: .87rem; }
		.citations a { text-decoration: underline; text-underline-offset: 4px; }
		.citations :global(svg) { display: none; }
		.bars a { min-height: 44px; }
	}
	@media (max-width: 620px) {
		.comparing:not(:first-child) { border-left: 1px solid var(--dl-line); padding-left: 11px; }
		.status { display: grid; }
		.comparing { font-size: .89rem; }
		.bars a { flex-wrap: wrap; justify-content: space-between; gap: 3px; min-height: 44px; }
		.bars i { order: 3; flex-basis: 100%; }
		.bars { font-size: .815rem; margin: 4px 0; }
		.steps { flex-direction: column; }
	}
</style>
