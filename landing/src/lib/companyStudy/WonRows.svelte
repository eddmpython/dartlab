<script lang="ts">
	// 점 하나가 매출 100원 중 1원인 비교 그래프입니다. 이름은 왼쪽, 금액은 오른쪽에 고정하고 점만 0원 선의 양쪽에 배치합니다.
	import { dotSizes, eok, one, span, type Group } from './wonStory';

	let { groups, play = false }: { groups: Group[]; play?: boolean } = $props();
	const R = 0.375;
	const left = $derived(span(groups).left);
</script>

<div class={['rows', { play }]} style:--left={left}>
	{#each groups as group, g (group.name)}
		<h3 class={{ peer: g > 0 }}><span>{group.name}</span><small>0원</small></h3>
		{#each group.rows as row, r (row.name)}
			{const sizes = $derived(dotSizes(row.value))}
			{const out = $derived(row.value < 0)}
			<div class={['row', row.mark, { peer: g > 0 }]} style:--n={sizes.length} style:--from={out ? left - sizes.length : left}>
				<span class="name">{row.name}</span>
				<svg viewBox="0 0 {Math.max(sizes.length, 1)} 1" aria-hidden="true">
					{#each sizes as size, i (i)}
						<circle cx={out ? sizes.length - i - 0.5 : i + 0.5} cy="0.5" r={row.mark === 'due' ? Math.max(R * size - 0.045, 0.03) : R * size} style:--at="{r * 420 + i * 20}ms" />
					{/each}
				</svg>
				<small>{eok(row.amount)}</small>
				<b>{one(row.value)}원</b>
			</div>
		{/each}
	{/each}
</div>

<style>
	.rows {
		--h: max(var(--p), 32px);
		--name: 186px;
		position: relative;
		padding: var(--h) 0;
	}
	/* 종이의 모눈 점이 눈금입니다. 화면 양쪽 끝까지 이어지고 그래프의 점과 같은 간격입니다. */
	.rows::before,
	.rows::after {
		content: '';
		position: absolute;
		top: 0;
		bottom: 0;
		width: 100vw;
		background: radial-gradient(circle, var(--dl-grid-dot) 1.1px, transparent 1.5px) var(--name) 0 / var(--p) var(--h);
	}
	.rows::before { right: 100%; background-position: right calc(var(--name) * -1) top 0; }
	.rows::after { left: 0; }
	h3,
	.row { position: relative; z-index: 1; height: var(--h); }
	h3 { display: flex; align-items: center; margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -0.02em; }
	h3 span,
	.name { width: max-content; padding-right: 8px; background: var(--dl-paper); }
	h3 small {
		position: absolute;
		bottom: 0;
		left: calc(var(--name) + var(--p) * var(--left));
		padding: 0 5px;
		transform: translateX(-50%);
		font-size: 12px;
		line-height: 18px;
		font-weight: 600;
		letter-spacing: 0;
	}
	.row + h3 { margin-top: var(--h); }
	.row {
		--mark: var(--dl-accent);
		--solid: var(--dl-ink);
		display: grid;
		grid-template-columns: var(--name) minmax(0, 1fr) auto 92px;
		align-items: center;
	}
	.peer { color: var(--dl-ink-mute); }
	.row.peer { --mark: color-mix(in srgb, var(--dl-ink-mute) 68%, var(--dl-paper)); --solid: var(--dl-ink-mute); }
	.name { font-size: 16px; font-weight: 600; letter-spacing: -0.03em; white-space: nowrap; }
	svg { display: block; width: calc(var(--p) * var(--n)); height: var(--h); margin-left: calc(var(--p) * var(--from)); overflow: visible; }
	circle { fill: var(--mark); }
	.cash circle { fill: var(--solid); }
	.due circle { fill: var(--dl-paper); stroke: var(--mark); stroke-width: 2.3px; vector-effect: non-scaling-stroke; }
	b,
	small { align-self: stretch; display: flex; align-items: center; justify-content: flex-end; background: var(--dl-paper); white-space: nowrap; }
	b { font-size: 24px; font-weight: 800; letter-spacing: -0.035em; }
	small { padding-left: 12px; font-size: 14px; color: var(--dl-ink-dim); font-variant-numeric: tabular-nums; }
	/* 0원 세로선 */
	.row::before {
		content: '';
		position: absolute;
		top: 0;
		bottom: 0;
		left: calc(var(--name) + var(--p) * var(--left) - 0.75px);
		width: 1.5px;
		background: var(--dl-ink);
	}

	@media (max-width: 960px) {
		.rows { --h: calc(var(--p) + 6px); --name: 0px; padding: 18px 0 0; }
		.rows::before,
		.rows::after { display: none; }
		h3 { height: auto; margin: 0 0 10px; font-size: 16px; }
		h3 small { display: none; }
		.row + h3 { margin-top: 22px; }
		.row { grid-template-columns: minmax(0, 1fr) auto auto; gap: 1px 8px; height: auto; margin-bottom: 8px; }
		.name { font-size: 14px; letter-spacing: -0.02em; }
		svg { grid-area: 2 / 1 / 3 / 4; }
		b,
		small { background: none; }
		b { font-size: 18px; line-height: 22px; }
		small { font-size: 12px; line-height: 22px; }
		.due circle { stroke-width: 1.5px; }
		.row::before { top: auto; height: var(--h); }
		.row::after {
			content: '';
			position: absolute;
			z-index: -1;
			bottom: 3px;
			left: -16px;
			right: -16px;
			height: var(--p);
			background: radial-gradient(circle, var(--dl-grid-dot) 0.7px, transparent 1px) 16px 0 / var(--p) var(--p);
		}
	}

	@media (prefers-reduced-motion: no-preference) {
		.play circle {
			transform-box: fill-box;
			transform-origin: center;
			animation: drop 0.36s var(--dl-spring) var(--at) backwards;
		}
		@keyframes drop { from { transform: scale(0); } }
	}
</style>
