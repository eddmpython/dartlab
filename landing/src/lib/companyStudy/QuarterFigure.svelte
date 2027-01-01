<script lang="ts">
	// 질문별 그래프를 표시합니다. 좌표는 figures.ts에서 계산하고 여기서는 면, 선, 막대, 점, 이름을 그립니다.
	// 시간축 그래프는 모두 같은 분기 배열을 사용하므로 위아래로 같은 위치가 같은 분기입니다.
	import { draw } from './figures';
	import type { Cell, Quarter, QuarterRow } from './quarters';

	let { row, cell, axis, quarters, period, onpick }: { row: QuarterRow; cell: Cell; axis: string[]; quarters: Quarter[]; period: string; onpick: (period: string) => void } = $props();
	// 그래프에서 가리킨 분기입니다. 답이 없는 이전 분기도 값을 확인할 수 있습니다.
	let seen = $state<number>();
	const chosen = $derived(axis.indexOf(period));
	const at = $derived(seen ?? chosen);
	const figure = $derived(draw(row, cell, axis, at));
	const where = (event: MouseEvent) => {
		const box = (event.currentTarget as HTMLElement).getBoundingClientRect();
		return Math.max(0, Math.min(axis.length - 1, Math.floor(((event.clientX - box.left) / box.width) * axis.length)));
	};
	const point = (event: PointerEvent) => { if (event.pointerType === 'mouse') seen = where(event); };
	const leave = (event: PointerEvent) => { if (event.pointerType === 'mouse') seen = undefined; };
	/** 답이 있는 분기는 선택하고, 이전 분기는 값을 표시합니다. 화면을 누르는 기기에서는 다시 누르면 닫습니다. */
	const press = (event: MouseEvent) => {
		const i = where(event);
		if (quarters.some((quarter) => quarter.period === axis[i])) { seen = undefined; onpick(axis[i]); }
		else if ((event as PointerEvent).pointerType !== 'mouse') seen = seen === i ? undefined : i;
	};
</script>

