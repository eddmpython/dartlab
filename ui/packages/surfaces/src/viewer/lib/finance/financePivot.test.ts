/**
 * 정량재무제표 분기 파생 회귀핀.
 *
 * 핵심핀: 분기단독(Q4 = 연간 − Q3누적) 그룹핑이 as-reported 표시명(account_nm) 표류에 견뎌야 한다.
 * 실측 결함(한라IMS 092460): 매출액 account_id 는 연간·분기 모두 ifrs-full_Revenue 로 일관이지만
 * account_nm 이 연간 '매출액' vs 분기 '수익(매출액)' 로 표류 → 표시명을 그룹 키에 넣으면 연간행과
 * Q3누적행이 갈라져 2025Q4 매출액이 공백이 되었다. 이 테스트가 빨개지면 그 회귀가 돌아온 것이다.
 * 반대핀: '-표준계정코드 미사용-' 플레이스홀더 id 는 서로 다른 계정이 공유하므로(비식별) id 만으로
 * 병합하면 안 된다 (이름까지 키에 포함해 분리 유지).
 */

import { describe, it, expect } from 'vitest';
import { queryRowsFromRaw, pivot, type RawFinanceRow } from './financePivot';
import { FREQ_BY_KIND } from './types';
import { financeStatement } from './financeQuery';

const UNSTANDARD = '-표준계정코드 미사용-';

function row(
	reprt_code: string,
	account_id: string,
	account_nm: string,
	thstrm_amount: number,
	thstrm_add_amount: number | null,
	opts: Partial<RawFinanceRow> = {}
): RawFinanceRow {
	return {
		sj_div: 'CIS',
		currency: 'KRW',
		fs_div: 'CFS',
		reprt_code,
		bsns_year: '2025',
		account_id,
		account_nm,
		account_detail: '-',
		thstrm_amount: String(thstrm_amount),
		thstrm_add_amount: thstrm_add_amount == null ? '' : String(thstrm_add_amount),
		ord: '30',
		...opts
	};
}

describe('DART 연결 현금흐름표의 당기 누적액과 분기 단독액', () => {
	const id = 'ifrs-full_CashFlowsFromUsedInOperatingActivities';
	const cf = (code: string, amount: number, opts: Partial<RawFinanceRow> = {}) =>
		row(code, id, '영업활동현금흐름', amount, null, { sj_div: 'CF', ...opts });
	const values = (rows: RawFinanceRow[], freq: 'annual' | 'quarter' | 'cumulative') =>
		queryRowsFromRaw(rows, 'CF', freq, 'CFS').map((r) => [r.period, r.val]);

	it('삼성전자 2025년 당기 열에서 네 분기를 재구성한다 (백만 원)', () => {
		const rows = [
			cf('11014', 56_515_496, { thstrm_add_amount: null }),
			cf('11011', 85_315_148),
			cf('11013', 16_580_866),
			cf('11012', 33_941_002, { thstrm_add_amount: 321 }),
			cf('11012', 1, { fs_div: 'OFS' })
		];
		expect(values(rows, 'annual')).toEqual([['2025', 85_315_148]]);
		expect(values(rows, 'cumulative')).toEqual([
			['2025Q1', 16_580_866], ['2025Q2', 33_941_002], ['2025Q3', 56_515_496], ['2025Q4', 85_315_148]
		]);
		expect(values(rows, 'quarter')).toEqual([
			['2025Q1', 16_580_866], ['2025Q2', 17_360_136], ['2025Q3', 22_574_494], ['2025Q4', 28_799_652]
		]);
		expect(FREQ_BY_KIND.CF).toContain('quarter');
	});

	it('직전 분기 누락과 중복 충돌을 0과 구분하고 다른 연도를 차감하지 않는다', () => {
		const rows = [
			cf('11013', 0), cf('11012', -10), cf('11012', -10),
			cf('11014', 0, { thstrm_amount: ' ' }), cf('11011', -40),
			cf('11012', 20, { bsns_year: 2026 })
		];
		expect(values(rows, 'quarter')).toEqual([['2025Q1', 0], ['2025Q2', -10]]);
		expect(values([...rows, cf('11012', -11)], 'quarter')).toEqual([['2025Q1', 0]]);
	});

	it('미표준 계정은 이름별로 유지하고 현금 유출의 부호를 보존한다', () => {
		const rows = ['가', '나'].flatMap((name, i) => [
			cf('11013', -10, { account_id: UNSTANDARD, account_nm: name }),
			cf('11012', -30 - i, { account_id: UNSTANDARD, account_nm: name })
		]);
		const result = pivot(queryRowsFromRaw(rows, 'CF', 'quarter', 'CFS'), 'CF', 'CFS', 'quarter');
		expect(result.rows.map((r) => r.values['2025Q2']).sort()).toEqual([-20, -21]);
	});

	it('동일 공시에서 손익 3개월 금액의 혼입이 확실한 경우에만 누계로 교정한다', () => {
		const profit = 'ifrs-full_ProfitLoss';
		const rows = [
			cf('11012', 30, { account_id: profit, rcept_no: 'r1' }),
			row('11012', profit, '순이익', 30, 50, { rcept_no: 'r1' })
		];
		expect(values(rows, 'cumulative')).toEqual([['2025Q2', 50]]);
		const other = row('11012', profit, '순이익', 30, 60, { rcept_no: 'r2' });
		expect(values([rows[0]!, other], 'cumulative')).toEqual([['2025Q2', 30]]);
		expect(values([...rows, { ...other, rcept_no: 'r1' }], 'cumulative')).toEqual([['2025Q2', 30]]);
	});
});

