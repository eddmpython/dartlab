<script lang="ts">
	// 첫 화면에서 회사의 상태를 판단하는 다섯 수치를 한 줄에 하나씩 표시합니다. 한 회사는 값, 변화, 분기별 막대를, 두 회사는 수치마다 막대 두 개를 표시합니다.
	// 강조색은 보고 있는 분기나 회사이고 진한 회색은 비교하는 분기나 회사입니다. 빈 막대는 마이너스입니다.
	import { change, type Gauge } from './opening';
	import { amount, quarterName, type Span } from './quarters';

	let { companies, axis, from, at, when }: { companies: { code: string; name: string; gauges: Gauge[] }[]; axis: string[] } & Span = $props();
	const all = $derived(companies.map(({ gauges }) => gauges));
	/** 값마다 막대의 시작 위치와 길이입니다. 음수는 기준선의 반대쪽에 표시하고, 금액이 없는 분기는 비웁니다. */
	const bars = (values: (number | null)[]) => {
		const [low, high] = [Math.min(0, ...values.map(Number)), Math.max(0, ...values.map(Number))];
		const place = (value: number) => ((value - low) / (high - low || 1)) * 100;
		return { zero: place(0), list: values.map((value) => value != null && { start: Math.min(place(0), place(value)), size: Math.abs(place(value) - place(0)) }) };
	};
	const show = (gauge: Gauge, value: number | null) => (value == null ? '공시 없음' : (gauge.text?.(value) ?? amount(value, gauge)));
	/** 증감이나 상태입니다. 나빠졌거나 부족한 수치는 주의 색으로 표시합니다. */
	const note = ({ values, state }: Gauge): [text: string, good: boolean] => {
		const [now, before] = [values[at], values[from]];
		if (now == null) return ['', true];
		return state?.(now) ?? (before == null ? ['', true] : [change(now, before), now >= before]);
	};
	/** 연도는 1분기 위치에 표시합니다. 첫 분기는 다음 연도와 겹치지 않을 때만, 마지막 두 분기는 그래프를 벗어나므로 표시하지 않습니다. */
	const named = (i: number) => (axis[i].endsWith('Q1') ? i < axis.length - 2 : !i && !axis.slice(1, 3).some((quarter) => quarter.endsWith('Q1')));
	const long = $derived(all[0].map((_, k) => Math.max(...all.map((list) => Math.abs(list[k].values[at] ?? 0)))));
</script>

