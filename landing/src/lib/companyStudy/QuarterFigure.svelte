<script lang="ts">
	// 질문별 그래프를 표시합니다. 좌표는 figures.ts에서 계산하고 여기서는 면, 선, 막대, 점, 이름을 그립니다.
	// 시간축 그래프는 모두 같은 분기 배열을 사용하므로 위아래로 같은 위치가 같은 분기입니다.
	import { draw } from './figures';
	import { quarterName, type Cell, type Quarter, type QuarterRow } from './quarters';

	// chosen은 보고 있는 분기, from은 비교하는 분기의 순서입니다. seen은 그래프에서 가리킨 분기이며 그 분기의 값을 표시합니다.
	let { row, cell, axis, quarters, at: chosen, from, when, onpick }: { row: QuarterRow; cell: Cell; axis: string[]; quarters: Quarter[]; at: number; from?: number; when?: string; onpick: (period: string) => void } = $props();
	let seen = $state<number>();
	const at = $derived(seen ?? chosen);
	const figure = $derived(draw(row, cell, axis, at, from));
	const bands = $derived(figure.wide || row.lanes ? [] : [...new Set([from ?? at, at])]);
	const name = (i: number) => {
		if (i === from) return when === '1년 전' ? when : quarterName(axis[i], row.key?.sum);
		return (i === chosen ? '' : `${axis[i].slice(0, 4)}년 `) + quarterName(axis[i], row.key?.sum);
	};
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

