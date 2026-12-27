<script lang="ts">
  /**
   * radar ChartSpec → SVG 7축 레이더 차트.
   * d3-scale 없이 순수 삼각함수로 극좌표 계산.
   */
  import { COLORS } from './colors.js';

  interface RadarSpec {
    title?: string;
    categories?: string[];
    series?: { name?: string; data: (number | null)[]; color?: string }[];
    options?: { maxValue?: number };
  }

  let { spec }: { spec: RadarSpec } = $props();

  const SIZE = 300;
  const CX = SIZE / 2;
  const CY = SIZE / 2;
  const R = 110;
  const LEVELS = 5;

  let series = $derived(spec?.series || []);
  let categories = $derived(spec?.categories || []);
  let maxVal = $derived(spec?.options?.maxValue || 5);
  let n = $derived(categories.length || 1);

  function angle(i: number): number {
    return (Math.PI * 2 * i) / n - Math.PI / 2;
  }

  function pt(i: number, val: number): [number, number] {
    const a = angle(i);
    const r = (val / maxVal) * R;
    return [CX + r * Math.cos(a), CY + r * Math.sin(a)];
  }

  function polygonPoints(data: (number | null)[]): string {
    return data.map((v, i) => pt(i, v ?? 0).join(',')).join(' ');
  }

  function levelPoints(level: number): string {
    const r = (level / LEVELS) * R;
    return Array.from({ length: n }, (_, i) => {
      const a = angle(i);
      return `${CX + r * Math.cos(a)},${CY + r * Math.sin(a)}`;
    }).join(' ');
  }

  function labelPos(i: number): [number, number] {
    const a = angle(i);
    const pad = 18;
    return [CX + (R + pad) * Math.cos(a), CY + (R + pad) * Math.sin(a)];
  }

  // ── 호버 ──
  let hoverAxis = $state(-1);
</script>

<div class="w-full">
  {#if spec?.title}
    <h4 class="text-sm font-medium text-zinc-300 mb-2">{spec.title}</h4>
  {/if}
  <svg viewBox="0 0 {SIZE} {SIZE}" class="w-full h-auto max-w-[320px] mx-auto">
    <!-- Grid levels -->
    {#each Array.from({ length: LEVELS }, (_, i) => i + 1) as level}
      <polygon points={levelPoints(level)} fill="none" stroke="#2a2e3a" stroke-width="1" />
    {/each}

    <!-- Axis lines -->
    {#each categories as _, i}
      <line x1={CX} y1={CY} x2={pt(i, maxVal)[0]} y2={pt(i, maxVal)[1]} stroke="#2a2e3a" stroke-width="1" />
    {/each}

    <!-- Data polygons -->
    {#each series as s, si}
      <polygon pointer-events="none" points={polygonPoints(s.data)} fill={s.color || COLORS[si]} fill-opacity="0.2"
        stroke={s.color || COLORS[si]} stroke-width="2" />
      {#each s.data as v, i}
        {const p = $derived(pt(i, v ?? 0))}
        <circle
          role="img" aria-label="{s.name || ''} {categories[i]} {v ?? '-'}"
          cx={p[0]} cy={p[1]}
          r={hoverAxis === i ? 6 : 3.5}
          fill={s.color || COLORS[si]}
          stroke="#1a1e2a"
          stroke-width="1.5"
          class="transition-all duration-150 cursor-pointer"
          onmouseenter={() => { hoverAxis = i; }}
          onmouseleave={() => { hoverAxis = -1; }}
        />
      {/each}
    {/each}

    <!-- Hover axis highlight -->
    {#if hoverAxis >= 0}
      <line pointer-events="none" x1={CX} y1={CY} x2={pt(hoverAxis, maxVal)[0]} y2={pt(hoverAxis, maxVal)[1]} stroke="#6b7280" stroke-width="1.5" opacity="0.4" />
    {/if}

    <!-- Labels -->
    {#each categories as cat, i}
      {const lp = $derived(labelPos(i))}
      <text
        x={lp[0]} y={lp[1]}
        text-anchor="middle"
        dominant-baseline="central"
        fill={hoverAxis === i ? '#e5e7eb' : '#9ca3af'}
        font-size="11"
        font-weight={hoverAxis === i ? '600' : '400'}
      >{cat}{#if hoverAxis === i && series[0]?.data[i] != null}: {series[0].data[i]}{/if}</text>
    {/each}
  </svg>
</div>
