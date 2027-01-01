<script lang="ts">
	// 점 하나가 매출 100원 중 1원인 비교 그래프입니다. 0원 세로선 오른쪽은 남은 금액, 왼쪽은 나간 금액입니다.
	import { dotSizes, eok, one, span, type Group } from './wonStory';

	let { groups, play = false }: { groups: Group[]; play?: boolean } = $props();
	const R = 0.375;
</script>

<div class={['rows', { play }]} style:--own={span(groups).left}>
	{#each groups as group, g (group.name)}
		<h3 class={{ peer: g > 0 }}>{group.name}</h3>
		{#each group.rows as row, r (row.name)}
			{const sizes = $derived(dotSizes(row.value))}
			{const out = $derived(row.value < 0)}
			{const ring = $derived(row.mark === 'due' || row.mark === 'lost')}
			<div class={['row', row.mark, { out, peer: g > 0 }]} style:--n={sizes.length}>
				<span class="name">{row.name}</span>
				<svg viewBox="0 0 {Math.max(sizes.length, 1)} 1" aria-hidden="true">
					{#each sizes as size, i (i)}
						{const x = $derived(out ? sizes.length - i - 0.5 : i + 0.5)}
						{const radius = $derived(ring ? Math.max(R * size - 0.045, 0.03) : R * size)}
						<g style:--at="{r * 420 + i * 20}ms">
							<circle cx={x} cy="0.5" r={radius} />
							{#if row.mark === 'lost' && size > 0.3}
								<path d="M{x - radius * 0.707} {0.5 + radius * 0.707}L{x + radius * 0.707} {0.5 - radius * 0.707}" />
							{/if}
						</g>
					{/each}
				</svg>
				<b>{one(row.value)}원</b>
				<small>{eok(row.amount)}</small>
			</div>
		{/each}
	{/each}
</div>

<style>
	.rows {
		position: relative;
		padding: var(--p) 0;
		font-variant-numeric: tabular-nums;
	}
	/* 종이의 모눈 점이 눈금입니다. 화면 양쪽 끝까지 이어지고 그래프의 점과 같은 간격입니다. */
	.rows::before,
	.rows::after {
		content: '';
		position: absolute;
		top: 0;
		bottom: 0;
		width: 100vw;
		background: radial-gradient(circle, var(--dl-grid-dot) 1.1px, transparent 1.5px) 0 0 / var(--p) var(--p);
	}
	.rows::before { right: 100%; background-position: right top; }
	.rows::after { left: 0; }
	h3,
	.row { position: relative; z-index: 1; height: max(var(--p), 28px); }
	h3 {
		display: flex;
		align-items: center;
		width: max-content;
		margin: 0 0 0 calc(var(--p) * var(--left) + 1px);
		padding: 0 8px 0 13px;
		background: var(--dl-paper);
		font-size: 18px;
		font-weight: 800;
		letter-spacing: -0.02em;
	}
	.row + h3 { margin-top: var(--p); }
	.peer { color: var(--dl-ink-mute); --mark: color-mix(in srgb, var(--dl-ink-mute) 68%, var(--dl-paper)); --solid: var(--dl-ink-mute); }
	.row {
		--mark: var(--dl-accent);
		--solid: var(--dl-ink);
		display: grid;
		grid-template-columns: calc(var(--p) * var(--left)) repeat(3, max-content);
		align-items: center;
	}
	.row.peer { --mark: color-mix(in srgb, var(--dl-ink-mute) 68%, var(--dl-paper)); --solid: var(--dl-ink-mute); }
	svg { display: block; grid-area: 1 / 2; width: calc(var(--p) * var(--n)); height: var(--p); overflow: visible; }
	circle { fill: var(--mark); }
	.cash circle { fill: var(--solid); }
	.due circle,
	.lost circle { fill: var(--dl-paper); }
	.due circle,
	.lost circle,
	path { stroke: var(--mark); stroke-width: 2.3px; vector-effect: non-scaling-stroke; }
	.name,
	b,
	small { background: var(--dl-paper); white-space: nowrap; }
	.name {
		grid-area: 1 / 1;
		justify-self: end;
		padding: 2px 15px 2px 6px;
		font-size: 15px;
		font-weight: 600;
		letter-spacing: -0.02em;
	}
	b { grid-area: 1 / 3; padding-left: 10px; font-size: 26px; line-height: 1; font-weight: 800; letter-spacing: -0.035em; font-variant-numeric: proportional-nums; }
	small { grid-area: 1 / 4; padding: 3px 4px 0 10px; font-size: 14px; color: var(--dl-ink-dim); }
	/* 나간 금액은 0원 선 왼쪽에 점을 배치하고 금액과 이름을 오른쪽에 표시합니다. */
	.out svg { grid-area: 1 / 1; justify-self: end; }
	.out b { grid-area: 1 / 2; padding-left: 14px; }
	.out .name { grid-area: 1 / 3; justify-self: start; padding: 3px 0 0 12px; }
	/* 0원 세로선 */
	.row::before,
	h3::before {
		content: '';
		position: absolute;
		z-index: 2;
		top: 0;
		bottom: 0;
		width: 1.5px;
		left: calc(var(--p) * var(--left) - 0.75px);
		background: var(--dl-ink);
	}
	h3::before { left: -1.75px; }
	.row + h3::before { top: calc(var(--p) * -1); }

	@media (max-width: 960px) {
		.rows { padding: 0; }
		.rows::before,
		.rows::after { display: none; }
		h3 { height: auto; margin: 0 0 10px; padding: 0; background: none; font-size: 16px; }
		h3::before { display: none; }
		.row + h3 { margin-top: 22px; }
		.row {
			grid-template-columns: minmax(0, 1fr) max-content max-content;
			column-gap: 8px;
			grid-template-rows: auto calc(var(--p) + 6px);
			height: auto;
			margin-bottom: 9px;
			row-gap: 2px;
		}
		.name,
		.out .name { grid-area: 1 / 1; justify-self: start; padding: 0; background: none; font-size: 14px; }
		small { grid-area: 1 / 2; padding: 0; background: none; font-size: 12px; }
		b,
		.out b { grid-area: 1 / 3; padding: 0; background: none; font-size: 18px; }
		svg,
		.out svg { grid-area: 2 / 1 / 3 / 4; justify-self: start; margin-left: calc(var(--p) * var(--own)); }
		.out svg { margin-left: calc(var(--p) * (var(--own) - var(--n))); }
		.due circle,
		.lost circle,
		path { stroke-width: 1.5px; }
		.row::before { top: auto; left: calc(var(--p) * var(--own) - 0.75px); height: calc(var(--p) + 6px); }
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
		.play g {
			transform-box: fill-box;
			transform-origin: center;
			animation: drop 0.36s var(--dl-spring) var(--at) backwards;
		}
		@keyframes drop { from { transform: scale(0); } }
	}
</style>
