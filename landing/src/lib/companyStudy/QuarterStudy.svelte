<script lang="ts">
	// 분석 질문을 분기별로 읽는 화면입니다. 왼쪽은 선택한 분기의 답과 근거를 위에서 아래로 읽는 영역이고,
	// 오른쪽은 공시뷰어와 같이 분기를 열로 놓고(최신이 왼쪽) 같은 눈금의 그래프로 변화를 비교하는 영역입니다.
	import { replaceParams } from '$lib/companyCondition.svelte';
	import QuarterFigure from './QuarterFigure.svelte';
	import type { QuarterStudyData } from './quarters';

	let { study, period }: { study: QuarterStudyData; period: string } = $props();
	const at = $derived(Math.max(0, study.quarters.findIndex((quarter) => quarter.period === period)));
	const now = $derived(study.quarters[at]);
	const areas = $derived([...new Set(study.rows.map(({ area }) => area))]);
	/** ⟨이전 표기⟩와 ⟦새 표기⟧를 기준으로 문장을 나눕니다. 날짜가 줄 끝에서 나뉘지 않게 줄바꿈 없는 붙임표를 사용합니다. */
	const pieces = (text: string) => text.split(/(⟨[^⟩]*⟩|⟦[^⟧]*⟧)/).filter(Boolean)
		.map((part) => ({ kind: part.charAt(0), text: part.replace(/[⟨⟩⟦⟧]/g, '').replace(/(?<=\d)-(?=\d)/g, '\u2011') }));

	// 읽고 있는 질문을 목차에 표시합니다.
	let active = $state('');
	$effect(() => {
		const seen = new IntersectionObserver((entries) => {
			for (const entry of entries) if (entry.isIntersecting) active = entry.target.id;
		}, { rootMargin: '-25% 0px -65% 0px' });
		document.querySelectorAll('.question').forEach((element) => seen.observe(element));
		return () => seen.disconnect();
	});
</script>

