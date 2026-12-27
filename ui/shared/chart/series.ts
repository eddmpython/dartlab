/** ChartSpec의 두 시계열 표현을 정규화하고 공시 결측값을 보존한다. */
type Values = (number | null)[];
type Trend = 'up' | 'down' | 'neutral';
interface Metric {
  field: string;
  values: Values;
  latest: number | null;
  trend: Trend;
}
interface Group {
  category: string;
  metrics: Metric[];
}
export interface SparklineSpec {
  title?: string;
  series?: (Group | { name: string; data: Values })[];
}

// hover-spark는 그룹 대신 한 계정의 시계열을 보낸다.
export function sparkGroups(spec: SparklineSpec): Group[] {
  return (spec.series ?? []).map((row): Group => {
    if ('metrics' in row) return row;
    const values = row.data;
    const latest = values.findLast((v) => v != null) ?? null;
    return { category: '', metrics: [{ field: row.name, values, latest, trend: 'neutral' }] };
  });
}

type Amount = number | string | null;
interface Change {
  topic?: string;
  label?: string;
  changeRate?: Amount;
  value?: Amount;
  intensity?: string;
}
export interface HeatmapSpec {
  title?: string;
  categories?: string[];
  series?: { name: string; data: Amount[] | Change[] }[];
  options?: { colorScale?: { high?: string; medium?: string; low?: string } };
}

function numberOrMissing(value: Amount | undefined): number | null {
  const n = typeof value === 'string' && value.trim() ? Number(value) : value;
  return typeof n === 'number' && Number.isFinite(n) ? n : null;
}

export function heatmapData(spec: HeatmapSpec) {
  const raw = spec.series ?? [];
  if (!raw[0]) return { rows: [], cols: [], matrix: [] };

  const first = raw[0];
  const firstData = first.data || [];

  // Format A: 객체 배열 (diff heatmap)
  if (firstData.length && firstData.every((v): v is Change => v !== null && typeof v === 'object')) {
    const items = firstData;
    const cols = items.map((d) => d.topic || d.label || '');
    const vals = items.map((d) => numberOrMissing(d.changeRate ?? d.value));
    return {
      rows: [first.name || '변화율'],
      cols,
      matrix: [vals],
      intensities: items.map((d) => d.intensity),
    };
  }

  // Format B: 일반 matrix
  const cols = spec?.categories || [];
  const rows = raw.map((s) => s.name);
  const matrix = raw.map((s) => (s.data || []).map((v) =>
    typeof v === 'object' && v ? numberOrMissing(v.changeRate ?? v.value) : numberOrMissing(v)
  ));
  return { rows, cols, matrix };
}