describe('손익계산서의 정정 판본과 표시 통화', () => {
	const profit = (receipt: string, amount: number, opts: Partial<RawFinanceRow> = {}) =>
		row('11013', 'dart_OperatingIncomeLoss', '영업이익', amount, amount, { rcept_no: receipt, ...opts });
	const src = profit('20250515000001', 40);
	const quarter = (rows: RawFinanceRow[]) => queryRowsFromRaw(rows, 'CIS', 'quarter', 'CFS').map(r => r.val);

	it('감액 정정은 원본 순서와 무관하게 반영하고 같은 날짜의 경합이나 원본 없는 부분 정정은 보류한다', () => {
		const fix = profit('20250524000002', 25);
		expect(quarter([src, fix])).toEqual([25]);
		expect(quarter([fix, src])).toEqual([25]);
		expect(quarter([src, profit('20250515000002', 25)])).toEqual([]);
		const partial = { ...fix, amendment_scope: 'partial', original_rcept_no: src.rcept_no };
		expect(quarter([partial])).toEqual([]);
		expect(quarter([partial, src])).toEqual([25]);
	});

	it('3분기 누락이나 통화 불일치 시 연간 금액을 유지하고 4분기만 보류한다', () => {
		const q3 = { ...src, reprt_code: '11014', thstrm_add_amount: '90' };
		const year = { ...src, reprt_code: '11011', thstrm_amount: '90', thstrm_add_amount: null };
		expect(quarter([q3, year])).toEqual([40, 0]);
		expect(quarter([year])).toEqual([]);
		for (const currency of [null, ' ', 'USD']) {
			const rows = [{ ...q3, currency }, year];
			expect(quarter(rows)).toEqual([]);
			expect(queryRowsFromRaw(rows, 'CIS', 'cumulative', 'CFS').map(r => r.val)).toEqual([90]);
			expect(queryRowsFromRaw(rows, 'CIS', 'annual', 'CFS').map(r => r.val)).toEqual([90]);
		}
	});
});