<div class="study">
	<aside>
		<nav aria-label="분석 질문">
			{#each areas as area (area)}
				<p>{area}</p>
				{#each study.rows.filter((row) => row.area === area) as row (row.id)}
					<a href="#q{row.id}" class={{ on: active === `q${row.id}` }}>{row.title}</a>
				{/each}
			{/each}
		</nav>
	</aside>

	<div class="board">
		<header>
			<h1>{now.label}에 달라진 내용</h1>
			<p>{now.lead}</p>
		</header>
		<div class="heads">
			<p>분기를 선택하면 그 분기의 답을 표시합니다</p>
			<div class="cols">
				{#each study.quarters as quarter, i (quarter.period)}
					<div class={{ main: i === at }}>
						<button type="button" aria-pressed={i === at} onclick={() => replaceParams({ period: quarter.period })}><span>{quarter.label.slice(0, 5)}</span> {quarter.label.slice(6)}</button>{#if !i}<em>최신</em>{/if}
						<small>{quarter.span} <a href={`https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${quarter.receipt}`} target="_blank" rel="noopener noreferrer">원본 ↗</a></small>
					</div>
				{/each}
			</div>
		</div>

		{#each study.rows as row (row.id)}
			{const cell = $derived(row.cells[at])}
			<section class="question" id="q{row.id}">
				<div class="head">
					<h2>{row.title}</h2>
					<p class="answer">{cell.answer}</p>
				</div>
				<div class="figs">
					<p class="note">{row.note}</p>
					<div class="cols">
						{#each study.quarters as quarter, i (quarter.period)}
							<a class={['fig', { main: i === at }]} href={quarter.links[row.cells[i].sources[0]]} target="_blank" rel="noopener noreferrer" title="{quarter.label} 공시 원문: {row.cells[i].sources[0]}">
								<strong>{quarter.label}</strong>
								<QuarterFigure figure={row.figure} cell={row.cells[i]} row={row.cells} />
								<p class="brief">{row.cells[i].brief}</p>
							</a>
						{/each}
					</div>
				</div>
				<div class="body">
					<p class="text">{#each pieces(cell.text) as { kind, text }, k (k)}{#if kind === '⟦'}<mark>{text}</mark>{:else}{text}{/if}{/each}</p>
					<div class="origin">
						<b>공시 원문</b>
						{#each cell.origin.split('\n') as line (line)}
							<p>{#each pieces(line) as { kind, text }, k (k)}{#if kind === '⟨'}<del>{text}</del>{' '}{:else if kind === '⟦'}<ins>{text}</ins>{:else}{text}{/if}{/each}</p>
						{/each}
					</div>
					<p class="from">{#each cell.sources as title (title)}<a href={now.links[title]} target="_blank" rel="noopener noreferrer">{title}</a>{/each}</p>
				</div>
			</section>
		{/each}

		<section class="open">
			<h2>보고서로 답할 수 없는 질문</h2>
			{#each study.open as { id, title, reason } (id)}<p><b>{title}</b>{reason}</p>{/each}
		</section>
		<p class="note">분기 금액은 누적 공시액의 차이로 계산했습니다. 금액과 비율은 반올림했습니다.</p>
	</div>
</div>

<style>
	.study { --gap: 20px; --h: 200px; display: grid; grid-template-columns: 216px minmax(0, 1fr); color: var(--dl-ink); word-break: keep-all; }
	h1, h2, p { margin: 0; }
	aside { border-right: 1px solid var(--dl-line); }
	nav { position: sticky; top: 110px; display: grid; max-height: calc(100vh - 110px); overflow-y: auto; padding: 20px 10px 24px 24px; scrollbar-width: thin; }
	nav p { margin: 14px 0 2px; font-size: 13px; font-weight: 700; color: var(--dl-ink-dim); }
	nav p:first-child { margin-top: 0; }
	nav a { padding: 6px 10px; margin-left: -10px; border-radius: 8px; font-size: 14px; line-height: 1.4; letter-spacing: -0.02em; color: var(--dl-ink-mute); text-decoration: none; }
	nav a:hover { color: var(--dl-ink); }
	nav a.on { background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; }

	.board { max-width: 1320px; padding: 0 32px 96px 40px; }
	header { padding: 26px 0 16px; }
	h1 { font-size: 30px; line-height: 1.3; font-weight: 800; letter-spacing: -0.035em; }
	header p { margin-top: 4px; font-size: 18px; line-height: 1.6; color: var(--dl-ink-mute); }

	/* 머리줄과 모든 질문이 같은 열을 사용합니다. */
	.heads, .question { display: grid; grid-template-columns: minmax(0, 4fr) minmax(0, 7fr); column-gap: 52px; }
	.cols { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--gap); }
	.heads { position: sticky; top: 110px; z-index: 5; align-items: end; padding: 9px 0 8px; border-bottom: 1px solid var(--dl-ink); background: var(--dl-paper); }
	.heads > p { text-align: right; font-size: 13px; color: var(--dl-ink-dim); }
	.heads button { padding: 0; border: 0; background: none; color: var(--dl-ink-mute); font: 700 16px/1.4 var(--dl-font-ui); letter-spacing: -0.03em; white-space: nowrap; cursor: pointer; }
	.heads em { margin-left: 6px; padding: 1px 6px; border-radius: 6px; background: var(--dl-accent-soft); font-size: 12px; font-style: normal; font-weight: 700; color: var(--dl-accent); }
	.heads button:hover, .heads .main button { color: var(--dl-accent); }
	.heads .main button { font-weight: 800; }
	.heads small { display: flex; gap: 8px; font-size: 13px; color: var(--dl-ink-dim); white-space: nowrap; }
	small a { color: inherit; text-decoration: none; }
	small a:hover { color: var(--dl-accent); }

	.question { grid-template: 'head figs' auto 'body figs' 1fr / minmax(0, 4fr) minmax(0, 7fr); padding: 36px 0 38px; border-bottom: 1px solid var(--dl-line); scroll-margin-top: 158px; }
	.head { grid-area: head; }
	.figs { grid-area: figs; }
	.body { grid-area: body; }
	h2 { font-size: 15px; line-height: 1.5; font-weight: 700; letter-spacing: -0.02em; color: var(--dl-ink-dim); }
	.answer { margin-top: 4px; font-size: 25px; line-height: 1.36; font-weight: 800; letter-spacing: -0.035em; text-wrap: balance; }
	.note { font-size: 13px; line-height: 1.6; color: var(--dl-ink-dim); }
	.figs .note { min-height: 42px; }

	/* 선택한 분기만 강조색을 사용하고 다른 분기는 글자색에서 만든 회색을 사용합니다. 진한 색은 감소와 유출입니다. */
	.fig { --on: color-mix(in srgb, var(--dl-ink) 32%, var(--dl-paper)); --mid: color-mix(in srgb, var(--dl-ink) 18%, var(--dl-paper)); --soft: color-mix(in srgb, var(--dl-ink) 17%, var(--dl-paper)); --off: color-mix(in srgb, var(--dl-ink) 58%, var(--dl-paper)); --on-ink: var(--dl-ink-mute); display: block; container-type: inline-size; min-width: 0; color: inherit; text-decoration: none; }
	.fig.main { --on: var(--dl-accent); --mid: var(--dl-violet); --soft: color-mix(in srgb, var(--dl-violet) 55%, var(--dl-paper)); --off: var(--dl-ink); --on-ink: var(--dl-ink); }
	.cols .fig:last-child { --gap: 0px; }
	.fig strong { display: none; }
	.brief { margin-top: 12px; font-size: 14px; line-height: 1.55; letter-spacing: -0.02em; text-wrap: pretty; color: var(--dl-ink-mute); }
	.main .brief { font-weight: 600; color: var(--dl-ink); }

	.text { margin-top: 12px; font-size: 17px; line-height: 1.75; letter-spacing: -0.015em; text-wrap: pretty; }
	mark { padding: 1px 3px; margin: 0 -1px; border-radius: 4px; background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; box-decoration-break: clone; }
	.origin { margin-top: 14px; padding: 10px 14px 11px; border-radius: 10px; background: var(--dl-bg-base); font-size: 14px; line-height: 1.6; letter-spacing: -0.01em; overflow-wrap: anywhere; color: var(--dl-ink-mute); }
	.origin p + p { margin-top: 4px; }
	.origin b { display: block; font-size: 13px; font-weight: 700; color: var(--dl-ink-dim); }
	del { color: var(--dl-ink-faint); }
	ins { color: var(--dl-accent); font-weight: 700; text-decoration: none; }
	.from { display: flex; flex-wrap: wrap; gap: 0 12px; margin-top: 8px; font-size: 13px; line-height: 1.7; }
	.from a { color: var(--dl-ink-dim); text-decoration: underline; text-decoration-color: var(--dl-line-strong); text-underline-offset: 3px; }
	.from a:hover { color: var(--dl-accent); }

	.open { padding: 32px 0 20px; }
	.open p { margin-top: 10px; font-size: 16px; line-height: 1.7; color: var(--dl-ink-mute); }
	.open b { display: block; font-weight: 700; color: var(--dl-ink); }

	@media (max-width: 1360px) {
		.study { display: block; }
		aside { display: none; }
		.board { margin: 0 auto; padding: 0 32px 80px; }
	}
	/* 폭이 좁으면 답, 그래프, 설명을 위에서 아래로 배치합니다. */
	@media (max-width: 1180px) {
		.heads { display: block; }
		.heads > p { display: none; }
		.question { grid-template: 'head' auto 'figs' auto 'body' auto / minmax(0, 1fr); }
		.figs { margin-top: 10px; }
		.figs .note { min-height: 0; margin-bottom: 8px; }
		.text { margin-top: 20px; }
	}
	@media (max-width: 760px) {
		.heads { top: 56px; }
		.question { scroll-margin-top: 104px; }
	}
	@media (max-width: 720px) {
		.study { --gap: 16px; --h: 170px; }
		.board { padding: 0 16px 64px; }
		header { padding: 22px 0 12px; }
		h1 { font-size: 24px; }
		header p { font-size: 16px; }
		.heads .cols { display: flex; justify-content: space-between; gap: 6px; }
		.heads button { font-size: 15px; }
		.heads div:not(:last-child) button span, .heads small { display: none; }
		.heads div:last-child button { letter-spacing: -0.05em; }
		.question { padding: 30px 0 32px; }
		.answer { font-size: 23px; }
		.figs .cols { grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 22px; }
		.figs .fig:nth-child(2n) { --gap: 0px; }
		.fig strong { display: block; margin-bottom: 8px; font-size: 14px; font-weight: 700; letter-spacing: -0.03em; color: var(--dl-ink-mute); }
		.fig.main strong { color: var(--dl-accent); }
	}
</style>
