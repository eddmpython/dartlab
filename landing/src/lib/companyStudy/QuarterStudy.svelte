<script lang="ts">
	// 분석 질문을 공시뷰어와 같은 방식으로 읽는 화면입니다. 행은 질문, 열은 분기(최신이 왼쪽)이며 달라진 부분을 강조합니다.
	// 첫 열은 읽는 글이고 나머지 열은 비교할 이전 분기입니다. 한 행의 그림은 모두 같은 눈금을 사용합니다.
	import { replaceParams } from '$lib/companyCondition.svelte';
	import type { QuarterRow, QuarterStudyData } from './quarters';

	let { study, period, links }: { study: QuarterStudyData; period: string; links: Record<string, string> } = $props();
	const start = $derived(Math.max(0, study.quarters.findIndex((quarter) => quarter.period === period)));
	const quarters = $derived(study.quarters.slice(start));
	const areas = $derived([...new Set(study.rows.map((row) => row.area))]);
	const dart = (receipt: string, title?: string) => links[`${receipt}/${title}`] ?? `https://dart.fss.or.kr/dsaf001/main.do?rcpNo=${receipt}`;
	const comma = (value: number) => Math.abs(value).toLocaleString('ko-KR');
	const signed = (value: number, text = comma(value)) => `${value > 0 ? '+' : value < 0 ? '−' : ''}${text}`;
	/** 강조 표시(⟦ ⟧)를 기준으로 문장을 나눕니다. 홀수 번째가 달라진 부분입니다. */
	const parts = (text: string) => text.split(/[⟦⟧]/);
	/** 공시 원문을 이전 표기, 새 표기, 그대로인 부분으로 나눕니다. 날짜가 줄 끝에서 나뉘지 않게 줄바꿈 없는 붙임표를 사용합니다. */
	const edits = (text: string) => text.split(/(⟨[^⟩]*⟩|⟦[^⟧]*⟧)/).filter(Boolean).map((part) => ({ text: part.replace(/[⟨⟩⟦⟧]/g, '').replace(/(?<=\d)-(?=\d)/g, '\u2011'), kind: part.charAt(0) }));
	const sum = (values: number[]) => values.reduce((a, b) => a + b, 0);
	const peak = ({ figure, values }: QuarterRow) => Math.max(...values.map((value) =>
		figure === 'stack' ? sum(value as number[]) : figure === 'hold' ? (value as number[])[1] : Math.max(...[value].flat().filter((item) => typeof item === 'number').map(Math.abs), 0)));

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