describe('손익계산서 표시명 변경', () => {
	// 한라IMS 092460 CIS/CFS 매출액 2025 실측값.
	const REV = 'ifrs-full_Revenue';
	const revRows: RawFinanceRow[] = [
		row('11013', REV, '수익(매출액)', 26_555_572_810, 26_555_572_810),
		row('11012', REV, '수익(매출액)', 35_662_182_789, 62_217_755_599),
		row('11014', REV, '수익(매출액)', 31_667_701_866, 93_885_457_465),
		row('11011', REV, '매출액', 133_476_935_159, null) // 연간(사업보고서) 표시명 표류
	];

	it('연간·분기 표시명이 달라도 Q4(연간 − Q3누적)를 채운다', () => {
		const qrows = queryRowsFromRaw(revRows, 'CIS', 'quarter', 'CFS');
		const q4 = qrows.find((r) => r.acct === REV && r.period === '2025Q4');
		expect(q4?.val).toBe(133_476_935_159 - 93_885_457_465); // 39,591,477,694
	});

	it('Q1~Q3 단독값은 분기보고서 thstrm 그대로', () => {
		const qrows = queryRowsFromRaw(revRows, 'CIS', 'quarter', 'CFS');
		const at = (p: string) => qrows.find((r) => r.acct === REV && r.period === p)?.val;
		expect(at('2025Q1')).toBe(26_555_572_810);
		expect(at('2025Q2')).toBe(35_662_182_789);
		expect(at('2025Q3')).toBe(31_667_701_866);
	});

	it('pivot 후 매출액 행에 2025Q4 값이 존재한다', () => {
		const st = pivot(queryRowsFromRaw(revRows, 'CIS', 'quarter', 'CFS'), 'CIS', 'CFS', 'quarter');
		const rev = st.rows.find((r) => r.accountId === REV);
		expect(rev?.values['2025Q4']).toBe(39_591_477_694);
	});
});

describe('손익계산서 미표준 계정 분리', () => {
	// 서로 다른 두 계정이 같은 '-표준계정코드 미사용-' id 를 공유 → id 만으로 병합하면 오값.
	const rows: RawFinanceRow[] = [
		// 계정 A: 연간 1000, Q3누적 700 → Q4 300
		row('11014', UNSTANDARD, '지분법이익', 50, 700),
		row('11011', UNSTANDARD, '지분법이익', 1000, null),
		// 계정 B: 연간 3000, Q3누적 100 → Q4 2900
		row('11014', UNSTANDARD, '금융수익-유효이자율법에 따른 이자수익', 40, 100),
		row('11011', UNSTANDARD, '금융수익-유효이자율법에 따른 이자수익', 3000, null)
	];

	it('플레이스홀더 id 공유 계정은 이름별로 분리돼 각자 Q4 를 낸다', () => {
		const qrows = queryRowsFromRaw(rows, 'CIS', 'quarter', 'CFS');
		const q4vals = qrows
			.filter((r) => r.acct === UNSTANDARD && r.period === '2025Q4')
			.map((r) => r.val)
			.sort((a, b) => (a ?? 0) - (b ?? 0));
		// 병합 버그면 단일 오값(2300)만 나온다. 분리되면 300·2900 둘 다.
		expect(q4vals).toEqual([300, 2900]);
		// 화면은 accountId를 행 식별자로 사용한다. 같은 미표준 코드로 두 행을 표시할 수 있어야 한다.
		const statement = pivot(qrows, 'CIS', 'CFS', 'quarter');
		expect(new Set(statement.rows.map(r => r.accountId)).size).toBe(2);
		expect(statement.rows.map(r => r.values['2025Q4']).sort((a, b) => a! - b!)).toEqual([300, 2900]);
	});
});

it('3월에 결산하는 회사의 분기 금액은 같은 사업연도의 누적에서 계산하고 달력 분기로 표시한다', () => {
	// 신영증권. bsns_year 는 보고 기간이 끝난 해라서 2025년 12월 말 3분기와 2026년 3월 말 사업보고서의 연도가 다르다.
	const filed = (code: string, year: string, no: string, amount: number, ytd: number | null) =>
		row(code, 'ifrs-full_Revenue', '매출액', amount, ytd, { sj_div: 'IS', bsns_year: year, rcept_no: no });
	const rows = [
		filed('11014', '2025', '20260213002177', 50, 180), filed('11011', '2026', '20260611000685', 240, null),
		filed('11012', '2026', '20261109000267', 90, 170)
	];
	const table = financeStatement(rows, 'IS', 'quarter', 'CFS');
	expect([...table.periods].sort()).toEqual(['2025Q4', '2026Q1', '2026Q3']);
	expect(table.rows[0]!.values).toMatchObject({ '2025Q4': 50, '2026Q1': 60, '2026Q3': 90 });
});
