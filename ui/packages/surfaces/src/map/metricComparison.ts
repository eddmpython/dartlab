// 같은 지표의 전년 대비 증감(Delta)과 현재 값은 판정 방향을 공유한다.
const LOWER_IS_BETTER = new Set(['industryRank', 'debtRatio', 'hhi', 'top1Ratio', 'top3Ratio']);

export function lowerIsBetter(key: string): boolean {
	return LOWER_IS_BETTER.has(key.replace(/Delta$/, ''));
}

type Value = number | null | undefined;

interface Comparison {
	best: number | null;
	worst: number | null;
	spread: 'common' | 'differentiator' | '';
}

export function compareMetric(key: string, values: Value[]): Comparison {
	const valid = values.filter((value): value is number => Number.isFinite(value));
	const min = Math.min(...valid);
	const max = Math.max(...valid);
	// 관측 건수는 자료 범위다. 동점이나 유효한 값이 하나뿐인 경우도 순위를 부여하지 않는다.
	if (key === 'preciseEdgeCount' || valid.length < 2 || min === max) {
		return { best: null, worst: null, spread: '' };
	}

	const mean = valid.reduce((sum, value) => sum + value, 0) / valid.length;
	const lower = lowerIsBetter(key);
	const result: Comparison = { best: lower ? min : max, worst: lower ? max : min, spread: '' };
	// 평균이 0에 가까우면 변동계수로 편차를 분류할 수 없다. 최솟값과 최댓값은 비교할 수 있다.
	if (Math.abs(mean) <= 0.01) return result;
	const variance = valid.reduce((sum, value) => sum + (value - mean) ** 2, 0) / valid.length;
	const cv = Math.sqrt(variance) / Math.abs(mean);
	if (cv < 0.2) result.spread = 'common';
	if (cv > 0.6) result.spread = 'differentiator';
	return result;
}

interface Distribution {
	n: number;
	p10: number;
	p25: number;
	median: number;
	p75: number;
	p90: number;
	mean: number;
	std: number;
}

/** 회사 카드와 기업 비교의 업종 내 위치. 부채비율은 낮을수록 상위로 표시한다. */
export function industryStanding(metric: string, value: Value, dist?: Distribution | null) {
	if (value == null || !Number.isFinite(value) || !dist || !(dist.n >= 3)) return null;
	const points = [dist.p10, dist.p25, dist.median, dist.p75, dist.p90];
	if (points.some((v, i) => !Number.isFinite(v) || (i > 0 && v < points[i - 1]))) return null;
	const ranks = [10, 25, 50, 75, 90];
	let percentile: number;
	if (value <= dist.p10) {
		percentile = Math.max(0, 10 - 10 * (dist.p10 - value) / (Math.abs(dist.p10) || 1));
	} else if (value >= dist.p90) {
		percentile = Math.min(100, 90 + 10 * (value - dist.p90) / (dist.p90 - dist.median || 1));
	} else {
		const i = points.findIndex((point) => point >= value);
		const fraction = (value - points[i - 1]) / (points[i] - points[i - 1]);
		percentile = ranks[i - 1] + fraction * (ranks[i] - ranks[i - 1]);
	}
	const score = lowerIsBetter(metric) ? 100 - percentile : percentile;
	const level = score >= 80 ? 'good' : score >= 50 ? 'fair' : score >= 20 ? 'warn' : 'bad';
	const zScore = dist.std > 0 ? (value - dist.mean) / dist.std : 0;
	return { score, level, zScore, n: dist.n };
}
