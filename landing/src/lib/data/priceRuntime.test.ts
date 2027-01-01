// 스캔 표의 추세. 연도 파일을 대신하는 행으로 연초, 연도 경계, 병합을 재현한다.
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { loadPriceTrend } from './priceRuntime';

type Row = { BAS_DD: string; ISU_CD: string; TDD_CLSPRC: bigint; FLUC_RT: number };
const shards = vi.hoisted(() => new Map<number, unknown[] | number>());

vi.mock('@dartlab/ui-runtime/data/parquet/hfRange', async (original) => {
	const real = await original<typeof import('@dartlab/ui-runtime/data/parquet/hfRange')>();
	return {
		...real,
		readParquetRows: async (path: string, { tailRows }: { tailRows: number }) => {
			const shard = shards.get(Number(path.match(/(\d{4})\.parquet/)![1])) ?? 404;
			if (typeof shard === 'number') throw new real.HfReadError(path, shard, '읽기 실패');
			return { rows: shard.slice(-tailRows), requests: [] };
		}
	};
});

/** year 의 첫날부터 하루씩 이어지는 종가. */
function shard(year: number, closes: number[], rates: Record<number, number> = {}): Row[] {
	return closes.map((close, i) => {
		const day = new Date(Date.UTC(year, 0, 1 + i)).toISOString().slice(0, 10).replaceAll('-', '');
		const rate = rates[i] ?? (i ? (close / closes[i - 1] - 1) * 100 : 0);
		return { BAS_DD: day, ISU_CD: 'A000660', TDD_CLSPRC: BigInt(close), FLUC_RT: rate };
	});
}
const rising = (n: number, from = 1000) => Array.from({ length: n }, (_, i) => from + i);

describe('loadPriceTrend', () => {
	beforeEach(() => shards.clear());

	it('올해 파일이 아직 없으면 직전 연도에서 1년 추세를 읽는다', async () => {
		shards.set(2025, shard(2025, rising(365)));
		shards.set(2026, shard(2026, rising(300, 1365))); // 2026-10-27 까지
		const trend = (await loadPriceTrend({ year: 2027 }))['000660'];
		expect([trend.spark30.length, trend.spark60.length, trend.spark.length]).toEqual([30, 60, 50]);
		expect([trend.spark[0], trend.spark.at(-1), trend.spark30.at(-1)]).toEqual([1299, 1664, 1664]); // 첫 값은 2025-10-27 종가
	});

	it('올해 자료가 며칠뿐이면 직전 연도와 이어 붙인다', async () => {
		shards.set(2027, shard(2027, rising(3, 1300)));
		shards.set(2026, shard(2026, rising(300)));
		const trend = (await loadPriceTrend({ year: 2027 }))['000660'];
		expect(trend.spark30).toEqual(rising(30, 1273));
	});

	it('5대 1 병합 전 가격을 현재 기준으로 맞춘다', async () => {
		shards.set(2026, shard(2026, [...Array(20).fill(700), ...Array(10).fill(3500)], { 20: 0 }));
		expect((await loadPriceTrend({ year: 2026 }))['000660'].spark30).toEqual(Array(30).fill(3500));
	});

	it('읽기 장애나 파일이 하나도 없는 상태를 빈 추세로 바꾸지 않는다', async () => {
		await expect(loadPriceTrend({ year: 2027 })).rejects.toThrow('2025~2027년');
		shards.set(2027, 503);
		await expect(loadPriceTrend({ year: 2027 })).rejects.toThrow('503');
	});
});
