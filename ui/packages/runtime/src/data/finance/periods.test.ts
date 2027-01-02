import { describe, expect, it } from 'vitest';
import type { RawRow } from './accounts';
import { financePeriods } from './periods';

/** 2026년 1분기 보고서의 손익 행 하나(억 원). 1년 전 금액을 함께 공시한다. */
const row = (account_id: string, account_nm: string, now: number, before: number): RawRow => ({
	sj_div: 'IS', fs_div: 'CFS', reprt_code: '11013', bsns_year: 2026, rcept_no: '20260515000001', currency: 'KRW', account_id, account_nm, account_detail: '-', ord: 1,
	thstrm_amount: String(now * 1e8), thstrm_add_amount: String(now * 1e8), frmtrm_q_amount: String(before * 1e8), frmtrm_add_amount: String(before * 1e8)
});
const OWNERS = row('ifrs-full_ProfitLossAttributableToOwnersOfParent', '지배기업소유주지분', 90, 60);
const OTHERS = row('ifrs-full_ProfitLossAttributableToNoncontrollingInterests', '비지배지분', 10, 20);

describe('financePeriods', () => {
	it('당기순이익 행이 없으면 지배기업과 비지배지분의 몫을 더한다', () => {
		const fin = financePeriods([row('ifrs-full_Revenue', '매출액', 500, 400), OWNERS, OTHERS], true)!;
		expect(fin.amount('quarter', 'netIncome', 2026, 1)).toBe(100e8);
		expect(fin.compared('quarter', 'netIncome', 2026, 1)).toEqual({ now: 100e8, before: 80e8 });
	});
	it('당기순이익을 공시했으면 그 금액을 사용한다', () => {
		const fin = financePeriods([row('ifrs-full_Revenue', '매출액', 500, 400), row('ifrs-full_ProfitLoss', '분기순이익', 101, 81), OWNERS, OTHERS], true)!;
		expect(fin.amount('quarter', 'netIncome', 2026, 1)).toBe(101e8);
	});
	it('그 기간의 보고서에 기재된 계정 이름을 반환한다', () => {
		const fin = financePeriods([row('ifrs-full_Revenue', 'Ⅰ. 수익(매출액)', 500, 400)], true)!;
		expect([fin.accountName('revenue', 2026, 1), fin.accountName('revenue', 2025, 4)]).toEqual(['Ⅰ. 수익(매출액)', null]);
	});
});
