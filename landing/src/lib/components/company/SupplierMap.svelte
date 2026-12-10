<script lang="ts">
	// 기업 페이지의 작은 산업지도 · 공급사 5곳(알약)에서 이 회사(원)로 화살표를 긋는다. 공급사를 누르면 기업 페이지가 있는
	// 회사는 그 페이지로, 없는 회사는 산업지도에서 그 회사를 연다. 넓은 화면과 휴대폰 폭은 배치만 다른 그림 2개다.
	import { base } from '$app/paths';

	interface Supplier {
		code: string;
		name: string;
		hasPage: boolean;
	}

	let { code, name, suppliers }: { code: string; name: string; suppliers: Supplier[] } = $props();

	interface Geom {
		w: number;
		h: number;
		cx: number;
		cy: number;
		r: number;
		pos: [number, number][];
		ph: number;
		fs: number;
		sw: number;
		maxW: number;
	}

	const WIDE: Geom = { w: 560, h: 230, cx: 410, cy: 115, r: 46, pos: [[80, 40], [230, 34], [72, 115], [92, 190], [240, 196]], ph: 32, fs: 13.5, sw: 1.6, maxW: 136 };
	const NARROW: Geom = { w: 340, h: 246, cx: 262, cy: 122, r: 44, pos: [[60, 34], [166, 28], [56, 122], [64, 210], [168, 216]], ph: 30, fs: 13, sw: 1.5, maxW: 104 };

	/** 글자 폭 어림 · 한글은 글자 크기만큼, 영문·숫자는 그 0.62배. */
	function textWidth(text: string, fs: number): number {
		let w = 0;
		for (const ch of text) w += /[ㄱ-힝]/.test(ch) ? fs : fs * 0.62;
		return w;
	}

	/** 알약에 들어가도록 이름을 줄인다. */
	function fit(text: string, fs: number, room: number): string {
		if (textWidth(text, fs) <= room) return text;
		let out = '';
		for (const ch of text) {
			if (textWidth(out + ch + '…', fs) > room) break;
			out += ch;
		}
		return `${out}…`;
	}

	function layout(g: Geom) {
		const pills = suppliers.slice(0, g.pos.length).map((s, i) => {
			const [x, y] = g.pos[i];
			const label = fit(s.name, g.fs, g.maxW - 22);
			const pw = Math.max(72, Math.min(g.maxW, textWidth(label, g.fs) + 24));
			// 알약 가장자리에서 출발해 원 둘레 바로 앞에서 끝나는 살짝 휜 화살표.
			const dx = g.cx - x;
			const dy = g.cy - y;
			const d = Math.hypot(dx, dy) || 1;
			const ux = dx / d;
			const uy = dy / d;
			const t = Math.min(pw / 2 / Math.max(Math.abs(ux), 1e-6), g.ph / 2 / Math.max(Math.abs(uy), 1e-6));
			const sx = x + ux * t;
			const sy = y + uy * t;
			const ex = g.cx - ux * (g.r + 6 + g.sw);
			const ey = g.cy - uy * (g.r + 6 + g.sw);
			const qx = (sx + ex) / 2 - uy * d * 0.08;
			const qy = (sy + ey) / 2 + ux * d * 0.08;
			return {
				...s,
				x,
				y,
				pw,
				label,
				href: s.hasPage ? `${base}/company/${encodeURIComponent(s.code)}` : `${base}/map?focus=${encodeURIComponent(s.code)}`,
				path: `M${sx.toFixed(0)} ${sy.toFixed(0)} Q ${qx.toFixed(0)} ${qy.toFixed(0)} ${ex.toFixed(0)} ${ey.toFixed(0)}`
			};
		});
		const centerFs = Math.min(g.r * 0.4, (g.r * 2 - 14) / Math.max(textWidth(name, 1), 1));
		return { pills, centerFs };
	}

	const wide = $derived(layout(WIDE));
	const narrow = $derived(layout(NARROW));
</script>

{#snippet map(g: Geom, view: ReturnType<typeof layout>, id: string, cls: string)}
	<svg class={cls} viewBox="0 0 {g.w} {g.h}" role="img" aria-label="{name}의 공급사">
		<defs>
			<marker {id} viewBox="0 0 10 10" refX="8" refY="5" markerWidth={3.2 + g.sw} markerHeight={3.2 + g.sw} orient="auto">
				<path class="head" d="M0 0 10 5 0 10z" />
			</marker>
		</defs>
		{#each view.pills as p (p.code)}
			<path class="edge" d={p.path} stroke-width={g.sw} marker-end="url(#{id})" />
		{/each}
		{#each view.pills as p (p.code)}
			<a href={p.href} class="pill">
				<title>{p.name}</title>
				<rect x={p.x - p.pw / 2} y={p.y - g.ph / 2} width={p.pw} height={g.ph} rx={g.ph / 2} stroke-width={g.sw} />
				<text x={p.x} y={p.y + g.fs * 0.36} text-anchor="middle" font-size={g.fs}>{p.label}</text>
			</a>
		{/each}
		<circle class="center" cx={g.cx} cy={g.cy} r={g.r} stroke-width={g.sw + 0.6} />
		<text class="centerName" x={g.cx} y={g.cy + view.centerFs * 0.36} text-anchor="middle" font-size={view.centerFs}>{name}</text>
	</svg>
{/snippet}

<div class="supplierMap">
	{@render map(WIDE, wide, `sm-${code}-w`, 'wide')}
	{@render map(NARROW, narrow, `sm-${code}-n`, 'narrow')}
</div>

<style>
	svg {
		display: block;
		width: 100%;
		font-family: inherit;
	}
	.narrow {
		display: none;
	}
	.edge {
		fill: none;
		stroke: var(--dl-ink);
		stroke-linecap: round;
		opacity: 0.85;
	}
	.head {
		fill: var(--dl-ink);
	}
	.pill rect {
		fill: #fff;
		stroke: var(--dl-ink);
		transition: stroke 0.15s ease;
	}
	.pill text {
		font-weight: 700;
		fill: var(--dl-ink);
	}
	.pill:hover rect,
	.pill:focus-visible rect {
		stroke: var(--dl-accent);
		fill: var(--dl-accent-soft);
	}
	.center {
		fill: var(--dl-accent);
		stroke: var(--dl-ink);
	}
	.centerName {
		font-weight: 800;
		fill: #fff;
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
