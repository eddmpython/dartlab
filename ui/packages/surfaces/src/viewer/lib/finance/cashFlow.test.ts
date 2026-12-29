import { readFileSync } from 'node:fs';
import { expect, it } from 'vitest';
import { FINANCE_COLUMNS, type RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { loadFinanceStatement, provideFinanceRows } from './financeQuery';

const fixture = JSON.parse(readFileSync(new URL('../../../../../../../tests/fixtures/cashFlow.json', import.meta.url), 'utf8')) as {
	dartCfsMillions: { code: string; year: string; receipts: string[]; operating: number[] }[];
	base: RawRow;
	quarters: RawRow[];
	cases: { name: string; rows: [number, number | null, RawRow?][]; check?: Record<string, string>; expected: (number | null)[] }[];
};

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
