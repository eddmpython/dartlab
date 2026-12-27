import { describe, expect, it } from 'vitest';
import { compareMetric, industryStanding, lowerIsBetter } from './metricComparison';

describe('회사 카드와 기업 비교의 지표 평가', () => {
	it('부채비율은 수치와 증감 모두 낮은 쪽, ROE는 높은 쪽이 우위다', () => {
		expect(lowerIsBetter('debtRatio')).toBe(true);
		expect(compareMetric('debtRatio', [140, 95])).toMatchObject({ best: 95, worst: 140 });
		expect(compareMetric('debtRatioDelta', [24, -7])).toMatchObject({ best: -7, worst: 24 });
		expect(compareMetric('roeDelta', [24, -7])).toMatchObject({ best: 24, worst: -7 });
	});

	it('평균이 0이거나 0에 가까우면 순위만 표시하고 편차 분류를 보류한다', () => {
		expect(compareMetric('roe', [-10, 10])).toEqual({ best: 10, worst: -10, spread: '' });
		expect(compareMetric('roe', [-10, 10.01]).spread).toBe('');
		expect(compareMetric('roe', [9, 11]).spread).toBe('common');
		expect(compareMetric('roe', [1, 9]).spread).toBe('differentiator');
	});

	it('금액 미관측, 동점, 단일 관측은 순위에서 제외하고 실제 0은 보존한다', () => {
		const unranked = { best: null, worst: null, spread: '' };
		expect(compareMetric('preciseEdgeCount', [0, 4])).toEqual(unranked);
		expect(compareMetric('hhi', [undefined, 4600, null, NaN, Infinity])).toEqual(unranked);
		expect(compareMetric('roe', [5, 5])).toEqual(unranked);
		expect(compareMetric('roe', [null, 0, -1])).toMatchObject({ best: 0, worst: -1 });
		for (const key of ['industryRank', 'hhi', 'top1Ratio', 'top3Ratio']) {
			expect(compareMetric(key, [15, 10, null])).toMatchObject({ best: 10, worst: 15 });
		}
	});

	it('업종 내 평가에서도 낮은 부채비율에 높은 점수를 부여한다', () => {
		const dist = { n: 10, p10: 10, p25: 25, median: 50, p75: 75, p90: 90, mean: 50, std: 25 };
		expect(industryStanding('debtRatio', 10, dist)).toMatchObject({ score: 90, level: 'good' });
		expect(industryStanding('debtRatio', 90, dist)).toMatchObject({ score: 10, level: 'bad' });
		expect(industryStanding('roe', 40, dist)?.score).toBeCloseTo(40);
		expect(industryStanding('roe', -30, { ...dist, p10: -10 })?.score).toBeLessThan(10);
		expect(industryStanding('roe', 1, { ...dist, n: 2 })).toBeNull();
		expect(industryStanding('roe', NaN, dist)).toBeNull();
		expect(industryStanding('roe', 10, { ...dist, median: 99 })).toBeNull();
	});
});
