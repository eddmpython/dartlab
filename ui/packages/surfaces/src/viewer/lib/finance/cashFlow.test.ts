import { readFileSync } from 'node:fs';
import { expect, it } from 'vitest';
import { FINANCE_COLUMNS, type RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { loadFinanceStatement, provideFinanceRows } from './financeQuery';

const fixture = JSON.parse(readFileSync(new URL('../../../../../../../tests/fixtures/cashFlow.json', import.meta.url), 'utf8')) as {
	base: RawRow;
	quarters: RawRow[];
	cases: { name: string; rows: [number, number | null, RawRow?][]; check?: Record<string, string>; expected: (number | null)[] }[];
};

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
		expect(report?.rows.filter((r) => r.accountId !== fixture.base.account_id)).toEqual([]);
	}
});
