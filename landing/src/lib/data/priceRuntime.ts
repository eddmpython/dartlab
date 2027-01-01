// 전 종목의 최근 1년 종가 추세(스캔 표의 작은 그래프). 현재가, 수익률, 52주 값은 시세 요약이 맡는다.
import { adjustCandles } from '@dartlab/ui-surfaces/candleMath';
import { isHfNotFound, readParquetRows } from '@dartlab/ui-runtime/data/parquet/hfRange';
import type { Candle } from '@dartlab/ui-contracts';

export interface PriceTrend {
	/** 30거래일 종가. */
	spark30: number[];
	/** 60거래일 종가. */
	spark60: number[];
	/** 252거래일 전부터의 종가를 50개로 줄인 값. 처음과 끝의 비율이 1년 수익률과 같다. */
	spark: number[];
}

interface KrxPriceRow extends Record<string, unknown> {
	BAS_DD: string | number;
	ISU_CD: string;
	TDD_CLSPRC: number | bigint | null;
	FLUC_RT: number | null;
}

const COLUMNS = ['BAS_DD', 'ISU_CD', 'TDD_CLSPRC', 'FLUC_RT'];
const YEAR_CLOSES = 253; // 252거래일 전 종가를 포함한다
const ROWS_PER_DAY = 2_900; // 하루 약 2,800종목. 252거래일을 넉넉히 덮는다

/** 최신 연도부터 거꾸로 이어 읽는다. 연초에는 올해 파일이 아직 없으므로(404) 직전 연도에서 모두 읽는다. */
export async function loadPriceTrend(
	options: { year?: number; fetchFn?: typeof fetch } = {}
): Promise<Record<string, PriceTrend>> {
	const year = options.year ?? new Date().getFullYear();
	const byCode = new Map<string, Candle[]>();
	let need = YEAR_CLOSES * ROWS_PER_DAY;
	for (const y of [year, year - 1, year - 2]) {
		if (need <= 0) break;
		const rows = await readYearTail(y, need, options.fetchFn ?? fetch);
		need -= rows.length;
		for (const row of rows) {
			const c = Number(row.TDD_CLSPRC);
			if (!(c > 0)) continue;
			const code = String(row.ISU_CD).replace(/^A/, '');
			const candle = { t: String(row.BAS_DD), o: c, h: c, l: c, c, v: 0, r: row.FLUC_RT };
			const list = byCode.get(code);
			if (list) list.push(candle);
			else byCode.set(code, [candle]);
		}
	}
	if (byCode.size === 0) throw new Error(`${year - 2}~${year}년 시세 파일을 찾지 못했습니다`);
	return Object.fromEntries([...byCode].map(([code, candles]) => [code, trendOf(candles)]));
}

/** 연도 파일의 마지막 행들. 아직 발행되지 않은 연도는 빈 배열이고, 그 밖의 읽기 실패는 올린다. */
async function readYearTail(year: number, tailRows: number, fetchFn: typeof fetch): Promise<KrxPriceRow[]> {
	const path = `gov/prices/date/${year}.parquet`;
	try {
		return (await readParquetRows<KrxPriceRow>(path, { columns: COLUMNS, tailRows, fetchFn })).rows;
	} catch (err) {
		if (isHfNotFound(err)) return [];
		throw err;
	}
}

function trendOf(candles: Candle[]): PriceTrend {
	candles.sort((a, b) => a.t.localeCompare(b.t));
	const closes = adjustCandles(candles).map((k) => k.c);
	return {
		spark30: closes.slice(-30),
		spark60: closes.slice(-60),
		spark: downsample(closes.slice(-YEAR_CLOSES), 50)
	};
}

function downsample(values: number[], maxPoints: number): number[] {
	if (values.length <= maxPoints) return values;
	const step = (values.length - 1) / (maxPoints - 1);
	return Array.from({ length: maxPoints }, (_, i) => values[Math.round(i * step)]);
}
