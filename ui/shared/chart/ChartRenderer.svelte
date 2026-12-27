<script lang="ts">
  import type { ComponentProps } from 'svelte';

  // 차트별 입력은 각 컴포넌트가 소유한다. 종류와 자료 형태가 다른 조합을 차단한다.
  type Chart<K extends string, P extends { spec: object }> = P['spec'] & { chartType: K; vizType?: 'chart' };
  type Spec =
    | { vizType: 'diagram'; diagramType: 'mermaid'; chartType?: never; title?: string; source: string }
    | Chart<'combo' | 'bar' | 'line', ComponentProps<typeof import('./TrendChart.svelte').default>>
    | Chart<'radar' | 'six-act-radar', ComponentProps<typeof import('./RadarChart.svelte').default>>
    | Chart<'waterfall', ComponentProps<typeof import('./WaterfallChart.svelte').default>>
    | Chart<'heatmap', ComponentProps<typeof import('./HeatmapChart.svelte').default>>
    | Chart<'sparkline' | 'hover-spark', ComponentProps<typeof import('./SparklineChart.svelte').default>>
    | Chart<'pie', ComponentProps<typeof import('./PieChart.svelte').default>>
    | Chart<'kpi-ribbon', ComponentProps<typeof import('./KpiRibbonChart.svelte').default>>
    | Chart<'peer-matrix', ComponentProps<typeof import('./PeerMatrixTable.svelte').default>>
    | Chart<'evidence-coverage', ComponentProps<typeof import('./EvidenceCoverage.svelte').default>>
    | Chart<'income-trend-matrix', ComponentProps<typeof import('./IncomeTrendMatrixChart.svelte').default>>
    | Chart<'balance-structure-trend', ComponentProps<typeof import('./BalanceStructureTrendChart.svelte').default>>
    | Chart<'cashflow-signed-matrix', ComponentProps<typeof import('./CashflowSignedMatrixChart.svelte').default>>
    | Chart<'price-chart', ComponentProps<typeof import('./PriceChart.svelte').default>>;

  interface Props {
    spec: Spec | null;
    class?: string;
    onPointClick?: (ref: object) => void;
  }
  let { spec, class: className = '', onPointClick }: Props = $props();
  const kind = $derived(spec?.chartType ?? spec?.vizType ?? 'unknown');
</script>

{#if spec}
  <div class="dl-chart-container chart-{kind} {className}">
    {#if spec.vizType === 'diagram' && spec.diagramType === 'mermaid'}
      {const source = $derived(spec.source)}
      <div class="mermaid-block">
        {#if spec.title}
          <div class="mermaid-title">{spec.title}</div>
        {/if}
        <pre class="mermaid-source">{source}</pre>
        <button class="mermaid-copy" onclick={() => navigator.clipboard.writeText(source)} title="복사">
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="5" y="5" width="8" height="8" rx="1.5"/><path d="M3 11V3h8"/></svg>
        </button>
      </div>
    {:else if spec.chartType === 'combo' || spec.chartType === 'bar' || spec.chartType === 'line'}
      {#await import('./TrendChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: TrendChart }}
        <TrendChart {spec} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'radar' || spec.chartType === 'six-act-radar'}
      {#await import('./RadarChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: RadarChart }}
        <RadarChart {spec} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'waterfall'}
      {#await import('./WaterfallChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: WaterfallChart }}
        <WaterfallChart {spec} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'heatmap'}
      {#await import('./HeatmapChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: HeatmapChart }}
        <HeatmapChart {spec} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'sparkline' || spec.chartType === 'hover-spark'}
      {#await import('./SparklineChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: SparklineChart }}
        <SparklineChart {spec} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'pie'}
      {#await import('./PieChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: PieChart }}
        <PieChart {spec} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'kpi-ribbon'}
      {#await import('./KpiRibbonChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: KpiRibbonChart }}
        <KpiRibbonChart {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'peer-matrix'}
      {#await import('./PeerMatrixTable.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: PeerMatrixTable }}
        <PeerMatrixTable {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'evidence-coverage'}
      {#await import('./EvidenceCoverage.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: EvidenceCoverage }}
        <EvidenceCoverage {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'income-trend-matrix'}
      {#await import('./IncomeTrendMatrixChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: IncomeTrendMatrixChart }}
        <IncomeTrendMatrixChart {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'balance-structure-trend'}
      {#await import('./BalanceStructureTrendChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: BalanceStructureTrendChart }}
        <BalanceStructureTrendChart {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'cashflow-signed-matrix'}
      {#await import('./CashflowSignedMatrixChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: CashflowSignedMatrixChart }}
        <CashflowSignedMatrixChart {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else if spec.chartType === 'price-chart'}
      {#await import('./PriceChart.svelte')}
        <p class="chart-loading">차트 준비 중</p>
      {:then { default: PriceChart }}
        <PriceChart {spec} {onPointClick} />
      {:catch}
        <p class="chart-unsupported">차트를 표시할 수 없습니다.</p>
      {/await}
    {:else}
      <p class="chart-unsupported">지원하지 않는 차트 타입: {kind}</p>
    {/if}
  </div>
{/if}

<style>
  .dl-chart-container {
    width: 100%;
    min-height: 200px;
    margin: 8px 0;
  }
  .chart-sparkline {
    min-height: 0;
  }
  .chart-unsupported {
    font-size: 12px;
    color: #888;
  }
  .chart-loading {
    min-height: 180px;
    display: grid;
    place-items: center;
    font-size: 12px;
    color: #888;
    border: 1px dashed rgba(148, 163, 184, 0.25);
    border-radius: 6px;
  }
  .mermaid-block {
    position: relative;
  }
  .mermaid-title {
    font-size: 12px;
    font-weight: 500;
    color: #ccc;
    margin-bottom: 4px;
  }
  .mermaid-source {
    font-size: 11px;
    padding: 12px;
    background: #1e1e1e;
    border: 1px solid #333;
    border-radius: 6px;
    overflow-x: auto;
    line-height: 1.5;
    color: #d4d4d4;
  }
  .mermaid-copy {
    position: absolute;
    top: 8px;
    right: 8px;
    padding: 4px;
    border-radius: 4px;
    background: transparent;
    border: none;
    color: #888;
    cursor: pointer;
    opacity: 0;
    transition: opacity 0.15s;
  }
  .mermaid-block:hover .mermaid-copy {
    opacity: 1;
  }
  .mermaid-copy:hover {
    background: #333;
  }
</style>
