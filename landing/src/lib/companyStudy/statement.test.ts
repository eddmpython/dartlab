import { describe, expect, it } from 'vitest';
import type { RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { isFinancial, ledgerOf } from './statement';

const REPORT = ['11013', '11012', '11014', '11011'];
const won = (amount: number | null) => (amount == null ? null : String(amount * 1e8));
/** 한 계정의 분기별 금액(억 원)으로 보고서의 행을 작성합니다. 손익은 석 달 금액과 누적 금액, 현금흐름은 누적 금액, 재무상태표는 분기 말 잔액을 공시합니다. */
function filed(sj: 'IS' | 'BS' | 'CF', id: string, name: string, years: Record<number, (number | null)[]>, scope: (year: number, q: number) => string = () => 'CFS'): RawRow[] {
	const sum = (year: number, q: number) => (years[year]?.[q] == null ? null : years[year]!.slice(0, q + 1).reduce<number>((total, value) => total + (value ?? 0), 0));
	return Object.entries(years).flatMap(([at, amounts]) => amounts.flatMap((amount, q) => {
		if (amount == null) return [];
		const year = Number(at), annual = q === 3;
		const now = sj === 'BS' || (sj === 'IS' && !annual) ? amount : sum(year, q);
		return [{
			sj_div: sj, fs_div: scope(year, q + 1), reprt_code: REPORT[q], bsns_year: year, rcept_no: `${annual ? year + 1 : year}${['0515', '0814', '1114', '0315'][q]}000001`, currency: 'KRW', account_id: id, account_nm: name, account_detail: '-', ord: 1,
			thstrm_amount: won(now), thstrm_add_amount: sj === 'IS' && !annual ? won(sum(year, q)) : null,
			frmtrm_q_amount: sj === 'IS' && !annual ? won(years[year - 1]?.[q] ?? null) : null, frmtrm_add_amount: sj !== 'BS' && !annual ? won(sum(year - 1, q)) : null, frmtrm_amount: annual ? won(sj === 'BS' ? (years[year - 1]?.[3] ?? null) : sum(year - 1, 3)) : null
		} as RawRow];
	}));
}
const eok = (values: (number | null)[]) => values.map((value) => value && Math.round(value / 1e7) / 10);
const firm = (...extra: RawRow[][]) => ledgerOf([
	...filed('IS', 'ifrs-full_Revenue', '매출액', { 2025: [100, 110, 120, 130], 2026: [140, 150, 160] }),
	...filed('IS', 'ifrs-full_ProfitLoss', '분기순이익', { 2025: [10, 11, 12, 13], 2026: [14, 15, 16] }),
	...extra.flat()
])!;

describe('회사의 분기별 금액', () => {
	it('최근 3년을 석 달 금액과 분기 말 잔액으로 계산하고 1년 전 금액과 연결합니다', () => {
		const ledger = firm(
			filed('CF', 'ifrs-full_CashFlowsFromUsedInOperatingActivities', '영업활동현금흐름', { 2025: [5, 6, 7, 8], 2026: [9, -10, 11] }),
			filed('BS', 'ifrs-full_CashAndCashEquivalents', '현금및현금성자산', { 2025: [50, 51, 52, 53], 2026: [54, 55, 56] }),
			filed('BS', 'ifrs-full_CurrentAssets', '유동자산', { 2026: [1, 1, 1] })
		);
		expect([ledger.axis.length, ledger.axis[0], ledger.axis.at(-1)]).toEqual([12, '2023Q4', '2026Q3']);
		expect(eok(ledger.values.revenue).slice(-7)).toEqual([100, 110, 120, 130, 140, 150, 160]);
		expect(eok(ledger.values.cfOperating).slice(-7)).toEqual([5, 6, 7, 8, 9, -10, 11]);
		expect(eok(ledger.values.cash).slice(-3)).toEqual([54, 55, 56]);
		expect(ledger.yearly.revenue.slice(-3).map((pair) => eok(pair!))).toEqual([[140, 100], [150, 110], [160, 120]]);
		expect(ledger.receipts.slice(-2)).toEqual(['20260814000001', '20261114000001']);
		expect(isFinancial(ledger)).toBe(false);
	});
	it('금액이 있는 보고서에만 기재하는 항목은 없는 기간을 0으로 비교합니다', () => {
		const ledger = firm(filed('IS', 'ifrs-full_ProfitLossFromDiscontinuedOperations', '중단영업손익', { 2026: [null, null, -7] }));
		expect(eok(ledger.yearly.discontinuedIncome.at(-1)!)).toEqual([-7, 0]);
		expect([ledger.yearly.discontinuedIncome.at(-2), ledger.yearly.operatingIncome.at(-1)]).toEqual([null, null]);
	});
	it('계정 이름은 번호를 제외하고 공시한 표기를 사용합니다', () => {
		const ledger = firm(filed('BS', 'ifrs-full_CurrentTradeReceivables', '(2) 매출채권 및 기타채권', { 2026: [1, 2, 3] }), filed('BS', 'ifrs-full_Inventories', 'Ⅱ. 재고자산', { 2026: [1, 2, 3] }));
		expect([ledger.names.receivables, ledger.names.inventories]).toEqual(['매출채권 및 기타채권', '재고자산']);
	});
	it('연결재무제표를 처음 작성한 분기를 구분합니다', () => {
		const scope = (year: number, q: number) => (year === 2026 && q === 3 ? 'CFS' : 'OFS');
		const ledger = ledgerOf([...filed('IS', 'ifrs-full_Revenue', '매출액', { 2025: [100, 110, 120, 130], 2026: [140, 150, 160] }, scope), ...filed('IS', 'ifrs-full_ProfitLoss', '분기순이익', { 2025: [1, 1, 1, 1], 2026: [1, 1, 1] }, scope)])!;
		expect(ledger.scopes.slice(-3)).toEqual(['OFS', 'OFS', 'CFS']);
	});
	it('은행과 보험, 증권의 영업이익을 구성하는 항목은 유동자산을 구분하지 않는 회사에만 사용합니다', () => {
		const interest = filed('IS', 'ifrs-full_InterestRevenueExpense', '순이자이익', { 2025: [30, 31, 32, 33], 2026: [34, 35, 36] });
		const bank = firm(interest), other = firm(interest, filed('BS', 'ifrs-full_CurrentAssets', '유동자산', { 2026: [1, 1, 1] }));
		expect([isFinancial(bank), eok(bank.yearly.netInterest.at(-1)!), other.yearly.netInterest.at(-1)]).toEqual([true, [36, 32], null]);
	});
	it('금액이 없으면 null입니다', () => expect(ledgerOf([])).toBeNull());
});
