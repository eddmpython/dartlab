import fixture from '../../../../../../shared/testing/cashFlowFixture';
import { expect, it } from 'vitest';
import { FINANCE_COLUMNS, type RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { loadFinanceStatement, provideFinanceRows } from './financeQuery';

it.each(fixture.dartCfsMillions)('공시뷰어 당기 원문과 분기 원화 및 차감 접수번호 대조 $code $year', async ({ code, year, receipts, operating }) => {
	const rows = receipts.map((rcept_no, i) => ({
		...fixture.base, ...fixture.quarters[i + 1], bsns_year: year, rcept_no, thstrm_amount: operating[i]! * 1e6
	}));
	for (const input of [rows, [...rows].reverse()]) {
		provideFinanceRows(async () => input);
		const report = await loadFinanceStatement(code, 'KR', 'CF', 'quarter', 'CFS');
		expect(report?.unit).toBe('KRW');
		expect(report?.rows.find(r => r.accountId === fixture.base.account_id)?.values[year + 'Q3']).toBe(operating[2]! * 1e6);
		expect(report?.cashEvidence?.get(year + 'Q3 ' + fixture.base.account_id)?.receipts).toEqual([...receipts].reverse());
	}
});

it.each(fixture.cases)('공시 상세표와 Python의 분기 금액 및 보류 일치 $name', async ({ rows, expected, check }) => {
	const projected = rows.map(([q, amount, extra]) => {
		const row: RawRow = { ...fixture.base, ...fixture.quarters[q - 1], thstrm_amount: amount, ...extra };
		return Object.fromEntries(FINANCE_COLUMNS.map((column) => [column, row[column]]));
	});
	for (const input of [projected, [...projected].reverse()]) {
		provideFinanceRows(async () => input);
		const report = await loadFinanceStatement('005930', 'KR', 'CF', 'quarter', 'CFS');
		expect(report?.unit).toBe('KRW');
		const operating = report?.rows.find((r) => r.accountId === fixture.base.account_id);
		expect([1, 2, 3, 4].map((q) => operating?.values[`2025Q${q}`] ?? null)).toEqual(expected);
		for (const [key, value] of Object.entries(check ?? {})) {
			const quarter = key === 'prior' ? '2' : key;
			expect(report?.periods).toContain(`2025Q${quarter}`);
			const trace = report?.cashEvidence?.get(`2025Q${quarter} ${fixture.base.account_id}`);
			expect(key === 'prior' ? trace?.receipts[1] : trace?.reason).toBe(value);
		}
		expect(report?.rows.filter((r) => r.accountId !== fixture.base.account_id).map(r => r.accountId) ?? [])
			.toEqual(rows.some(([, , r]) => r?.account_nm === '투자활동현금흐름') ? ['ifrs-full_CashFlowsFromUsedInInvestingActivities'] : []);
	}
});

it('KB금융 2023년 연결 포괄손익계산서의 원계정 변경과 차감 근거를 보존한다', async () => {
	const common = { fs_div: 'CFS', sj_div: 'CIS', bsns_year: '2023', account_detail: '-', currency: 'KRW', account_nm: '영업이익' };
	const q3 = { ...common, reprt_code: '11014', account_id: 'ifrs-full_ProfitLossFromOperatingActivities',
		rcept_no: '20241230000635', thstrm_amount: 1953108e6, thstrm_add_amount: 6131146e6 };
	const year = { ...common, reprt_code: '11011', account_id: 'dart_OperatingIncomeLoss',
		rcept_no: '20240326000894', thstrm_amount: 6435319e6 };
	for (const rows of [[q3, year], [year, q3]]) {
		provideFinanceRows(async () => rows);
		const report = await loadFinanceStatement('105560', 'KR', 'CIS', 'quarter', 'CFS');
		expect(report?.rows.find(r => r.values['2023Q3'] === 1953108e6)?.values['2023Q4']).toBe(304173e6);
		expect(report?.incomeEvidence?.get('2023Q4 ' + year.account_id)?.receipts).toEqual([year.rcept_no, q3.rcept_no]);
	}
});