<div class={['figure', row.figure, { wide: figure.wide, flat: figure.flat }]} style:--lanes={row.lanes?.length} role="img" aria-label={cell.see ?? row.see ?? cell.answer}>
	{#if figure.legend}<p class="legend">{#each figure.legend as [name, tone] (name)}{#if tone}<i class={tone}></i>{/if}{name}{/each}</p>{/if}
	<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
	<div class="plot" onpointermove={bands.length ? point : undefined} onpointerleave={leave} onclick={bands.length ? press : undefined}>
		{#each bands as i (i === at)}
			<div class={['band', { past: i !== at, near: bands.length > 1 && Math.abs(bands[0] - bands[1]) < 3 }]} style:left="{(i / axis.length) * 100}%" style:width="{100 / axis.length}%"><b>{name(i)}</b></div>
		{/each}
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
		{#each figure.labels as { x, y, text, name, side, tone, minor, lean, on }, i (i)}
			<p class={['label', side, tone, lean && `lean-${lean}`, on && `on-${on}`, { minor }]} style:left="{x}%" style:top="{y}%">{#if side === 'title'}<b>{text}</b><span>{name}</span>{:else}{#if name}<span>{name}</span>{/if}{#if text}<b>{text}</b>{/if}{/if}</p>
		{/each}
	</div>
	{#if !figure.wide}
		<p class="years">{#each axis as quarter, i (quarter)}{#if !i || quarter.endsWith('Q1')}<span style:left="{(i / axis.length) * 100}%">{quarter.slice(0, 4)}년</span>{/if}{/each}</p>
	{/if}
</div>

<style>
	p { margin: 0; }
	/* 강조색은 질문이 묻는 값에만 사용하고 비교하는 값은 글자색에서 만든 회색을 사용합니다. */
	.figure { --h: 300px; --names: 150px; --circle: 54px; --value: 16px; --name: 14px; --main: var(--dl-accent); --ink: color-mix(in srgb, var(--dl-ink) 58%, var(--page)); --mid: color-mix(in srgb, var(--dl-ink) 20%, var(--page)); --soft: color-mix(in srgb, var(--dl-violet) 22%, var(--page)); padding: 26px var(--names) 0 0; font-size: var(--name); letter-spacing: -0.02em; }
	/* 분기 이름을 표시하지 않는 그래프는 위쪽 여백을 생략합니다. */
	.figure:is(.wide, .lane) { padding-top: 0; }
	.figure.wide { padding-right: 0; }
	.lane { --h: calc(var(--lanes) * 100px); }
	.flat { --h: 120px; }
	.main { --tone: var(--main); --word: var(--dl-accent); }
	.ink { --tone: var(--ink); --word: var(--dl-ink); }
	.mid { --tone: var(--mid); }
	.soft { --tone: var(--soft); }
	.paper { --tone: var(--page); }
	.plot { position: relative; height: var(--h); }
	.plot > svg { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible; }

	/* 이름은 분기 이름과 겹치지 않게 그래프의 첫 줄에 표시합니다. */
	.legend { display: flex; align-items: center; gap: 6px; margin: -26px 0 30px; line-height: 20px; color: var(--dl-ink-mute); }
	.legend i { width: 12px; height: 12px; border-radius: 3px; background: var(--tone); }
	.legend i:not(:first-child) { margin-left: 12px; }

	/* 보고 있는 분기는 연한 강조색, 비교하는 분기는 연한 회색 바탕으로 구분합니다. */
	.band { position: absolute; top: -26px; bottom: 0; border-radius: 8px 8px 0 0; background: var(--dl-accent-soft); }
	.band b { position: absolute; top: 3px; left: 50%; translate: -50%; line-height: 20px; white-space: nowrap; color: var(--dl-accent); }
	.band.past { background: color-mix(in srgb, var(--dl-ink) 7%, transparent); }
	.band.past b { color: var(--dl-ink-mute); }
	.years { position: relative; height: 26px; border-top: 1px solid var(--dl-line-strong); color: var(--dl-ink-dim); }
	.years span { position: absolute; top: 0; padding: 5px 0 0 7px; border-left: 1px solid var(--dl-line-strong); line-height: 20px; white-space: nowrap; }

	.fill { fill: var(--tone); }
	/* 넓은 면은 연한 색을 사용하고 숫자는 진한 글자로 표시합니다. 답에 포함되는 항목은 같은 색의 명도로, 나머지 항목은 회색으로 구분합니다. */
	.area :is(.fill.main, .on-main) { --tone: color-mix(in srgb, var(--dl-accent) 48%, var(--page)); }
	.area :is(.fill.ink, .on-ink) { --tone: color-mix(in srgb, var(--dl-accent) 28%, var(--page)); }
	.area :is(.fill.mid, .on-mid) { --tone: color-mix(in srgb, var(--dl-accent) 13%, var(--page)); }
	.area :is(.fill.soft, .on-soft) { --tone: color-mix(in srgb, var(--dl-ink) 18%, var(--page)); }
	/* 면을 채운 그래프는 색이 달라 보이지 않게 분기의 양쪽 경계만 표시합니다. */
	.area .band { z-index: 1; background: none; border: solid var(--page); border-width: 0 2px; border-radius: 0; }
	.area .band b { padding: 0 8px; border-radius: 8px 8px 0 0; background: var(--dl-accent-soft); }
	.area .band.past b { background: color-mix(in srgb, var(--dl-ink) 7%, transparent); }
	.line { fill: none; stroke: var(--tone); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
	.line.ink, .line.paper { stroke-width: 2; }
	.duel .line { stroke-width: 3; }
	.line.dash { stroke-dasharray: 1 7; }
	.rule { stroke: var(--dl-line-strong); stroke-width: 1; vector-effect: non-scaling-stroke; }
	:is(.climb, .waterfall) .line { stroke-width: 1; }

	.bar { position: absolute; min-height: 1px; border-radius: 3px; background: var(--tone); }
	.bar.dash { border: 1.5px dashed var(--tone); background: none; }

	.dot { position: absolute; display: grid; place-items: center; width: 13px; height: 13px; border: 2px solid var(--page); border-radius: 50%; background: var(--tone); translate: -50% -50%; }
	/* 손익이 작아도 채운 원과 빈 원을 구분할 수 있게 최소 크기를 확보합니다. */
	.dot.sized { width: max(9px, calc(var(--size) * var(--circle))); height: auto; aspect-ratio: 1; border: 0; }
	.dot.loss { border: 2px solid var(--dl-ink-mute); background: var(--page); }
	.dot.said { width: 4px; height: 22px; border: 0; border-radius: 2px; }
	.dot.kept, .dot.plan { width: 26px; height: 26px; }
	.dot.plan { border: 2px dashed var(--tone); background: var(--page); }
	.dot svg { width: 100%; fill: none; stroke: var(--dl-mkt-card); stroke-width: 3; stroke-linecap: round; stroke-linejoin: round; }

	.label { --word: var(--dl-ink-mute); --dx: 0; --dy: -50%; position: absolute; translate: var(--dx) var(--dy); z-index: 2; line-height: 1.3; letter-spacing: -0.03em; white-space: nowrap; color: var(--word); text-shadow: 0 0 2px var(--page), 0 0 2px var(--page), 0 0 4px var(--page); pointer-events: none; }
	.label.main { --word: var(--dl-accent); }
	.label.ink { --word: var(--dl-ink); }
	.label b { font-size: var(--value); font-weight: 700; font-variant-numeric: tabular-nums; }
	.up { --dx: -50%; --dy: calc(-100% - 4px); }
	.down { --dx: -50%; --dy: 4px; text-align: center; }
	.middle { --dx: -50%; }
	/* 새로 발행한 금액은 막대의 값과 구분합니다. */
	.middle b { padding: 2px 7px; border: 1px solid var(--dl-line-strong); border-radius: 10px; font-size: var(--name); }
	.area .middle { --word: var(--dl-ink); text-shadow: none; }
	.area .middle b { padding: 0 2px; border: 0; border-radius: 0; background: var(--tone); font-size: var(--value); }
	.start { --dy: 6px; }
	.start span, .down span { display: block; }
	:is(.start, .base, .lane .minor) b { font-size: var(--name); font-weight: 500; }
	.base { --dy: calc(-100% - 2px); }
	.end { width: calc(var(--names) - 14px); margin-left: 14px; white-space: normal; }
	.end b { display: block; font-weight: 800; white-space: nowrap; }
	.end span { display: block; color: var(--dl-ink-mute); }
	.title { color: var(--dl-ink); }
	.title span { margin-left: 8px; color: var(--dl-accent); font-weight: 700; }
	.waterfall .label { width: 14%; text-align: center; white-space: normal; }
	.figure:not(.area, .climb) .lean-left { --dx: calc(-100% + 10px); }
	.figure:not(.area, .climb) .lean-right { --dx: -10px; }

	/* 분기의 폭이 숫자보다 좁은 화면에서는 모든 그래프의 이웃한 숫자를 반대 방향으로 정렬합니다. */
	@media (max-width: 900px) {
		.figure .lean-left { --dx: calc(-100% + 11px); }
		.figure .lean-right { --dx: -11px; }
	}
	/* 휴대폰에서는 글자와 그래프를 줄이고 약속의 날짜를 생략합니다. */
	@media (max-width: 720px) {
		.lane { --h: calc(var(--lanes) * 76px); }
		.flat { --h: 100px; }
		.figure { padding-top: 24px; --h: 230px; --names: 92px; --circle: 24px; --value: 14px; --name: 13px; }
		.band { top: -24px; }
		.near b { left: 0; translate: 0; }
		.near.past b { left: auto; right: 0; }
		.area .near b { padding: 0 2px; }
		/* 분기의 폭이 숫자보다 좁으므로 경계를 생략합니다. */
		.area .band { border: 0; }
		.end { width: calc(var(--names) - 10px); margin-left: 10px; }
		.end b { letter-spacing: -0.05em; }
		.fill .end:not(:has(b)) { margin-left: 16px; }
		.fill .middle b { padding: 0; border: 0; font-size: 12px; letter-spacing: -0.05em; }
		.minor { display: none; }
		.dot.kept, .dot.plan { width: 20px; height: 20px; }
		.waterfall .label { overflow-wrap: normal; font-size: 12px; letter-spacing: -0.06em; }
		.waterfall .label b { white-space: nowrap; }
		.waterfall .label:not(:has(b)) { --dy: -12px; }
	}
</style>
