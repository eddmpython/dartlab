<script lang="ts">
	// 분석 질문을 위에서 아래로 한 가지씩 읽는 화면입니다. 첫 화면은 결론과 이유, 다섯 수치이고, 그다음부터 질문마다 답, 그래프, 이유, 공시 원문을 한 단으로 이어서 표시합니다.
	// 그래프는 보고 있는 분기를 1년 전이나 직전 분기와 비교합니다. 다른 회사를 선택하면 그래프 하나에 두 회사를 함께 표시합니다.
	// 강조색은 보고 있는 분기나 회사이고 회색은 비교하는 분기나 회사입니다.
	import { replaceParams } from '$lib/companyCondition.svelte';
	import QuarterFigure from './QuarterFigure.svelte';
	import QuarterGlance from './QuarterGlance.svelte';
	import QuarterProof from './QuarterProof.svelte';
	import { duel, keep, leaders, opening, versus, type StudyCompany } from './quarters';

	// last이면 1년 전 대신 직전 분기와 비교합니다.
	let { company, peers, period, last, vs }: { company: StudyCompany; peers: StudyCompany[]; period: string; last: boolean; vs: string[] } = $props();
	const study = $derived(company.study);
	const now = $derived(study.quarters.find((quarter) => quarter.period === period) ?? study.quarters[0]);
	const order = $derived(study.quarters.indexOf(now));
	const at = $derived(study.axis.indexOf(now.period));
	const pick = (period: string) => replaceParams({ period });

	const peer = $derived(peers.find(({ code }) => vs.includes(code)));
	const list = $derived([company, ...(peer ? [peer] : [])]);
	const quarterOf = ({ study }: StudyCompany) => study.quarters.find(({ period }) => period === now.period);
	const choices = $derived([
		{ label: '1년 전', on: !peer && !last, change: { from: '', vs: '' } },
		{ label: '직전 분기', on: !peer && last, change: { from: 'last', vs: '' } },
		...peers.map((one) => ({ label: one.name, on: one === peer, change: { from: '', vs: one.code } }))
	]);

	/** 비교하는 분기의 순서와 이름입니다. */
	const span = (from: number) => ({ from, at, when: from === at - 4 ? '1년 전' : `${study.axis[from].slice(0, 4)}년 ${study.axis[from].slice(5)}분기` });
	const pair = $derived(span(at - (last && !peer ? 1 : 4)));
	/** 첫 화면의 결론과 수치입니다. 1년 전 금액과 회계 기준이 다른 회사가 있으면 자료에서 정한 분기와 비교하고, 순이익이 줄어든 원인은 1년 전과 비교할 때만 표시합니다. */
	const glance = $derived.by(() => {
		const changed = pair.from === at - 4 ? list.find((one) => quarterOf(one)?.against) : undefined;
		const other = changed ? span(study.axis.indexOf(quarterOf(changed)!.against!)) : pair;
		const causes = other.from === at - 4 ? list.map((one) => quarterOf(one)?.cause) : [];
		const [title, reasons] = peer ? leaders(list, other, causes) : opening(study, other, { cause: causes[0], outflow: now.outflow });
		return { title, reasons: changed ? [...reasons, `${changed.name}의 1년 전 금액은 회계 기준이 달라 ${other.when} 금액과 비교합니다.`] : reasons, span: other };
	});

	/** 질문마다 답이 있는 회사의 자료입니다. 비교하는 회사만 공시한 질문도 표시합니다. */
	const questions = $derived([...new Set(list.flatMap(({ study }) => study.rows.map(({ id }) => id)))].map((id) => ({
		id,
		sides: list.flatMap((one) => {
			const row = one.study.rows.find((row) => row.id === id);
			const quarter = quarterOf(one);
			return row && quarter ? [{ one, row, cell: row.cells[one.study.quarters.indexOf(quarter)], links: quarter.links }] : [];
		})
	})));

	// 읽고 있는 질문을 목차에 표시합니다.
	let active = $state('');
	$effect(() => {
		void questions;
		const watch = new IntersectionObserver((entries) => {
			for (const entry of entries) if (entry.isIntersecting) active = entry.target.id;
		}, { rootMargin: '-25% 0px -65% 0px' });
		document.querySelectorAll('.question').forEach((element) => watch.observe(element));
		return () => watch.disconnect();
	});
