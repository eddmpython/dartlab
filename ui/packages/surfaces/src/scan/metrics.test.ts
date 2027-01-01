// 스캔 열의 이름과 설명이 산업지도 값의 실제 계산 기간과 같은지 확인한다.
import { expect, it } from 'vitest';
import { METRICS_BY_KEY, METRICS_DEF } from './metrics';

it('산업지도 지표의 설명은 실제 계산 기간을 표시한다', () => {
	const text = (key: string) => METRICS_BY_KEY[key]!.definition;
	for (const key of ['revenue', 'opMargin', 'roe', 'revCagr', 'icr', 'roeDelta', 'opMarginDelta']) expect(text(key), key).toContain('최근 12개월');
	for (const key of ['debtRatio', 'debtRatioDelta']) expect(text(key), key).toContain('최신 분기말');
	expect(text('revenueYoyPct')).toContain('작년 같은 분기');
});

it('계산 기간이 다른 지표에 같은 이름을 사용하지 않는다', () => {
	const labels = METRICS_DEF.map((m) => m.label);
	expect(labels.filter((label, i) => labels.indexOf(label) !== i)).toEqual([]);
});