<div class={['figure', row.figure, { wide: figure.wide, stacked: row.stack }]} role="img" aria-label={cell.see ?? row.see}>
	{#if figure.legend}<p class="legend">{#each figure.legend as [name, tone] (name)}<i class={tone}></i>{name}{/each}</p>{/if}
	<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
	<div class="plot" onpointermove={figure.wide ? undefined : point} onpointerleave={leave} onclick={figure.wide ? undefined : press}>
		{#if !figure.wide}
			<div class="band" style:left="{(at / axis.length) * 100}%" style:width="{100 / axis.length}%"><b>{seen === undefined || seen === chosen ? `${period.slice(5)}분기` : `${axis[at].slice(0, 4)}년 ${axis[at].slice(5)}분기`}</b></div>
		{/if}
		<svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
			{#each figure.fills as { d, tone }, i (i)}<path class={['fill', tone]} {d} />{/each}
			{#each figure.rules as y, i (i)}<path class="rule" d="M0 {y}L100 {y}" />{/each}
			{#each figure.lines as { d, tone, dash }, i (i)}<path class={['line', tone, { dash }]} {d} />{/each}
		</svg>
		{#each figure.bars as { x, y, w, h, tone, dash }, i (i)}<i class={['bar', tone, { dash }]} style:left="{x}%" style:top="{y}%" style:width="{w}%" style:height="{h}%"></i>{/each}
		{#each figure.dots as { x, y, tone, size, kind }, i (i)}
			<i class={['dot', tone, kind, { sized: size }]} style:left="{x}%" style:top="{y}%" style:--size={size}>
				{#if kind === 'kept'}<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6.5 12.5 3.7 3.7 7.3-8" /></svg>{/if}
			</i>
		{/each}
		{#each figure.labels as { x, y, text, name, more, side, tone, minor, edge }, i (i)}
			<p class={['label', side, tone, { minor, edge }]} style:left="{x}%" style:top="{y}%">{#if side === 'title'}<b>{text}</b>{#if name}<span>{name}</span>{/if}{:else}{#if name}<span>{name}</span>{/if}{#if text}<b>{text}</b>{/if}{#if more}<span>{more}</span>{/if}{/if}</p>
		{/each}
	</div>
	{#if !figure.wide}
		<div class="years">
			{#each axis as quarter, i (quarter)}
				{#if !i || quarter.endsWith('Q1')}<span style:left="{(i / axis.length) * 100}%">{quarter.slice(0, 4)}년</span>{/if}
				<i class={{ on: i === at }} style:left="{((i + 0.5) / axis.length) * 100}%">{quarter.slice(5)}</i>
			{/each}
			{#if row.plan || row.lanes}<span class="next">{Number(axis.at(-1)!.slice(5)) % 4 + 1}분기</span>{/if}
		</div>
	{/if}
</div>

<style>
	/* 강조색은 질문이 묻는 값에만 사용하고 비교하는 값은 글자색에서 만든 회색을 사용합니다. */
	.figure { --main: var(--dl-accent); --ink: color-mix(in srgb, var(--dl-ink) 62%, var(--dl-paper)); --mid: color-mix(in srgb, var(--dl-ink) 26%, var(--dl-paper)); --soft: color-mix(in srgb, var(--dl-violet) 26%, var(--dl-paper)); --paper: var(--dl-paper); padding-right: var(--names); }
	.figure.wide { padding-right: 0; }
	.main { --tone: var(--main); --word: var(--dl-accent); }
	.ink { --tone: var(--ink); --word: var(--dl-ink); }
	.mid { --tone: var(--mid); }
	.soft { --tone: var(--soft); }
	.paper { --tone: var(--paper); --word: var(--dl-paper); }
	.plot { position: relative; height: var(--h); margin-top: 20px; }
	.plot > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }

	.legend { display: flex; align-items: center; gap: 6px; margin: 8px 0 -4px; font-size: 13px; letter-spacing: -0.02em; color: var(--dl-ink-mute); }
	.legend i { width: 12px; height: 12px; border-radius: 3px; background: var(--tone); }
	.legend i:not(:first-child) { margin-left: 10px; }

	.band { position: absolute; top: -20px; bottom: 0; border-radius: 8px 8px 0 0; background: var(--dl-accent-soft); text-align: center; }
	.band b { position: absolute; top: 2px; left: 50%; translate: -50%; font-size: 12px; line-height: 16px; letter-spacing: -0.03em; white-space: nowrap; color: var(--dl-accent); }
	/* 분기 숫자 아래에 연도를 표시합니다. */
	.years { position: relative; height: 42px; border-top: 1px solid var(--dl-line-strong); font-size: 13px; line-height: 18px; color: var(--dl-ink-dim); }
	.years span { position: absolute; top: 0; white-space: nowrap; padding: 22px 0 0 6px; border-left: 1px solid var(--dl-line-strong); }
	.years i { position: absolute; top: 3px; translate: -50%; font-size: 12px; font-style: normal; }
	.years .on { font-weight: 700; color: var(--dl-accent); }
	.years .next { left: 100%; padding-top: 3px; }

	.fill { fill: var(--tone); }
	.area .fill.ink { --tone: var(--dl-violet); }
	.area .fill.mid { --tone: color-mix(in srgb, var(--dl-ink) 20%, var(--dl-paper)); }
	.area .fill.soft { --tone: color-mix(in srgb, var(--dl-ink) 11%, var(--dl-paper)); }
	/* 면을 채운 그래프는 색이 달라 보이지 않게 선택한 분기의 양쪽 경계만 표시합니다. */
	.area .band { z-index: 1; background: none; border: solid var(--dl-paper); border-width: 0 2px; border-radius: 0; }
	.area .band b { padding: 0 8px; border-radius: 8px 8px 0 0; background: var(--dl-accent-soft); }
	.line { fill: none; stroke: var(--tone); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
	.line.ink, .line.paper { stroke-width: 2; }
	.line.dash { stroke-dasharray: 1 7; }
	.rule { stroke: var(--dl-ink-dim); stroke-width: 1; vector-effect: non-scaling-stroke; }
	:is(.climb, .waterfall) .line { stroke-width: 1; }

	.bar { position: absolute; min-height: 1px; border-radius: 3px; background: var(--tone); }
	.bar.dash { border: 1.5px dashed var(--tone); background: none; }

	.dot { position: absolute; display: grid; place-items: center; width: 11px; height: 11px; border: 2px solid var(--dl-paper); border-radius: 50%; background: var(--tone); translate: -50% -50%; }
	/* 손익이 작아도 채운 원과 빈 원을 구분할 수 있게 최소 크기를 확보합니다. */
	.dot.sized { width: max(9px, calc(var(--size) * var(--circle))); height: auto; aspect-ratio: 1; border: 0; }
	.dot.loss { border: 2px solid var(--dl-ink); background: var(--dl-paper); }
	.dot.said { width: 4px; height: 22px; border: 0; border-radius: 2px; }
	.dot.kept, .dot.plan { width: 24px; height: 24px; }
	.dot.plan { border: 2px dashed var(--tone); background: var(--dl-paper); }
	.dot svg { width: 100%; fill: none; stroke: var(--dl-mkt-card); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }

	.label { --word: var(--dl-ink-mute); --dx: 0; --dy: -50%; position: absolute; translate: var(--dx) var(--dy); z-index: 2; margin: 0; font-size: 13px; line-height: 1.25; letter-spacing: -0.03em; white-space: nowrap; color: var(--word); pointer-events: none; }
	.label.main { --word: var(--dl-accent); }
	.label.ink { --word: var(--dl-ink); }
	.label.paper { --word: var(--dl-paper); }
	.label b { font-weight: 700; font-variant-numeric: tabular-nums; }
	.label:not(.paper) { text-shadow: 0 0 2px var(--dl-paper), 0 0 2px var(--dl-paper), 0 0 4px var(--dl-paper); }
	.up { --dx: -50%; --dy: calc(-100% - 4px); }
	.down { --dx: -50%; --dy: 4px; text-align: center; }
	.middle { --dx: -50%; }
	/* 첫 분기의 값은 그래프의 왼쪽 끝에 맞추고, 내려가는 선과 겹치지 않게 간격을 확보합니다. */
	.label.edge { --dx: 0; }
	.gap .edge.down { --dy: 10px; }
	.stacked .edge { --word: var(--dl-accent); }
	/* 새로 발행한 금액은 막대의 값과 구분합니다. */
	.middle b { padding: 1px 6px; border: 1px solid var(--dl-line-strong); border-radius: 9px; background: var(--dl-paper); }
	.area .middle b { padding: 0; border: 0; background: none; }
	.start { --dy: 5px; }
	.start span, .down span { display: block; font-size: 12px; }
	.base { --dy: calc(-100% - 1px); font-size: 11px; }
	.base b { font-weight: 500; color: var(--dl-ink-dim); }
	.right { padding-left: 7px; }
	.end { width: calc(var(--names) - 10px); margin-left: 10px; white-space: normal; }
	.end b { display: block; font-size: 15px; font-weight: 800; white-space: nowrap; }
	.end span { display: block; color: var(--dl-ink-mute); }
	.end b + span { font-size: 12px; }
	.title { font-size: 14px; color: var(--dl-ink); }
	.title span { margin-left: 8px; color: var(--dl-accent); font-weight: 700; }
	.waterfall .label { width: 14%; text-align: center; white-space: normal; }
	.waterfall .label b { font-size: 14px; font-weight: 800; }
	.waterfall .label span { font-size: 13px; line-height: 1.3; }

	@media (max-width: 720px) {
		.band b { font-size: 11px; letter-spacing: -0.05em; }
		.label { font-size: 12px; }
		.minor { display: none; }
		.middle b { padding: 1px 4px; }
		.end:not(:has(b)) { margin-left: 15px; }
		.end b { font-size: 13.5px; letter-spacing: -0.05em; }
		.title { font-size: 14px; }
		.dot.kept, .dot.plan { width: 20px; height: 20px; }
		.waterfall .label b { font-size: 13px; }
	}
</style>
