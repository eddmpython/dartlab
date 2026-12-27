/** 재무 차트의 기간별 관측값과 공시 참조. 누락 금액은 0과 구분한다. */
export type Observation = number | null;
export type Extent = [number, number];

type PointRef = {
  period?: string;
  valueRef?: string;
  rcept_no?: string;
  filingUrl?: string;
  pdfPage?: number;
};

export type FinancialSeries = {
  name: string;
  data: Observation[];
  color?: string;
  unit?: string;
  pointRefs?: (PointRef | null)[];
};

export type FinancialSpec<Series, Options> = {
  title?: string;
  categories?: string[];
  series?: Series[];
  options?: Options;
};

export type FinancialPoint = {
  period: string;
  name: string;
  value: number;
  pointRef: PointRef | null;
};

export type FinancialMetric = {
  id?: string;
  label: string;
  value: Observation;
  unit?: string;
  tone?: string;
};
