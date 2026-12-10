<script lang="ts">
	// 5년 숫자 막대 그래프 · 해마다 매출(연한 색)과 영업이익(진한 색) 막대 2개와 값. 넓은 화면은 값을 막대 위에,
	// 휴대폰 폭은 막대를 낮추고 값을 연도 아래에 적는다. 적자 영업이익은 기준선 아래로 그린다.
	interface Point {
		year: string;
		[key: string]: string | number | null;
	}

	let { data, unit = '억원' }: { data: Point[]; unit?: string } = $props();

	/** 1억 단위 값 → '4.96조', '8,787억'. */
	function short(v: number): string {
		if (Math.abs(v) >= 10000) return `${(v / 10000).toFixed(2)}조`;
		return `${Math.round(v).toLocaleString('ko-KR')}억`;
	}

	const rows = $derived(
		data.map((d) => ({ year: String(d.year), sales: (d['매출액'] as number | null) ?? null, op: (d['영업이익'] as number | null) ?? null }))
	);
	const values = $derived(rows.flatMap((r) => [r.sales, r.op]).filter((v): v is number => v != null));
	const maxV = $derived(Math.max(0, ...values));
	const minV = $derived(Math.min(0, ...values));

	interface Geom {
		w: number;
		h: number;
		top: number;
		bw: number;
		fs: number;
		under: boolean;
	}

	function layout(g: Geom) {
		const span = (maxV * (g.under ? 1 : 1.12) - minV * 1.15) || 1;
		const hi = maxV * (g.under ? 1 : 1.12);
		const y = (v: number) => g.top + ((hi - v) / span) * g.h;
		const base = y(0);
		const gw = (g.w - 20) / Math.max(rows.length, 1);
		const bars = rows.map((r, i) => {
			const x = 20 + gw * i + gw / 2;
			const bar = (v: number | null, bx: number) =>
				v == null ? null : { x: bx, y: v >= 0 ? y(v) : base, h: Math.max(Math.abs(y(v) - base), 1), top: y(Math.max(v, 0)), bottom: y(Math.min(v, 0)) };
			return { x, year: r.year, sales: r.sales, op: r.op, s: bar(r.sales, x - g.bw - 3), o: bar(r.op, x + 3) };
		});
		// 넓은 그림은 적자 막대 아래에 값을 적으므로, 적자가 있는 해에는 연도 글자를 그만큼 내려 겹치지 않게 한다.
		const bottom = g.top + g.h + (!g.under && minV < 0 ? 20 : 0);
		return { bars, base, bottom, height: bottom + (g.under ? 62 : 30) };
	}

	const wide = $derived(layout({ w: 620, h: 230, top: 24, bw: 34, fs: 12.5, under: false }));
	const narrow = $derived(layout({ w: 340, h: 150, top: 8, bw: 22, fs: 12, under: true }));
</script>

<div class="yearBars">
	<div class="legend">
		<span><i class="sw sales"></i>매출</span>
		<span><i class="sw op"></i>영업이익</span>
		<span class="unit">{unit}</span>
	</div>
	<svg class="wide" viewBox="0 0 620 {wide.height}" role="img" aria-label="연도별 매출과 영업이익">
		{#each wide.bars as b (b.year)}
			{#if b.s}<rect class="sales" x={b.s.x} y={b.s.y} width="34" height={b.s.h} rx="5" />{/if}
			{#if b.o}<rect class="op" x={b.o.x} y={b.o.y} width="34" height={b.o.h} rx="5" />{/if}
			{#if b.s && b.sales != null}<text class="vS" x={b.x - 20} y={b.s.top - 8} text-anchor="middle">{short(b.sales)}</text>{/if}
			{#if b.o && b.op != null}
				<text class="vO" x={b.x + 20} y={b.op >= 0 ? b.o.top - 8 : b.o.bottom + 16} text-anchor="middle">{short(b.op)}</text>
			{/if}
			<text class="yr" x={b.x} y={wide.bottom + 22} text-anchor="middle">{b.year}</text>
		{/each}
		<line class="axis" x1="10" x2="610" y1={wide.base} y2={wide.base} />
	</svg>
	<svg class="narrow" viewBox="0 0 340 {narrow.height}" role="img" aria-label="연도별 매출과 영업이익">
		{#each narrow.bars as b (b.year)}
			{#if b.s}<rect class="sales" x={b.s.x} y={b.s.y} width="22" height={b.s.h} rx="4" />{/if}
			{#if b.o}<rect class="op" x={b.o.x} y={b.o.y} width="22" height={b.o.h} rx="4" />{/if}
			<text class="yr" x={b.x} y={narrow.bottom + 18} text-anchor="middle">{b.year}</text>
			{#if b.sales != null}<text class="vS" x={b.x} y={narrow.bottom + 37} text-anchor="middle">{short(b.sales)}</text>{/if}
			{#if b.op != null}<text class="vO" x={b.x} y={narrow.bottom + 55} text-anchor="middle">{short(b.op)}</text>{/if}
		{/each}
		<line class="axis" x1="6" x2="334" y1={narrow.base} y2={narrow.base} />
	</svg>
</div>

<style>
	.legend {
		display: flex;
		align-items: center;
		gap: 16px;
		margin-bottom: 6px;
		font-size: 13px;
		color: var(--dl-ink-mute);
	}
	.sw {
		display: inline-block;
		width: 12px;
		height: 12px;
		border-radius: 3px;
		margin-right: 6px;
		vertical-align: -1px;
	}
	.unit {
		margin-left: auto;
		color: var(--dl-ink-dim);
	}
	svg {
		display: block;
		width: 100%;
		margin: 0 auto;
		font-family: inherit;
		font-variant-numeric: tabular-nums;
	}
	.wide {
		max-width: 620px;
	}
	.narrow {
		display: none;
	}
	.sales,
	.sw.sales {
		fill: color-mix(in srgb, var(--dl-accent) 30%, #fff);
		background: color-mix(in srgb, var(--dl-accent) 30%, #fff);
	}
	.op,
	.sw.op {
		fill: var(--dl-accent);
		background: var(--dl-accent);
	}
	text {
		font-size: 12.5px;
	}
	.narrow text {
		font-size: 12px;
	}
	.vS {
		font-weight: 700;
		fill: var(--dl-ink-mute);
	}
	.vO {
		font-weight: 700;
		fill: var(--dl-red-deep);
	}
	.yr {
		fill: var(--dl-ink-dim);
		font-size: 13px;
	}
	.axis {
		stroke: var(--dl-mkt-border);
	}
	@media (max-width: 760px) {
		.wide {
			display: none;
		}
		.narrow {
			display: block;
		}
	}
</style>
