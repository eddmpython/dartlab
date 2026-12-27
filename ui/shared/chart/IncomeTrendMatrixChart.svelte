<script lang="ts">
  import type { Snippet } from 'svelte';
  import type { Extent, FinancialPoint, FinancialSeries, FinancialSpec, Observation } from './financialMatrix';

  type IncomeSeries = FinancialSeries & { type?: 'bar' | 'line'; axis?: 'amount' | 'margin' };
  type Props = {
    spec: FinancialSpec<IncomeSeries, { secondaryY?: string[] }>;
    onPointClick?: (point: FinancialPoint) => void;
  };

  let { spec, onPointClick }: Props = $props();

  const W = 760;
  const H = 280;
  const M = { top: 18, right: 56, bottom: 28, left: 56 };
  const plotW = W - M.left - M.right;
  const plotH = H - M.top - M.bottom;

  function isFinite(v: unknown): v is number {
    return typeof v === 'number' && Number.isFinite(v);
  }

  function categories() { return spec?.categories ?? []; }
  function series() { return spec?.series ?? []; }
  function isMargin(s: IncomeSeries) { return s.axis === 'margin'; }

  function amountSeries() { return series().filter((s) => !isMargin(s)); }
  function marginSeries() { return series().filter(isMargin); }

  function extentOf(slist: IncomeSeries[]): Extent {
    const vals = slist.flatMap((s) => (s.data ?? []).filter(isFinite));
    if (!vals.length) return [0, 1];
    const min = Math.min(0, ...vals);
    const max = Math.max(0, ...vals);
    const pad = (max - min || Math.max(Math.abs(max), 1)) * 0.12;
    return [min - pad, max + pad];
  }

  function x(i: number, n: number) {
    if (n <= 1) return M.left + plotW / 2;
    return M.left + (i / (n - 1)) * plotW;
  }
  function y(v: number, [min, max]: Extent) {
    return M.top + plotH - ((v - min) / (max - min || 1)) * plotH;
  }

  function path(s: IncomeSeries, ext: Extent) {
    const cats = categories();
    return (s.data ?? [])
      .map((v, i) => {
        if (!isFinite(v)) return '';
        const cmd = i === 0 || !isFinite(s.data[i - 1]) ? 'M' : 'L';
        return `${cmd}${x(i, cats.length).toFixed(1)},${y(v, ext).toFixed(1)}`;
      })
      .filter(Boolean)
      .join(' ');
  }

  function barAttrs(s: IncomeSeries, ext: Extent, i: number, n: number) {
    const v = s.data?.[i];
    if (!isFinite(v)) return null;
    const cx = x(i, n);
    const w = Math.max(8, plotW / Math.max(n, 1) * 0.55);
    const yTop = y(Math.max(v, 0), ext);
    const yBot = y(Math.min(v, 0), ext);
    return { x: cx - w / 2, y: yTop, w, h: Math.max(1, yBot - yTop) };
  }

  function handlePoint(s: IncomeSeries, i: number, v: Observation, event?: KeyboardEvent) {
    if (event) {
      if (event.key !== 'Enter' && event.key !== ' ') return;
      event.preventDefault();
      if (event.repeat) return;
    }
    if (typeof onPointClick !== 'function' || !isFinite(v)) return;
    onPointClick({
      period: categories()[i],
      value: v,
      name: s.name,
      pointRef: (s.pointRefs ?? [])[i] ?? null
    });
  }
</script>

{#snippet point(s: IncomeSeries, i: number, v: number, mark: Snippet)}
  {#if typeof onPointClick === 'function'}
    <g role="button" tabindex="0" aria-label={`${categories()[i]} ${s.name} ${v}${s.unit || ''}`}
      onclick={() => handlePoint(s, i, v)} onkeydown={(e) => handlePoint(s, i, v, e)}>
      {@render mark()}
    </g>
  {:else}
    {@render mark()}
  {/if}
{/snippet}

{#if series().length && categories().length}
  {const amtExt = $derived(extentOf(amountSeries()))}
  {const mrgExt = $derived(extentOf(marginSeries()))}
  <figure class="income-trend">
    {#if spec.title}<figcaption>{spec.title}</figcaption>{/if}
    <svg viewBox={`0 0 ${W} ${H}`} role={onPointClick ? 'group' : 'img'} aria-label={spec.title}
      style:--period-size={`${plotW / categories().length / 4}px`}>
      {#each amountSeries() as s}
        {#if s.type === 'bar'}
          {#each (s.data ?? []) as v, i}
            {const a = $derived(barAttrs(s, amtExt, i, categories().length))}
            {#if a && isFinite(v)}
              {#snippet bar()}
                <rect x={a.x} y={a.y} width={a.w} height={a.h} fill={s.color || '#60a5fa'} fill-opacity="0.85" />
              {/snippet}
              {@render point(s, i, v, bar)}
            {/if}
          {/each}
        {:else}
          <path d={path(s, amtExt)} stroke={s.color || '#60a5fa'} stroke-width="2" fill="none" />
          {#each (s.data ?? []) as v, i}
            {#if isFinite(v)}
              {#snippet dot()}
                <circle cx={x(i, categories().length)} cy={y(v, amtExt)} r="3" fill={s.color || '#60a5fa'} />
              {/snippet}
              {@render point(s, i, v, dot)}
            {/if}
          {/each}
        {/if}
      {/each}
      {#each marginSeries() as s}
        <path d={path(s, mrgExt)} stroke={s.color || '#fb923c'} stroke-width="1.4"
          stroke-dasharray="3 3" fill="none" />
        {#each (s.data ?? []) as v, i}
          {#if isFinite(v)}
            {#snippet dot()}
              <circle cx={x(i, categories().length)} cy={y(v, mrgExt)} r="2.5" fill={s.color || '#fb923c'} />
            {/snippet}
            {@render point(s, i, v, dot)}
          {/if}
        {/each}
      {/each}
      {#each categories() as cat, i}
        <text x={x(i, categories().length)} y={H - 8} fill="#94a3b8" font-size="11"
          text-anchor="middle">{cat}</text>
      {/each}
    </svg>
    <ul class="legend">
      {#each series() as s}
        <li>
          <i style={`background: ${s.color || '#60a5fa'};`}></i>
          {s.name}{#if s.unit}<small>({s.unit})</small>{/if}
        </li>
      {/each}
    </ul>
  </figure>
{/if}

<style>
  .income-trend {
    container-type: inline-size;
    margin: 0;
    border: 1px solid #1e2433;
    border-radius: 7px;
    background: rgba(8, 13, 23, 0.96);
    padding: 11px 14px;
  }
  figcaption {
    color: #f8fafc;
    font-size: 13px;
    font-weight: 700;
    margin-bottom: 6px;
  }
  svg { width: 100%; height: auto; }
  @container (max-width: 520px) {
    text { font-size: clamp(10px, var(--period-size), 22px); }
  }
  .legend {
    list-style: none;
    margin: 6px 0 0;
    padding: 0;
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    font-size: 11px;
    color: #94a3b8;
  }
  .legend li { display: flex; align-items: center; gap: 5px; }
  .legend i { display: inline-block; width: 9px; height: 9px; border-radius: 2px; }
  .legend small { color: #64748b; font-size: 10px; }
  g[role="button"] { cursor: pointer; }
  rect:hover, circle:hover { fill-opacity: 1; r: 4; }
</style>
