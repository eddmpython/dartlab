import { describe, expect, it } from 'vitest';
import { heatmapData, sparkGroups } from '../../../ui/shared/chart/series';

describe('공유 차트의 원자료 해석', () => {
	it('민감도 표의 미산출 금액과 0원을 구분한다', () => {
		const grid = heatmapData({
			categories: ['7%', '8%', '9%', '10%'],
			series: [{ name: '3%', data: [null, 0, '12000', ''] }]
		});
		expect(grid.matrix).toEqual([[null, 0, 12000, null]]);
	});

	it('공시 비교 히트맵에서 변화율 0과 누락을 구분한다', () => {
		const grid = heatmapData({
			series: [{ name: '변화율', data: [
				{ topic: '재무', changeRate: 0, value: 1 },
				{ topic: '사업', value: null },
				{ topic: '인력', value: -2 }
			] }]
		});
		expect(grid.cols).toEqual(['재무', '사업', '인력']);
		expect(grid.matrix).toEqual([[0, null, -2]]);
	});

	it('단일 계정의 최근 관측값 0을 보존하고 전 기간 결측을 구분한다', () => {
		const data = sparkGroups({ series: [
			{ name: '매출', data: [100, 0, null] },
			{ name: '부채', data: [null, null] }
		] });
		expect(data.map(row => row.metrics[0].latest)).toEqual([0, null]);
		expect(data[0].metrics[0].values).toEqual([100, 0, null]);
	});

	it('분류별 비율 차트의 원래 추세와 계정명을 유지한다', () => {
		const row = { category: '수익성', metrics: [
			{ field: 'margin', values: [10, 9], trend: 'down' as const, latest: 9 }
		] };
		expect(sparkGroups({ series: [row] })).toEqual([row]);
	});
});
