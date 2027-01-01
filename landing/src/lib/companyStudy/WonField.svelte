<script lang="ts">
	// 매출 100원을 점 100개로 표시합니다. 해외 매출을 왼쪽 끝부터 채워 두 회사의 너비를 바로 비교합니다.
	import { one, type Field } from './wonStory';

	let { fields }: { fields: Field[] } = $props();

	/** 세로 5개씩 왼쪽부터 채웁니다. 경계에 있는 점은 비율만큼 위아래로 구분합니다. */
	function cells(field: Field) {
		const parts = [...field.abroad.map((part, level) => ({ ...part, level })), { ...field.home, level: -1 }];
		const out: { key: string; x: number; y: number; from: number; to: number; level: number }[] = [];
		let start = 0;
		for (const { name, value, level } of parts) {
			const end = Math.min(start + value, 100);
			for (let i = Math.floor(start + 1e-6); i < end - 1e-6 && i < 100; i++) {
				const from = Math.max(start, i) - i;
				const to = Math.min(end, i + 1) - i;
				if (to - from > 0.02) out.push({ key: name + i, x: Math.floor(i / 5) + 0.5, y: (i % 5) + 0.5, from, to, level });
			}
			start = end;
		}
		return out;
	}
	const abroadOf = (field: Field) => 100 - field.home.value;
	const R = 0.375;
	const segment = (x: number, y: number, from: number, to: number) => {
		// 원을 가로선으로 자른 모양입니다. 위치 0은 원의 위쪽 끝, 1은 아래쪽 끝입니다.
		const at = (t: number) => ({ dy: (t * 2 - 1) * R, dx: Math.sqrt(Math.max(0, R * R - ((t * 2 - 1) * R) ** 2)) });
		const a = at(from);
		const b = at(to);
		return `M${x - a.dx} ${y + a.dy}L${x + a.dx} ${y + a.dy}A${R} ${R} 0 0 1 ${x + b.dx} ${y + b.dy}L${x - b.dx} ${y + b.dy}A${R} ${R} 0 0 1 ${x - a.dx} ${y + a.dy}Z`;
	};
</script>

{#each fields as field, f (field.name)}
	<div class={['field', { peer: f > 0 }]}>
		<h3>{field.name}</h3>
		<div class="heads">
			<span><b>해외 {one(abroadOf(field))}원</b></span>
			<span style:--at={abroadOf(field) / 5}>{field.home.name} {one(field.home.value)}원</span>
		</div>
		<div class="body">
			<svg viewBox="0 0 20 5" aria-hidden="true">
				{#each cells(field) as cell (cell.key)}
					{#if cell.to - cell.from > 0.98}
						<circle cx={cell.x} cy={cell.y} r={R} class="l{cell.level}" />
					{:else}
						<path d={segment(cell.x, cell.y, cell.from, cell.to)} class="l{cell.level}" />
					{/if}
				{/each}
			</svg>
			{#if field.abroad.length > 1}
				<ul>
					{#each field.abroad as part, level (part.name)}
						<li><i class="l{level}"></i>{part.name} {one(part.value)}원</li>
					{/each}
				</ul>
			{/if}
		</div>
		{#if field.note}<p>{field.note}</p>{/if}
	</div>
{/each}

<style>
	.field {
		--q: var(--p);
		--tone: var(--dl-accent);
		position: relative;
		margin-left: calc(var(--p) * var(--left));
		font-variant-numeric: tabular-nums;
	}
	.field + .field { padding-top: var(--p); }
	.peer { --tone: var(--dl-ink-mute); color: var(--dl-ink-mute); }
	.field::before { content: ''; position: absolute; left: -0.75px; top: 0; bottom: 0; width: 1.5px; background: var(--dl-ink); }
	h3 { margin: 0; padding-left: 14px; font-size: 18px; line-height: var(--p); font-weight: 800; letter-spacing: -0.02em; }
	.heads { position: relative; height: 30px; font-size: 15px; font-weight: 600; white-space: nowrap; }
	.heads span { position: absolute; top: 2px; left: calc(var(--q) * var(--at, 0)); padding-left: 5px; }
	.heads span:first-child { padding-left: 14px; }
	.heads b { font-weight: 800; }
	.heads span + span { color: var(--dl-ink-dim); }
	.body { display: flex; align-items: center; gap: 20px; }
	svg { display: block; flex: none; width: calc(var(--q) * 20); height: calc(var(--q) * 5); }
	ul { margin: 0; padding: 0; list-style: none; }
	li { display: flex; align-items: center; gap: 9px; height: var(--q); font-size: 15px; font-weight: 600; white-space: nowrap; }
	i { width: 11px; height: 11px; border-radius: 50%; background: currentColor; }
	p { margin: 10px 0 0 14px; font-size: 13px; line-height: 1.6; color: var(--dl-ink-dim); }
	.l0 { fill: var(--tone); color: var(--tone); }
	.l1 { --c: color-mix(in srgb, var(--tone) 72%, var(--dl-paper)); fill: var(--c); color: var(--c); }
	.l2 { --c: color-mix(in srgb, var(--tone) 50%, var(--dl-paper)); fill: var(--c); color: var(--c); }
	.l3 { --c: color-mix(in srgb, var(--tone) 34%, var(--dl-paper)); fill: var(--c); color: var(--c); }
	.l4 { --c: color-mix(in srgb, var(--tone) 22%, var(--dl-paper)); fill: var(--c); color: var(--c); }
	.l-1 { fill: var(--dl-line); }
	@media (max-width: 960px) {
		.field { --q: calc((100vw - 32px) / 20); margin-left: 0; }
		.field + .field { padding-top: 24px; }
		.field::before { display: none; }
		h3 { padding: 0; font-size: 16px; line-height: 1.5; }
		.heads { height: 26px; font-size: 14px; }
		.heads span:first-child { padding-left: 1px; }
		.heads span { padding-left: 3px; }
		.body { display: block; }
		ul { display: flex; flex-wrap: wrap; gap: 2px 14px; margin-top: 8px; }
		li { height: 22px; gap: 6px; font-size: 13px; }
		i { width: 9px; height: 9px; }
		p { margin-left: 0; }
	}
</style>