</script>

{#snippet arrow(label: string, to: number, d: string)}
	<button type="button" aria-label={label} disabled={!study.quarters[to]} onclick={() => pick(study.quarters[to].period)}><svg viewBox="0 0 24 24" aria-hidden="true"><path {d} /></svg></button>
{/snippet}

<div class="study">
	<div class="hero">
		<div class="top">
			<h1>{company.name} <small>{company.code}</small></h1>
			<div class="turn" role="group" aria-label="분기 이동">
				{@render arrow('이전 분기', order + 1, 'm14 7-5 5 5 5')}
				<b aria-live="polite">{now.label}</b>
				{@render arrow('다음 분기', order - 1, 'm10 7 5 5-5 5')}
			</div>
			<div class="with" role="group" aria-label="비교 선택">
				<span>비교</span>
				{#each choices as { label, on, change } (label)}<button type="button" aria-pressed={on} onclick={() => replaceParams(change)}>{label}</button>{/each}
			</div>
		</div>
		<h2>{keep(glance.title)}</h2>
		{#each glance.reasons as reason (reason)}<p class="lead">{keep(reason)}</p>{/each}
		<QuarterGlance companies={list} axis={study.axis} {...glance.span} />
	</div>

	<aside>
		<nav aria-label="분석 질문">
			{#each questions as { id, sides } (id)}<a href="#q{id}" class={{ on: (active || `q${questions[0].id}`) === `q${id}` }}>{sides[0].row.topic}</a>{/each}
		</nav>
	</aside>

	<div class="board">
		{#each questions as { id, sides } (id)}
			{const [{ one, row, cell, links }] = $derived(sides)}
			{const rows = $derived(sides.map(({ row }) => row))}
			<section class="question" id="q{id}">
				<h3>{row.title}</h3>
				{#if sides.length > 1}
					<p class="answer">{keep(versus(rows, list, at))}</p>
					<QuarterFigure row={duel(rows, list)} {cell} axis={study.axis} quarters={study.quarters} {at} onpick={pick} />
					{#if row.term}<p class="term">{keep(row.term)}</p>{/if}
					<div class="sides">
						{#each sides as { one, row, cell, links }, i (one.code)}
							<div>
								<h4><i class={{ now: !i }}></i>{one.name}</h4>
								<QuarterProof {cell} lead={cell.answer} text={cell.text} small={[cell.more, row.note, row.lanes && row.guide]} {links} />
							</div>
						{/each}
					</div>
				{:else}
					<p class="answer">{keep((last && !peer && cell.last) || cell.answer)}</p>
					{#if peer}<p class="term">{one.name}만 공시한 수치입니다.</p>{/if}
					<QuarterFigure {row} {cell} axis={study.axis} quarters={study.quarters} {at} from={pair.from} when={pair.when} onpick={pick} />
					<QuarterProof {cell} lead={cell.see ?? row.see} text={[cell.text, row.term].filter(Boolean).join(' ')} small={[cell.more, row.note, row.guide]} {links} />
				{/if}
			</section>
		{/each}

		<section class="open">
			<h3>보고서로 답할 수 없는 질문</h3>
			{#each study.open.filter(({ id }) => !questions.some((question) => question.id === id)) as { id, title, reason } (id)}<p><b>{title}</b> {reason}</p>{/each}
			<p>분기 금액은 누적 공시액의 차이로 계산했습니다. 금액과 비율은 반올림했습니다.</p>
		</section>
	</div>
</div>

<style>
	/* 본문은 한 단이며 목차는 왼쪽 여백에 표시합니다. */
	.study { --page: var(--dl-mkt-bg); display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 840px) minmax(0, 1fr); max-width: 1536px; margin: 0 auto; padding: 0 24px; color: var(--dl-ink); word-break: keep-all; }
	.hero, .board { grid-column: 2; }
	aside { grid-area: 2 / 1; }
	h1, h2, h3, h4, p { margin: 0; }

	.top { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 20px; padding-top: 24px; }
	h1 { font-size: 22px; line-height: 36px; font-weight: 800; letter-spacing: -0.035em; }
	h1 small { margin-left: 2px; font-size: 14px; font-weight: 400; letter-spacing: 0; color: var(--dl-ink-dim); }
	.turn, .with { display: flex; align-items: center; }
	.turn b { font-size: 16px; font-weight: 700; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; }
	.turn button { display: grid; place-items: center; width: 36px; height: 36px; padding: 0; border: 0; border-radius: 999px; background: none; color: var(--dl-ink); cursor: pointer; }
	.turn button:hover { background: var(--dl-accent-soft); color: var(--dl-accent); }
	.turn button:disabled { background: none; color: var(--dl-ink-faint); cursor: default; }
	svg { width: 22px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; }
	.with { gap: 4px; margin-left: auto; }
	.with span { margin-right: 6px; font-size: 14px; color: var(--dl-ink-dim); }
	.with button { height: 36px; padding: 0 14px; border: 0; border-radius: 999px; background: none; color: var(--dl-ink-mute); font: 600 16px/1 var(--dl-font-ui); letter-spacing: -0.03em; white-space: nowrap; cursor: pointer; }
	.with button:hover { color: var(--dl-accent); }
	.with [aria-pressed='true'] { background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; }

	h2 { margin-top: 44px; font-size: 38px; line-height: 1.38; font-weight: 800; letter-spacing: -0.045em; text-wrap: balance; }
	.lead { font-size: 18px; line-height: 1.75; letter-spacing: -0.02em; color: var(--dl-ink-mute); text-wrap: pretty; }
	h2 + .lead { margin-top: 16px; }
	.hero > :global(:last-child) { margin-top: 36px; }

	nav { position: sticky; top: 56px; display: grid; justify-items: start; gap: 2px; padding-top: 104px; }
	nav a { padding: 4px 0; font-size: 14px; line-height: 1.5; letter-spacing: -0.02em; color: var(--dl-ink-dim); text-decoration: none; }
	nav a:hover { color: var(--dl-ink); }
	nav a.on { color: var(--dl-accent); font-weight: 700; }

	.question { padding-top: 104px; scroll-margin-top: -16px; }
	h3 { font-size: 18px; line-height: 1.5; font-weight: 600; letter-spacing: -0.02em; color: var(--dl-ink-mute); }
	.answer { margin-top: 6px; font-size: 30px; line-height: 1.42; font-weight: 800; letter-spacing: -0.04em; text-wrap: balance; }
	.term { max-width: 720px; margin-top: 8px; font-size: 18px; line-height: 1.75; letter-spacing: -0.02em; color: var(--dl-ink-mute); }
	.question > :global(.figure) { margin: 22px 0 20px; }

	/* 그래프 하나로 두 회사를 비교한 다음 회사마다 이유와 공시 원문을 표시합니다. */
	.sides { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); column-gap: 48px; margin-top: 24px; }
	h4 { margin-bottom: 4px; font-size: 16px; line-height: 1.5; font-weight: 700; letter-spacing: -0.03em; color: var(--dl-ink-mute); }
	h4 i { display: inline-block; width: 12px; height: 12px; margin-right: 7px; border-radius: 3px; background: color-mix(in srgb, var(--dl-ink) 46%, var(--page)); }
	.now { background: var(--dl-accent); }

	.open { padding: 104px 0 96px; }
	.open p { margin-top: 10px; font-size: 14px; line-height: 1.7; color: var(--dl-ink-dim); }
	.open b { font-weight: 600; color: var(--dl-ink-mute); }

	@media (max-width: 1240px) {
		.study { display: block; max-width: 888px; }
		aside { display: none; }
	}
	@media (max-width: 720px) {
		.study { padding: 0 16px; }
		.top { padding-top: 12px; gap: 4px; }
		.turn { margin: 0 -8px 0 auto; }
		.with { width: 100%; margin: 0 0 0 -2px; }
		.with button { padding: 0 11px; }
		h2 { margin-top: 24px; font-size: 27px; }
		.lead, .term { font-size: 17px; line-height: 1.65; }
		h2 + .lead { margin-top: 12px; }
		.lead + .lead { margin-top: 6px; }
		.hero > :global(:last-child) { margin-top: 24px; }
		.question { padding-top: 72px; }
		h3 { font-size: 16px; }
		.answer { font-size: 24px; }
		.question > :global(.figure) { margin: 16px 0; }
		.sides { display: block; }
		.sides > div + div { margin-top: 36px; }
		.open { padding: 72px 0 64px; }
	}
</style>