{#if companies.length > 1}
	<div class="firms">
		<p class="names">{#each companies as { code, name }, i (code)}<span><i class={{ now: !i }}></i>{name}</span>{/each}{#if all.some((list) => list.some(({ values }) => values[at]! < 0))}<span class="empty"><i class="minus"></i>마이너스</span>{/if}</p>
		{#each all[0] as gauge, k (gauge.name)}
			<h3>{gauge.name}</h3>
			<div>
				{#each all as list, i (i)}
					{const value = $derived(list[k].values[at] ?? 0)}
					{const state = $derived(gauge.state?.(value))}
					<p><i class={{ now: !i, minus: value < 0 }} style:--size={Math.abs(value) / long[k]}></i><b>{show(gauge, value)}</b>{#if state}<span class={{ bad: !state[1] }}>{state[0]}</span>{/if}</p>
				{/each}
			</div>
		{/each}
	</div>
{:else}
	<div class="one">
		<p class="names"><span><i class="was"></i>{when}</span><span><i class="now"></i>{quarterName(axis[at])}</span></p>
		{#each all[0] as gauge (gauge.name)}
			{const { zero, list } = $derived(bars(gauge.values))}
			{const [text, good] = $derived(note(gauge))}
			<section>
				<h3>{gauge.name}</h3>
				<b>{show(gauge, gauge.values[at])}</b>
				<span class={{ bad: !good }}>{text}</span>
				<div class="bars" aria-hidden="true">
					{#each list as bar, i (i)}{#if bar}<i class={{ now: i === at, was: i === from }} style:left="{((i + 0.16) / axis.length) * 100}%" style:width="{68 / axis.length}%" style:bottom="{bar.start}%" style:height="{bar.size}%"></i>{/if}{/each}
					<s style:bottom="{zero}%"></s>
				</div>
			</section>
		{/each}
		<p class="years" aria-hidden="true">{#each axis as quarter, i (quarter)}{#if named(i)}<span style:left="{(i / axis.length) * 100}%">{quarter.slice(0, 4)}</span>{/if}{/each}</p>
	</div>
{/if}

<style>
	p, h3 { margin: 0; }
	div { --light: color-mix(in srgb, var(--dl-ink) 14%, var(--page)); --dark: color-mix(in srgb, var(--dl-ink) 46%, var(--page)); }
	h3 { font-size: 18px; line-height: 1.5; font-weight: 500; letter-spacing: -0.03em; }
	b { font-size: 22px; line-height: 1.4; font-weight: 800; letter-spacing: -0.04em; font-variant-numeric: tabular-nums; white-space: nowrap; }
	span { font-size: 16px; letter-spacing: -0.03em; font-variant-numeric: tabular-nums; white-space: nowrap; color: var(--dl-ink-mute); }
	.bad { font-weight: 700; color: var(--dl-warn); }

	/* 이름, 값, 변화, 막대를 열마다 똑같이 맞춰 위에서 아래로 읽습니다. */
	section { display: grid; grid-template-columns: 252px 176px minmax(0, 1fr) 220px; align-items: center; column-gap: 16px; }
	section { min-height: 68px; border-top: 1px solid var(--dl-line); }
	.bars { position: relative; height: 40px; }
	.bars i { position: absolute; min-height: 2px; border-radius: 2px; background: var(--light); }
	.bars .was { background: var(--dark); }
	.bars .now { background: var(--dl-accent); }
	s { position: absolute; left: 0; right: 0; height: 1px; background: var(--dl-line-strong); }
	.years { position: relative; width: 220px; height: 20px; margin-left: auto; }
	.years span { position: absolute; top: -8px; font-size: 14px; line-height: 20px; color: var(--dl-ink-dim); }

	/* 막대의 색이 나타내는 분기나 회사의 이름입니다. */
	.names { display: flex; justify-content: flex-end; gap: 16px; padding-bottom: 10px; }
	.names span { font-size: 14px; }
	.names i { display: inline-block; width: 10px; height: 10px; margin-right: 6px; border-radius: 3px; background: var(--dark); }
	.names .now { background: var(--dl-accent); }

	/* 두 회사의 막대는 같은 위치에서 시작하고 값은 막대의 끝에 표시합니다. */
	.firms { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 560px); }
	.firms > :is(h3, div) { padding: 16px 0; border-top: 1px solid var(--dl-line); }
	.firms .names { grid-column: 2; justify-content: flex-start; gap: 20px; }
	.firms .names span { font-size: 16px; font-weight: 700; color: var(--dl-ink); }
	.firms .names .empty { font-size: 14px; font-weight: 400; color: var(--dl-ink-mute); }
	.firms .now { background: var(--dl-accent); }
	.firms div p { display: flex; align-items: center; gap: 12px; height: 32px; }
	.firms div i { flex: none; width: max(3px, calc(var(--size) * 260px)); height: 16px; border-radius: 3px; background: var(--dark); }
	.firms .minus { border: 2px solid var(--dark); background: none; }
	.firms .minus.now { border-color: var(--dl-accent); background: none; }

	/* 좁은 화면에서는 이름 아래에 값과 변화를, 오른쪽에 막대를 표시합니다. */
	@media (max-width: 720px) {
		h3 { font-size: 16px; }
		b { font-size: 20px; }
		span { font-size: 15px; }
		section { grid-template: 'name name bars' auto 'value change bars' auto / auto minmax(0, 1fr) 124px; column-gap: 8px; padding: 11px 0 10px; }
		h3 { grid-area: name; }
		section b { grid-area: value; }
		section span { grid-area: change; }
		.bars { grid-area: bars; }
		.years { width: 124px; }
		.years span { font-size: 12px; }
		.firms { display: block; }
		.firms > h3 { padding: 14px 0 2px; }
		.firms > div { padding: 0 0 12px; border: 0; }
		.firms div p { gap: 8px; height: 28px; }
		.firms div i { width: max(3px, calc(var(--size) * 140px)); height: 14px; }
	}
</style>