{#snippet label(main: string, delta = '', names: [name: string, amount: string][] = [])}
	<p class="label">
		{#if main}<b>{main}</b>{/if}{#if delta}<span>{delta}</span>{/if}
		{#each names as [name, amount] (name)}<small><i></i><em>{name}</em>{amount}</small>{/each}
	</p>
{/snippet}

{#snippet bars(heights: [kind: string, size: number][])}
	<div class="bars">{#each heights as [kind, size], i (i)}<i class={kind} style:--size={size}></i>{/each}</div>
{/snippet}

{#snippet figure(row: QuarterRow, at: number, main: boolean)}
	{const max = $derived(peak(row) || 1)}
	{const v = $derived([row.values[at]].flat() as number[])}
	{const pairs = $derived((unit: string) => v.slice(0, 2).map((amount, i) => [row.names![i], unit === '%' ? `+${amount.toFixed(1)}%` : comma(amount) + unit] as [string, string]))}
	{#if row.figure === 'stack'}
		<div class="stack">{#each v as amount, i (i)}<i class="c{i}" style:--size={amount / max}></i>{/each}</div>
		{@render label(`${comma(sum(v))}억 원`, '', main ? v.map((amount, i) => [row.names![i], `${comma(amount)}억`]) : [])}
	{:else if row.figure === 'units'}
		{const [count, [change]] = $derived(row.values[at] as [number, string[]])}
		{const gone = $derived(change.startsWith('−'))}
		<svg class="units" viewBox="0 0 98 42" aria-hidden="true">
			{#each Array(count + (gone ? 1 : 0)) as _, i (i)}
				<rect class={{ new: !gone && i === count - 1, gone: gone && i === count }} x={(i % 7) * 14 + 1} y={Math.floor(i / 7) * 14 + 1} width="11" height="11" rx="2" />
			{/each}
		</svg>
		{@render label(`${count}개`, `${change.charAt(0)}1`)}
	{:else if row.figure === 'dots'}
		<svg class="dots" viewBox="0 0 64 {Math.ceil(v[0] / 32) * 2}" aria-hidden="true">
			{#each Array(v[0]) as _, i (i)}<circle class={{ new: i >= v[0] - v[1] }} cx={(i % 32) * 2 + 1} cy={Math.floor(i / 32) * 2 + 1} r=".78" />{/each}
		</svg>
		{@render label(`${comma(v[0])}만 개`, `+${v[1]}만`)}
	{:else if row.figure === 'pair'}
		{@render bars(v.map((amount, i) => [`c${i}`, amount / max]))}
		{#if sum(v)}{@render label('', '', pairs('%'))}{:else}{@render label('기준')}{/if}
	{:else if row.figure === 'year'}
		{@render bars([['ago', v[2] / max], ['c0', v[0] / max], ['ago gap', v[3] / max], ['c0', v[1] / max]])}
		{@render label('', '', pairs('억'))}
	{:else if row.figure === 'flow'}
		<div class={['flow', { out: v[0] < 0 }]}><i style:--size={Math.abs(v[0]) / max}></i>{@render label(`${signed(v[0])}억 원`)}</div>
	{:else if row.figure === 'due'}
		{@render bars(v.map((amount, i) => [`c${i}`, amount / max]))}
		{@render label('', '', pairs('억'))}
	{:else if row.figure === 'promise'}
		{const [what, kept] = $derived(row.values[at] as [string, boolean])}
		<div class={['promise', { kept }]}><svg viewBox="0 0 24 24" aria-hidden="true">{#if kept}<path d="m6 12.500 4 4 8-9" />{/if}</svg></div>
		{@render label(what, kept ? '이행' : '')}
	{:else}
		{@render bars([['c0', v[1] / max]])}
		{@render label(`${v[0].toFixed(2)}%`, v[2] ? signed(v[2], `${v[2].toFixed(2)}%p`) : '')}
	{/if}
{/snippet}

<div class="study">
	<aside>
		<nav aria-label="분석 질문">
			{#each areas as area (area)}
				<p>{area}</p>
				{#each study.rows.filter((row) => row.area === area) as row (row.id)}
					<a href="#q{row.id}" class={{ on: active === `q${row.id}` }}>{row.title}</a>
				{/each}
			{/each}
			{#if !start}
				<p>다음 분기</p>
				<a href="#q{study.next.id}" class={{ on: active === `q${study.next.id}` }}>{study.next.title}</a>
			{/if}
		</nav>
	</aside>

	<div class="board" style:--n={quarters.length - 1}>
		<div class="intro">
			<h1>{quarters[0].label}에 달라진 내용</h1>
			{#if !start}<p>{study.lead}</p>{/if}
		</div>
		<div class="heads">
			{#each quarters as quarter, i (quarter.period)}
				<div class={{ main: !i, other: quarter.period.slice(0, 4) !== quarters[0].period.slice(0, 4) }}>
					<button type="button" disabled={!i} onclick={() => replaceParams({ period: quarter.period })}><span class="yearOf">{quarter.label.slice(0, 5)}</span> {quarter.label.slice(6)}</button>
					<span class="span">{quarter.span}</span>
					<a href={dart(quarter.receipt)} target="_blank" rel="noopener noreferrer">원본 ↗</a>
				</div>
			{/each}
		</div>

		{#each study.rows as row (row.id)}
			<section class="question" id="q{row.id}">
				<p class="area">{row.area}</p>
				<h2>{row.title}</h2>
				<p class="note">{row.note}</p>
				<div class="grid">
					{#each quarters as quarter, i (quarter.period)}
						<div class={['fig', `f-${row.figure}`, { main: !i, oldest: i === quarters.length - 1 }]}>{@render figure(row, start + i, !i)}</div>
					{/each}
					{#each quarters as quarter, i (quarter.period)}
						{const [text, sources] = $derived(row.cells[start + i])}
						<div class={['text', { main: !i }]}>
							<b class="when">{quarter.label}</b>
							<p>{#each parts(text) as part, k (k)}{#if k % 2}<mark>{part}</mark>{:else}{part}{/if}{/each}</p>
							{#if row.origin && start + i === 0}
								<p class="origin"><b>공시 원문</b>{#each edits(row.origin) as { text, kind }, k (k)}{#if kind === '⟨'}<del>{text}</del>{' '}{:else if kind === '⟦'}<ins>{text}</ins>{:else}{text}{/if}{/each}</p>
							{/if}
							<p class="from">{#each sources as title (title)}<a href={dart(quarter.receipt, title)} target="_blank" rel="noopener noreferrer">{title}</a>{/each}</p>
						</div>
					{/each}
				</div>
			</section>
		{/each}

		{#if !start}
			<section class="question next" id="q{study.next.id}">
				<h2>{study.next.title}</h2>
				<ol>{#each study.next.items as [name, detail] (name)}<li><b>{name}</b><span>{detail}</span></li>{/each}</ol>
			</section>
		{/if}
		<p class="note basis">분기 금액은 누적 공시액의 차이로 계산했습니다. 부품과 정수기 단가는 연초부터 해당 분기까지의 평균입니다.</p>
	</div>
</div>

<style>
	.study { display: grid; grid-template-columns: 232px minmax(0, 1fr); color: var(--dl-ink); word-break: keep-all; }
	h1, h2, p, ol { margin: 0; padding: 0; }
	aside { border-right: 1px solid var(--dl-line); }
	aside nav { position: sticky; top: 110px; display: grid; max-height: calc(100vh - 110px); overflow-y: auto; padding: 20px 12px 24px 24px; scrollbar-width: thin; }
	aside p { margin: 14px 0 2px; font-size: 13px; font-weight: 700; color: var(--dl-ink-dim); }
	aside p:first-child { margin-top: 0; }
	aside a { padding: 6px 10px; margin-left: -10px; border-radius: 8px; font-size: 14px; line-height: 1.4; letter-spacing: -0.02em; color: var(--dl-ink-mute); text-decoration: none; }
	aside a:hover { color: var(--dl-ink); }
	aside a.on { background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; }

	.board { max-width: 1240px; padding: 0 32px 96px 40px; }
	.intro { padding: 26px 0 14px; }
	h1 { font-size: 30px; line-height: 1.3; font-weight: 800; letter-spacing: -0.035em; }
	.intro p { margin-top: 4px; font-size: 18px; line-height: 1.6; color: var(--dl-ink-mute); }

	/* 첫 열은 읽기 폭, 이전 분기는 비교 폭입니다. 머리줄과 모든 행이 같은 열을 사용합니다. */
	.heads, .grid { display: grid; grid-template-columns: minmax(0, 2.2fr) repeat(var(--n), minmax(0, 1fr)); }
	.heads { position: sticky; top: 110px; z-index: 5; align-items: end; border-bottom: 1px solid var(--dl-ink); background: var(--dl-paper); }
	.heads div { display: flex; align-items: baseline; gap: 6px; padding: 10px 24px 9px 0; }
	.heads .main { padding-right: 44px; }
	.heads button { padding: 0; border: 0; background: none; color: var(--dl-ink-mute); font: 700 15px/1.5 var(--dl-font-ui); letter-spacing: -0.03em; white-space: nowrap; cursor: pointer; }
	.heads button:hover:not(:disabled) { color: var(--dl-accent); }
	.heads .main button { font-size: 18px; font-weight: 800; color: var(--dl-accent); cursor: default; }
	.heads .span, .heads a { font-size: 13px; color: var(--dl-ink-dim); white-space: nowrap; }
	.heads a { margin-left: auto; text-decoration: none; }
	.heads a:hover { color: var(--dl-accent); }

	.question { padding: 34px 0 30px; border-bottom: 1px solid var(--dl-line); scroll-margin-top: 150px; }
	.area { display: none; }
	h2 { font-size: 22px; line-height: 1.4; font-weight: 800; letter-spacing: -0.03em; }
	.note { margin-top: 2px; font-size: 13px; line-height: 1.6; color: var(--dl-ink-dim); }

	.fig { --room: 92px; --w: 30px; --a: #aba7b2; --b: #cdc9c6; --c: #e6e3dc; position: relative; display: flex; flex-direction: column-reverse; align-items: flex-start; gap: 8px; height: 142px; border-bottom: 1px solid var(--dl-line-strong); }
	.main { --a: var(--dl-accent); --b: var(--dl-violet); --c: #ddd5f9; }
	.fig.main { --w: 46px; flex-direction: row; align-items: flex-end; gap: 24px; }
	.label { display: grid; gap: 1px; font-size: 14px; font-weight: 600; line-height: 1.35; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; color: var(--dl-ink-mute); white-space: nowrap; }
	.label b { font-size: 16px; font-weight: 800; }
	.label small { display: flex; align-items: center; gap: 5px; font-size: 13px; font-weight: 700; }
	.label small i { width: 9px; height: 9px; border-radius: 2px; background: var(--a); }
	.label small:nth-of-type(2) i { background: var(--b); }
	.label small:nth-of-type(3) i { background: var(--c); }
	.f-year .label small i { display: none; }
	.label em { display: none; font-style: normal; font-weight: 500; }
	.main .label { gap: 2px; padding-bottom: 8px; color: var(--dl-ink); }
	.main .label b { font-size: 34px; line-height: 1.2; font-weight: 900; letter-spacing: -0.045em; }
	.main .label span { font-size: 20px; font-weight: 800; color: var(--dl-accent); }
	.main .label small { font-size: 20px; font-weight: 800; }
	.main .label em { display: inline; font-size: 15px; }
	.main.f-stack .label small { font-size: 16px; }

	.stack i, .bars i { display: block; height: max(calc(var(--size) * var(--room)), 1px); }
	.stack { display: flex; flex-direction: column-reverse; width: calc(var(--w) * 1.8); overflow: hidden; border-radius: 5px 5px 0 0; }
	.stack i + i { border-top: 2px solid var(--dl-paper); }
	.bars { display: flex; align-items: flex-end; gap: 4px; }
	.bars i { width: var(--w); border-radius: 5px 5px 0 0; }
	.c0 { background: var(--a); }
	.c1 { background: var(--b); }
	.c2 { background: var(--c); }
	.f-year .bars i { width: calc(var(--w) * 0.82); }
	.ago { border: 2px solid var(--b); border-bottom: 0; }
	.gap { margin-left: 8px; }
	.dots { width: 112px; height: 91px; }
	.main .dots { width: 150px; height: 122px; }
	.dots circle { fill: #cbc7c1; }
	.units rect { fill: var(--c); }
	.main .dots circle { fill: #c9bdf4; }
	.units .new, .main .dots .new { fill: var(--a); }
	.dots .new { fill: var(--dl-ink-mute); }
	.f-units { height: 112px; }
	.f-promise { height: 138px; }
	.units { width: 112px; height: 48px; margin-bottom: 10px; }
	.main .units { width: 178px; height: 76px; }
	.units .gone { fill: none; stroke: var(--a); stroke-width: 1.5; stroke-dasharray: 2.4 2; }

	/* 0원 선이 모든 열을 지나고, 금액은 막대와 반대쪽에 표시합니다. */
	.f-flow { display: block; height: 150px; border-bottom: 0; }
	.f-flow::before { content: ''; position: absolute; top: 46px; left: 0; right: 0; border-top: 1px solid var(--dl-ink); }
	.flow i { position: absolute; bottom: calc(100% - 46px); left: 0; width: calc(var(--w) * 1.8); height: calc(var(--size) * 92px); border-radius: 5px 5px 0 0; background: var(--a); }
	.flow.out i { top: 47px; bottom: auto; border-radius: 0 0 5px 5px; }
	.flow .label { position: absolute; top: 54px; padding: 0; }
	.flow.out .label { top: auto; bottom: calc(100% - 44px); }

	.f-promise { justify-content: flex-start; border-bottom: 0; }
	.fig.main.f-promise { flex-direction: column-reverse; align-items: flex-start; gap: 4px; }
	.f-promise::before { content: ''; position: absolute; left: 0; right: 0; bottom: 25px; border-top: 3px solid var(--dl-accent); }
	.f-promise.oldest::before { display: none; }
	.promise { position: relative; flex: none; display: grid; place-items: center; width: 42px; height: 42px; margin-bottom: 4px; border: 3px solid var(--dl-accent); border-radius: 50%; background: var(--dl-paper); }
	.promise.kept { background: var(--dl-accent); }
	.promise svg { width: 26px; fill: none; stroke: var(--dl-mkt-card); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }

	.text { padding: 12px 24px 0 0; }
	.text p { font-size: 14px; line-height: 1.65; color: var(--dl-ink-mute); text-wrap: pretty; }
	.text.main { padding-right: 44px; }
	.text.main p { font-size: 18px; line-height: 1.75; letter-spacing: -0.015em; color: var(--dl-ink); }
	.when { display: none; }
	mark { padding: 1px 3px; margin: 0 -1px; border-radius: 4px; background: var(--dl-accent-soft); color: var(--dl-accent); font-weight: 700; box-decoration-break: clone; }
	.text:not(.main) mark { padding: 0; margin: 0; background: none; color: inherit; font-weight: inherit; }
	.text.main .origin { margin-top: 12px; padding: 10px 14px 11px; border-radius: 10px; background: var(--dl-bg-base); font-size: 14px; line-height: 1.7; letter-spacing: -0.01em; color: var(--dl-ink-mute); }
	.origin b { display: block; font-size: 12px; line-height: 1.6; font-weight: 700; color: var(--dl-ink-dim); }
	del { color: var(--dl-ink-faint); }
	ins { color: var(--dl-accent); font-weight: 700; text-decoration: none; }
	.text .from, .text.main .from { display: flex; flex-wrap: wrap; gap: 0 12px; margin-top: 6px; font-size: 12px; line-height: 1.7; letter-spacing: 0; }
	.from a { color: var(--dl-ink-dim); text-decoration: underline; text-decoration-color: var(--dl-line-strong); text-underline-offset: 3px; }
	.from a:hover { color: var(--dl-accent); }

	.next ol { display: grid; grid-template-columns: repeat(3, 1fr); gap: 32px; margin-top: 16px; list-style: none; }
	.next li { padding-top: 12px; border-top: 3px solid var(--dl-accent); }
	.next b { display: block; font-size: 18px; font-weight: 800; letter-spacing: -0.03em; }
	.next span { display: block; margin-top: 4px; font-size: 16px; line-height: 1.65; color: var(--dl-ink-mute); }
	.basis { margin-top: 16px; }

	@media (min-width: 961px) and (max-width: 1240px) {
		.study { grid-template-columns: 200px minmax(0, 1fr); }
		.board { padding: 0 24px 96px 28px; }
		.fig.main { --w: 34px; gap: 14px; }
		.main .label small { font-size: 16px; }
		.main .label em { font-size: 13px; }
		.heads .span { display: none; }
	}
	/* 휴대폰에서는 네 분기의 그림을 한 줄에 놓고, 글은 최신 분기부터 아래로 이어 읽습니다. */
	@media (max-width: 960px) {
		.study { display: block; }
		aside { display: none; }
		.board { padding: 0 16px 72px; }
		.intro { padding: 22px 0 10px; }
		h1 { font-size: 24px; }
		.intro p { font-size: 16px; }
		.heads, .grid { grid-template-columns: repeat(calc(var(--n) + 1), minmax(0, 1fr)); }
		.heads { top: 110px; }
		.heads div, .heads .main { display: block; padding: 8px 4px 8px 0; }
		.heads button, .heads .main button { font-size: 14px; }
		.heads div:not(.other) .yearOf, .heads .span, .heads a { display: none; }
		.heads .other button { font-size: 13px; letter-spacing: -0.05em; }
		.question { padding: 30px 0 26px; }
		.area { display: block; font-size: 13px; font-weight: 700; color: var(--dl-accent); }
		h2 { font-size: 20px; text-wrap: balance; }
		.fig, .fig.main { --w: 24px; --room: 74px; flex-direction: column-reverse; align-items: flex-start; gap: 6px; height: 122px; }
		.label, .main .label, .main .label span, .label small, .main .label small, .main.f-stack .label small { padding: 0; gap: 0; font-size: 13px; }
		.label b, .main .label b { font-size: 14px; line-height: 1.35; font-weight: 800; letter-spacing: -0.04em; }
		.label small, .main .label small { gap: 4px; letter-spacing: -0.05em; }
		.main.f-stack .label small, .main .label em { display: none; }
		.f-year .bars { gap: 2px; }
		.f-year .bars i { width: 14px; border-radius: 3px 3px 0 0; }
		.f-year .ago { border-width: 1.5px; }
		.gap { margin-left: 4px; }
		.fig.f-units { height: 92px; }
		.fig.f-promise { height: 88px; }
		.dots, .main .dots { width: min(100% - 8px, 76px); height: auto; }
		.units, .main .units { width: min(100% - 8px, 84px); height: auto; margin-bottom: 8px; }
		.f-flow, .fig.main.f-flow { display: block; height: 130px; }
		.flow i { height: calc(var(--size) * 76px); }
		.promise { width: 34px; height: 34px; }
		.promise svg { width: 20px; }
		.f-promise::before { bottom: 20px; }
		.text, .text.main { grid-column: 1 / -1; padding: 14px 0 0; }
		.text.main p { font-size: 17px; }
		.text:not(.main) { display: grid; grid-template-columns: 86px 1fr; gap: 0 8px; padding-top: 10px; }
		.text:not(.main) .when { display: block; font-size: 13px; line-height: 1.8; font-weight: 700; color: var(--dl-ink-mute); }
		.text:not(.main) .from { display: none; }
		.next ol { grid-template-columns: 1fr; gap: 20px; }
	}
	@media (max-width: 340px) {
		.label b, .main .label b { font-size: 12px; letter-spacing: -0.06em; }
	}
</style>
