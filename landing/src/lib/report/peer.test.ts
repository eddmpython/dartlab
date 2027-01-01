// 보고서의 현재가, 배수, 업종 중앙값, 수익률이 터미널과 같은 기준으로 계산되는지 확인한다.
import { describe, expect, it } from 'vitest';
import type { Candle, ValuationRow } from '@dartlab/ui-contracts';
import { buildValPeer } from './peer';
import { priceSummary, withLatestPrice } from './market';

const row = (per: number | null, pbr: number | null): ValuationRow => ({
	currentPrice: 1_000, priceUpdated: '20261230', return1y: 25, week52High: 1_500, week52Low: 700, per, pbr
});

it('업종 중앙값은 터미널처럼 주체를 포함하고 순이익이 0 에 가까운 회사를 제외한다', () => {
	const snap = Object.fromEntries([4, 8, 10, 12, 14, 9_000].map((per, n) => [`0000${n + 1}0`, row(per, n + 1)]));
	const peer = buildValPeer({ ...snap, '000070': row(null, null) }, { per: 4, pbr: 1 }, '반도체')!;
	expect(peer.per).toMatchObject({ v: 4, dist: { n: 5, median: 10 } });
	expect(peer.pbr).toMatchObject({ v: 1, dist: { n: 6, median: 3.5 } });
});

describe('주가', () => {
	const day = (n: number) => new Date(Date.UTC(2026, 11, 30 - n)).toISOString().slice(0, 10).replaceAll('-', '');
	const candles = (closes: number[], ago = 0): Candle[] =>
		closes.map((c, n) => ({ t: day(ago + closes.length - 1 - n), o: c, h: c, l: c, c, v: 1, r: 0, tv: null }));

	it('1년 수익률은 1년 전 같은 날의 종가와 비교하고 분할 이전 가격을 맞춘다', () => {
		const split = priceSummary(candles([...Array(399).fill(5_000), 1_000]))!; // 마지막 날 5대 1로 분할
		expect(split).toMatchObject({ last: 1_000, ret1y: 0, hi: 1_000, lo: 1_000, day: '20261230' });
	});

	it('상장한 지 1년이 되지 않은 회사는 1년 수익률을 표시하지 않는다', () => {
		expect(priceSummary(candles(Array(100).fill(1_000)))!.ret1y).toBeNull();
	});

	it('차트가 시세 요약보다 오래됐으면 요약의 가격과 배수를 사용한다', () => {
		const old = priceSummary(candles(Array(400).fill(1_200), 20))!;
		expect(withLatestPrice(old, row(10, 2))).toMatchObject({ last: 1_000, day: '20261230', ret1y: 0.25, hi: 1_500, lo: 700, per: 10 });
	});

	it('차트가 같은 날이거나 더 최신이면 차트의 종가로 배수를 다시 계산한다', () => {
		const ps = withLatestPrice(priceSummary(candles(Array(400).fill(1_100)))!, row(10, null));
		expect(ps).toMatchObject({ last: 1_100, ret1y: 0, pbr: null });
		expect(ps.per).toBeCloseTo(11, 6);
		expect(withLatestPrice(ps, undefined)).toMatchObject({ last: 1_100, per: null });
	});
});
