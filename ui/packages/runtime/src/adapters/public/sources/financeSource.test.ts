/// <reference types="node" />
import { readFileSync, readdirSync } from 'node:fs';
import { readParquetWholeFile } from '../../../data/parquet/hfRange';
import fixture from '../../../../../../shared/testing/cashFlowFixture';
import { buildAnnualFromRows, buildQuarterlyFromRows } from '../../../data/finance/annual';
import { describe, expect, it } from 'vitest';
import { bundleFromRows } from './financeSource';
import type { RawRow } from '../../../data/finance/accounts';

function asset(scope: 'CFS' | 'OFS', year: number, reportCode: string, amount: number): RawRow {
	return {
		fs_div: scope,
		sj_div: 'BS',
		reprt_code: reportCode,
		bsns_year: year,
		account_id: 'ifrs-full_Assets',
		account_nm: '자산총계',
		account_detail: '-',
		thstrm_amount: amount,
		ord: 1
	};
}

describe('bundleFromRows scope freshness', () => {
	it('과거 연결보다 최신 별도 공시를 자동 선택한다', () => {
		const bundle = bundleFromRows([
			asset('CFS', 2017, '11012', 1),
			asset('OFS', 2025, '11011', 2),
			asset('OFS', 2026, '11013', 3)
		]);

		expect(bundle?.scope).toBe('OFS');
		expect(bundle?.views.quarter?.periods.at(-1)).toBe('26Q1');
	});

	it('최신 기간이 같으면 연결을 우선한다', () => {
		const bundle = bundleFromRows([
			asset('CFS', 2026, '11013', 1),
			asset('OFS', 2026, '11013', 2)
		]);

		expect(bundle?.scope).toBe('CFS');
	});

	it('사용자가 지정한 가용 범위는 최신성 자동 선택보다 우선한다', () => {
		const bundle = bundleFromRows(
			[asset('CFS', 2017, '11012', 1), asset('OFS', 2026, '11013', 2)],
			'CFS'
		);

		expect(bundle?.scope).toBe('CFS');
		expect(bundle?.views.quarter?.periods.at(-1)).toBe('17Q2');
	});
});

const CODE_BY_Q = ['', '11013', '11012', '11014', '11011'];
const codeOf = (q: number): string => CODE_BY_Q[q] ?? '';

function flow(sj: 'IS' | 'CF', id: string, nm: string, year: number, q: number, amount: number, currency = 'KRW'): RawRow {
	return { fs_div: 'CFS', sj_div: sj, reprt_code: codeOf(q), bsns_year: year, account_id: id, account_nm: nm, account_detail: '-', thstrm_amount: amount, currency, ord: 1 };
}

it('달력 연도 합계를 발행하는 EDGAR 의 연간 라벨은 회계연도와 구분한다', () => {
	const rows = [1, 2, 3, 4].flatMap((q) => [asset('CFS', 2025, codeOf(q), 100), flow('IS', 'ifrs-full_Revenue', '매출액', 2025, q, 100)]);
	expect(bundleFromRows(rows, 'CFS', 'USD')?.views.annual?.periods).toEqual(['CY25']);
	expect(bundleFromRows(rows, 'CFS', 'KRW')?.views.annual?.periods).toEqual(['FY25']);
});

function stmt(bundle: ReturnType<typeof bundleFromRows>, sj: 'IS' | 'CF', key: string): (number | null)[] {
	return bundle?.views.quarter?.statements[sj].find((r) => r.key === key)?.values ?? [];
}

describe('분기 단독 값 환산', () => {
	const CFO = 'ifrs-full_CashFlowsFromUsedInOperatingActivities';

	it('DART 현금흐름의 직전 누적액이 없으면 누적액을 분기 값으로 표시하지 않는다', () => {
		const rows = [
			{ ...flow('IS', 'ifrs-full_Revenue', '매출액', 2025, 2, 100), thstrm_add_amount: 200 },
			flow('CF', CFO, '영업활동현금흐름', 2025, 1, 10e8),
			flow('CF', CFO, '영업활동현금흐름', 2025, 3, 60e8)
		];
		const bundle = bundleFromRows(rows);
		const periods = bundle?.views.quarter?.periods ?? [];
		expect(stmt(bundle, 'CF', 'cfOperating')[periods.indexOf('25Q3')]).toBeNull();
	});

	it('사업보고서가 아직 없는 해의 누계 영업CF 도 분기 값으로 나눈다', () => {
		const rows: RawRow[] = [];
		for (const y of [2025, 2026]) for (const q of [1, 2, 3]) rows.push(asset('CFS', y, codeOf(q), 100));
		rows.push(asset('CFS', 2025, '11011', 100));
		// 2025 은 누계(100·250·400·600), 2026 은 사업보고서 전이라 Q1~Q3 누계만(150·280·450)
		[100, 250, 400, 600].forEach((v, i) => rows.push(flow('CF', CFO, '영업활동현금흐름', 2025, i + 1, v * 1e8)));
		[150, 280, 450].forEach((v, i) => rows.push(flow('CF', CFO, '영업활동현금흐름', 2026, i + 1, v * 1e8)));

		const bundle = bundleFromRows(rows);
		const periods = bundle?.views.quarter?.periods ?? [];
		const cfo = stmt(bundle, 'CF', 'cfOperating');
		const at = (p: string) => cfo[periods.indexOf(p)];
		expect(at('26Q2')).toBeCloseTo(at('26Q1')! * (130 / 150), 6);
		expect(at('26Q3')).toBeCloseTo(at('26Q1')! * (170 / 150), 6);
	});

	it('DART 파일은 1분기가 작은 해에도 분기 영업CF 를 누계로 보고 나눈다', () => {
		const rows: RawRow[] = [];
		for (const q of [1, 2, 3, 4]) rows.push(asset('CFS', 2025, codeOf(q), 100));
		// 손익은 3개월과 누계를 따로 싣는다(DART 규약). Σ(20·150·350)=520 은 연간 540 의 1.05배에 못 미친다.
		for (const q of [1, 2, 3]) rows.push({ ...flow('IS', 'ifrs-full_Revenue', '매출액', 2025, q, 100e8), thstrm_add_amount: q * 100e8 });
		[20, 150, 350, 540].forEach((v, i) => rows.push(flow('CF', CFO, '영업활동현금흐름', 2025, i + 1, v * 1e8)));

		const bundle = bundleFromRows(rows);
		const periods = bundle?.views.quarter?.periods ?? [];
		const cfo = stmt(bundle, 'CF', 'cfOperating');
		const at = (p: string) => cfo[periods.indexOf(p)];
		expect(at('25Q2')).toBeCloseTo(at('25Q1')! * (130 / 20), 6);
		expect(at('25Q3')).toBeCloseTo(at('25Q1')! * (200 / 20), 6);
		expect(at('25Q4')).toBeCloseTo(at('25Q1')! * (190 / 20), 6);
	});

	it('누계 칸이 없는 파일(EDGAR)의 분기 영업CF 는 그대로 분기 값으로 둔다', () => {
		const rows: RawRow[] = [];
		for (const q of [1, 2, 3, 4]) rows.push(asset('CFS', 2025, codeOf(q), 100));
		for (const q of [1, 2]) rows.push(asset('CFS', 2026, codeOf(q), 100));
		[30, 24, 28, 111].forEach((v, i) => rows.push(flow('CF', CFO, 'Operating cash flow', 2025, i + 1, v * 1e8, 'USD')));
		[54, 29].forEach((v, i) => rows.push(flow('CF', CFO, 'Operating cash flow', 2026, i + 1, v * 1e8, 'USD')));

		const bundle = bundleFromRows(rows);
		const periods = bundle?.views.quarter?.periods ?? [];
		const cfo = stmt(bundle, 'CF', 'cfOperating');
		const at = (p: string) => cfo[periods.indexOf(p)];
		expect(at('25Q2')).toBeCloseTo(at('25Q1')! * (24 / 30), 6);
		expect(at('25Q4')).toBeCloseTo(at('25Q1')! * (29 / 30), 6);
		expect(at('26Q2')).toBeCloseTo(at('26Q1')! * (29 / 54), 6);
	});

	it('설비투자를 음수로 공시한 회사도 영업현금흐름에서 뺀다', () => {
		const CAPEX = 'ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities';
		const rows = [1, 2].flatMap((q) => [
			{ ...flow('IS', 'ifrs-full_Revenue', '매출액', 2026, q, 100e8), thstrm_add_amount: q * 100e8 },
			flow('CF', CFO, '영업활동현금흐름', 2026, q, q * 30e8),
			flow('CF', CAPEX, '유형자산의 취득', 2026, q, q * -10e8)
		]);
		const card = bundleFromRows(rows)?.views.quarter?.cards.find((c) => c.key === 'fcfTrend');
		expect(card?.series[0]?.data).toEqual([0.002, 0.002]);
	});

	it('판관비 합계 행이 없으면 판매비와 일반관리비를 더한다', () => {
		const rows: RawRow[] = [
			asset('CFS', 2025, '11013', 100),
			flow('IS', 'ifrs-full_SellingExpense', '판매비', 2025, 1, 120e8),
			flow('IS', 'ifrs-full_GeneralAndAdministrativeExpense', '일반관리비', 2025, 1, 40e8)
		];
		const bundle = bundleFromRows(rows);
		const sga = stmt(bundle, 'IS', 'sga');
		const rev = bundleFromRows([asset('CFS', 2025, '11013', 100), flow('IS', 'ifrs-full_SellingGeneralAndAdministrativeExpense', '판매비와관리비', 2025, 1, 160e8)]);
		expect(sga.at(-1)).not.toBeNull();
		expect(sga.at(-1)).toBe(stmt(rev, 'IS', 'sga').at(-1));
	});
});


it.each(fixture.dartCfsMillions)('공시 원문 연결 당기 누적액과 터미널 및 분기 재무표 대조 $code $year', ({ code, year, receipts, operating }) => {
	const cash = receipts.map((rcept_no, i) => ({
		...fixture.base, ...fixture.quarters[i + 1], bsns_year: year, rcept_no, thstrm_amount: operating[i]! * 1e6
	}));
	const assets = [1, 2, 3].map(q => asset('CFS', Number(year), codeOf(q), 1e10));
	for (const input of [cash, [...cash].reverse()]) {
		const rows = [...assets, ...input];
		const bundle = bundleFromRows(rows, 'CFS', 'KRW');
		const report = buildQuarterlyFromRows(code, rows);
		expect(stmt(bundle, 'CF', 'cfOperating').at(-1)).toBeCloseTo(operating[2]! / 1e6, 8);
		expect(report?.cf.find(r => r.key === 'cfOperating')?.values.at(-1)).toBeCloseTo(operating[2]! / 100, 4);
	}
});

it.each(fixture.cases)('터미널과 기업 재무표의 분기 금액 및 보류 일치 $name', ({ rows, expected }) => {
	// 원본 시험 금액을 억원 단위로 확대해 화면 표시 정밀도에 의한 반올림을 방지한다.
	const cash = rows.map(([q, amount, extra]) => ({
		...fixture.base, ...fixture.quarters[q - 1], thstrm_amount: amount == null ? null : amount * 1e8, ...extra
	}));
	const assets = [1, 2, 3, 4].map((q) => asset('CFS', 2025, codeOf(q), 1e10));
	for (const input of [cash, [...cash].reverse()]) {
		const full = [...assets, ...input];
		const bundle = bundleFromRows(full, 'CFS', 'KRW');
		const company = buildQuarterlyFromRows('005930', full);
		expect(stmt(bundle, 'CF', 'cfOperating')).toEqual(expected.map((v) => v == null ? null : v / 1e4));
		expect(stmt(bundle, 'CF', 'capex')).toEqual([null, null, null, null]);
		expect(company?.cf.find((r) => r.key === 'cfOperating')?.values).toEqual(expected);
	}
});

describe('회계기간과 원금액 보존', () => {
	const income = (year: number, q: number, n: number) => flow('IS', 'dart_OperatingIncomeLoss', '영업이익', year, q, n * 1e6);

	it('전년 동기는 행 위치와 화면 범위에 의존하지 않는다', () => {
		const rows = [income(2023, 4, 300), income(2024, 1, 100), income(2024, 3, 120), income(2024, 4, 480), income(2025, 1, 150)];
		expect(bundleFromRows(rows)?.views.quarter?.opYoy.at(-1)).toBe(50);
		expect(bundleFromRows(rows.filter((_, i) => i !== 1))?.views.quarter?.opYoy.at(-1)).toBeNull();
		const years = Array.from({ length: 25 }, (_, i) => income(2000 + i, 4, 100 + i));
		expect(bundleFromRows(years)?.views.annual?.opYoy[0]).toBe(1);
		expect(bundleFromRows([years[0]!, years[2]!])?.views.annual?.opYoy.at(-1)).toBeNull();
	});

	it('동일 기간의 영업이익 표준계정 금액 충돌은 정렬 순서와 관계없이 보류한다', () => {
		const a = income(2024, 1, 100);
		const b = { ...income(2024, 1, 200), account_id: 'ifrs-full_ProfitLossFromOperatingActivities' };
		for (const input of [[a, b], [b, a]]) {
			const rows = [...input, asset('CFS', 2024, codeOf(1), 1e9)];
			expect(stmt(bundleFromRows(rows), 'IS', 'operatingIncome')).toEqual([null]);
		}
		expect(stmt(bundleFromRows([a, { ...b, thstrm_amount: a.thstrm_amount }]), 'IS', 'operatingIncome')).toEqual([0.0001]);
	});

	it('검증한 표준계정만 비교하고 표시 명칭이 유사한 다른 이익은 제외한다', () => {
		const op = { ...income(2023, 3, 1953108), account_id: 'ifrs-full_ProfitLossFromOperatingActivities', thstrm_add_amount: 6131146e6 };
		const year = income(2023, 4, 6435319);
		const other = { ...op, account_nm: '신용손실충당금 반영전 영업이익', account_id: '-표준계정코드 미사용-' };
		for (const rows of [[op, year], [year, op]]) {
			expect(stmt(bundleFromRows(rows), 'IS', 'operatingIncome')).toEqual([1.953108, 0.304173]);
			expect(buildQuarterlyFromRows('105560', rows)?.is.find(r => r.key === 'operatingIncome')?.values.at(-1)).toBe(3041.73);
		}
		expect(stmt(bundleFromRows([other, year, asset('CFS', 2023, codeOf(3), 1e9)]), 'IS', 'operatingIncome').at(-1)).toBeNull();
		expect(stmt(bundleFromRows([{ ...op, account_nm: other.account_nm }, year]), 'IS', 'operatingIncome').at(-1)).toBeNull();
		const dup = { ...asset('CFS', 2024, codeOf(1), 1e9), ord: 3 };
		for (const input of [[dup, { ...dup, thstrm_amount: 2e9 }], [{ ...dup, thstrm_amount: 2e9 }, dup]]) {
			const result = bundleFromRows([income(2024, 1, 1), ...input]);
			expect(result?.views.quarter?.statements.BS.find(r => r.key === 'assets')?.values).toEqual([null]);
		}
	});

	it.each([null, 0, 1, -1])('FCF 차감 이후 배당 원금액 %s의 존재 여부를 구분한다', (dividend) => {
		const rows = [
			flow('CF', 'ifrs-full_CashFlowsFromUsedInOperatingActivities', '영업활동현금흐름', 2025, 1, 1400e6),
			flow('CF', 'dart_PurchaseOfPropertyPlantAndEquipment', '유형자산취득', 2025, 1, 1300e6)
		];
		if (dividend != null) rows.push(flow('CF', 'ifrs-full_DividendsPaidClassifiedAsFinancingActivities', '배당금지급', 2025, 1, dividend * 1e6));
		const view = bundleFromRows(rows)!.views.quarter!;
		const steps = view.tabCards.cashflow.find(c => c.key === 'cashBridge')!.steps!;
		expect(steps.find(s => s.name === 'FCF')?.value).toBe(0.0001);
		expect(steps.find(s => s.name === 'FCF')?.value).toBe(view.cards.find(c => c.key === 'fcfTrend')!.series[0]!.data[0]);
		expect(steps.find(s => s.name === '잔여')?.value).toBe(dividend == null ? undefined : (100 - Math.abs(dividend)) / 1e6);
	});
});

describe('DART 연결 영업이익 원문 대조', () => {
	const id = 'dart_OperatingIncomeLoss';

	it('단독액과 누적액이 확인된 연도는 각 분기를 직접 검산한다', async () => {
		const root = new URL('../../../../../../../tests/fixtures/dart/finance/', import.meta.url);
		const amount = (v: unknown) => String(v ?? '').trim() ? Number(String(v).replaceAll(',', '')) : NaN;
		let compared = 0;
		for (const name of readdirSync(root).filter(n => n.endsWith('.parquet'))) {
			const raw = await readParquetWholeFile<RawRow>(name, {
				fetchFn: async () => new Response(new Uint8Array(readFileSync(new URL(name, root))))
			});
			const profits = raw!.filter(r => r.fs_div === 'CFS' && r.currency === 'KRW'
				&& r.account_id === id && r.account_detail === '-' && (r.sj_div === 'IS' || r.sj_div === 'CIS'));
			const kind = profits.some(r => r.sj_div === 'IS') ? 'IS' : 'CIS';
			for (const year of new Set(profits.map(r => r.bsns_year))) {
				const rows = profits.filter(r => r.bsns_year === year && r.sj_div === kind);
				if (rows.length !== 4 || new Set(rows.map(r => r.rcept_no)).size !== 4) continue;
				const reported = [1, 2, 3, 4].map(q => rows.find(r => r.reprt_code === codeOf(q)));
				const values = reported.map(r => amount(r?.thstrm_amount));
				if (!values.every(Number.isFinite)) continue;
				const ytd = reported.slice(0, 3).map(r => amount(r?.thstrm_add_amount));
				if (ytd.some((v, i) => v !== values.slice(0, i + 1).reduce((sum, n) => sum + n, 0))) continue;
				const expected = [...values.slice(0, 3), values[3]! - ytd[2]!];
				const label = name + ' ' + year;
				const terminal = bundleFromRows(rows, 'CFS', 'KRW');
				const company = buildQuarterlyFromRows(name.split('.')[0]!, rows);
				// 앞의 네 분기는 이 보고서에 함께 공시된 전년 동기 금액이다.
				expect(stmt(terminal, 'IS', 'operatingIncome').slice(-4), label).toEqual(expected.map(v => +(v / 1e12).toFixed(12)));
				expect(company?.is.find(r => r.key === 'operatingIncome')?.values.slice(-4), label)
					.toEqual(expected.map(v => +(v / 1e8).toFixed(4)));
				compared += 4;
			}
		}
		expect(compared).toBeGreaterThanOrEqual(476);
	}, 30000);

	it('4분기 적자와 다음 해 3분기까지의 합계를 검산하고 분기 누락 시 합산을 보류한다', () => {
		const rows = [40, 35, 25, 90, -5, 15, 20].map((n, i) => ({
			...flow('IS', id, '영업이익', i < 4 ? 2025 : 2026, i % 4 + 1, n * 1e8),
			thstrm_add_amount: i === 3 ? null : [40, 75, 100, 0, -5, 10, 30][i]! * 1e8
		}));
		const bundle = bundleFromRows([...rows].reverse(), 'CFS', 'KRW');
		expect(stmt(bundle, 'IS', 'operatingIncome')).toEqual([0.004, 0.0035, 0.0025, -0.001, -0.0005, 0.0015, 0.002]);
		expect(bundle?.views.ttm?.statements.IS.find(r => r.key === 'operatingIncome')?.values.at(-1)).toBe(0.002);
		expect(stmt(bundleFromRows(rows.slice(0, 3)), 'IS', 'operatingIncome')).toEqual([0.004, 0.0035, 0.0025]);
		const gap = bundleFromRows(rows.filter((_, i) => i !== 2), 'CFS', 'KRW');
		expect(stmt(gap, 'IS', 'operatingIncome')[2]).toBeNull();
		expect(gap?.views.ttm?.statements.IS.find(r => r.key === 'operatingIncome')?.values.at(-1) ?? null).toBeNull();
	});
});

describe('최근 12개월 지표는 산업지도·스캔과 같은 기준이다', () => {
	const REVENUE = 'ifrs-full_Revenue', NET = 'ifrs-full_ProfitLoss', OWNERS = 'ifrs-full_ProfitLossAttributableToOwnersOfParent';
	const at = (series: (number | null)[] | undefined) => series?.at(-1) ?? null;
	const ratioOf = (bundle: ReturnType<typeof bundleFromRows>, mode: 'quarter' | 'ttm', key: string) =>
		at(bundle?.views[mode]?.ratios.find((r) => r.key === key)?.values);
	// 2025년 3분기 누적 700·연간 1,000, 2026년 3분기 석 달 400·누적 950(1·2분기를 재작성해 석 달의 합 900과 다르다)
	const year = (id: string, nm: string, scale: number): RawRow[] =>
		([[2025, 3, 250, 700], [2025, 4, 1000, null], [2026, 1, 240, 240], [2026, 2, 260, 500], [2026, 3, 400, 950]] as const).map(
			([y, q, amount, ytd]) => ({ ...flow('IS', id, nm, y, q, amount * scale), thstrm_add_amount: ytd == null ? null : ytd * scale })
		);
	const balance = (id: string, nm: string, amount: number): RawRow[] =>
		[[2025, 3], [2025, 4], [2026, 1], [2026, 2], [2026, 3]].map(([y, q]) => ({ ...asset('CFS', y!, codeOf(q!), amount), account_id: id, account_nm: nm }));
	const rows = [
		...year(REVENUE, '매출액', 1e9),
		...year(NET, '당기순이익', 1e8),
		...year(OWNERS, '지배기업의 소유주에게 귀속되는 당기순이익', 6e7),
		...balance('ifrs-full_Assets', '자산총계', 2e12),
		...balance('ifrs-full_Equity', '자본총계', 1e12),
		...balance('ifrs-full_EquityAttributableToOwnersOfParent', '지배기업 소유주지분', 5e11)
	];

	it('당해 누적 + 직전 연간 - 전년 동기 누적으로 계산한다', () => {
		const ttm = bundleFromRows(rows, 'CFS', 'KRW')?.views.ttm;
		expect(at(ttm?.statements.IS.find((r) => r.key === 'revenue')?.values)).toBe(1.25);
	});

	it('ROE 는 지배주주 순이익 ÷ 지배주주지분이고 분기 모드에서도 12개월이다', () => {
		const bundle = bundleFromRows(rows, 'CFS', 'KRW');
		expect(ratioOf(bundle, 'ttm', 'roe')).toBe(15); // 75 ÷ 500
		expect(ratioOf(bundle, 'quarter', 'roe')).toBe(15);
		expect(ratioOf(bundle, 'quarter', 'npm')).toBe(10); // 이익률은 분기 모드에서 그 분기의 값이다
	});

	it('지배주주를 구분하지 않는 회사만 전체 금액을 사용한다', () => {
		const single = rows.filter((r) => r.account_id !== OWNERS && r.account_id !== 'ifrs-full_EquityAttributableToOwnersOfParent');
		expect(ratioOf(bundleFromRows(single, 'CFS', 'KRW'), 'ttm', 'roe')).toBe(12.5); // 125 ÷ 1,000
		// 지배주주순이익의 12개월 합계가 없으면 분자와 분모를 모두 전체 금액으로 계산한다. 산업지도와 같은 값이다.
		const partial = rows.filter((r) => r.account_id !== OWNERS || r.bsns_year !== 2025);
		expect(ratioOf(bundleFromRows(partial, 'CFS', 'KRW'), 'ttm', 'roe')).toBe(12.5);
	});

	it('지배주주순이익을 포괄손익계산서에만 적은 회사도 지배주주 몫으로 계산한다', () => {
		const moved = rows.map((r) => (r.account_id === OWNERS ? { ...r, sj_div: 'CIS' } : r)); // 호전실업
		expect(ratioOf(bundleFromRows(moved, 'CFS', 'KRW'), 'ttm', 'roe')).toBe(15);
	});

	it('올해 상장한 회사는 보고서에 함께 공시된 전년 동기 금액으로 계산한다', () => {
		// 덕양에너젠(2026년 상장)의 연결 매출. 2025년 분기보고서가 없어 최근 12개월과 전년 대비가 비어 있었다.
		const filed = [[2025, 4, '171000000000', null, '137370488463', null, null], [2026, 3, '42097239000', '114327220998', null, '39231279725', '104719806557']] as const;
		const listed = filed.map(([y, q, amount, ytd, before, beforeQuarter, beforeYtd]) => ({
			...flow('IS', REVENUE, '매출액', y, q, 0), thstrm_amount: amount, thstrm_add_amount: ytd,
			frmtrm_amount: before, frmtrm_q_amount: beforeQuarter, frmtrm_add_amount: beforeYtd
		}));
		const bundle = bundleFromRows(listed, 'CFS', 'KRW');
		expect(bundle?.views.quarter?.periods).toEqual(['24Q4', '25Q3', '25Q4', '26Q3']);
		expect(at(bundle?.views.ttm?.statements.IS.find((r) => r.key === 'revenue')?.values)).toBe(0.180607414441); // 1,143 + 1,710 - 1,047억
		expect(stmt(bundle, 'IS', 'revenue')[1]).toBe(0.039231279725);
	});

	it('사업보고서와 같은 기준의 누적을 빼고, 전년 대비는 같은 보고서의 두 금액을 비교한다', () => {
		// 삼성바이오로직스(억 원). 2025년 11월 분할한 사업을 사업보고서부터 제외하고 2026년 보고서에서 2025년 분기 금액을 재작성했다.
		const filed: [number, number, number, number | null, (number | null)?, number?][] = [
			[2024, 1, 9469, 9469], [2024, 2, 11569, 21038], [2024, 3, 11871, 32909], [2024, 4, 45473, null],
			[2025, 1, 12983, 12983, 9469, 9469], [2025, 2, 12899, 25882, 11569, 21038], [2025, 3, 16602, 42484, 11871, 32909],
			[2025, 4, 45570, null, 34971], [2026, 1, 12571, 12571, 9995, 9995], [2026, 2, 13209, 25780, 10142, 20138], [2026, 3, 14903, 40684, 12575, 32713]
		];
		const won = (v: number | null | undefined) => (v == null ? null : v * 1e8);
		const split = filed.map(([y, q, amount, ytd, before, beforeYtd]) => ({
			...flow('IS', REVENUE, '매출액', y, q, amount * 1e8), thstrm_add_amount: won(ytd),
			frmtrm_amount: q === 4 ? won(before) : null, frmtrm_q_amount: q === 4 ? null : won(before), frmtrm_add_amount: won(beforeYtd)
		}));
		const bundle = bundleFromRows(split, 'CFS', 'KRW');
		const row = (mode: 'quarter' | 'ttm' | 'annual') => bundle!.views[mode]!.statements.IS.find((r) => r.key === 'revenue')!;
		// 2024년 4분기~2026년 3분기. 마지막은 40,684 + 45,570 - 32,713이다. 원래 누적을 빼면 4.377조 원이 된다.
		expect(row('ttm').values).toEqual([4.5473, 4.8987, 5.0317, 5.5048, 4.557, 4.8146, 5.1212, 5.3541]);
		expect(row('quarter').values).toEqual([0.9469, 1.1569, 1.1871, 1.2564, 0.9995, 1.0142, 1.2575, 1.2857, 1.2571, 1.3209, 1.4903]);
		// 2025년 4분기는 같은 기준의 전년 4분기 금액이 공시되지 않아 비운다. 2025년 3분기는 그 보고서의 두 금액을 비교한다.
		expect(row('quarter').yoy).toEqual([null, null, null, null, 37.1, 11.5, 39.9, null, 25.8, 30.2, 18.5]);
		expect([row('annual').values, row('annual').yoy]).toEqual([[3.4971, 4.557], [null, 30.3]]);
		// 2026년 12개월은 분할한 사업을 제외한 금액이고 1년 전 12개월은 포함한 금액이다. 그대로 비교하면 -2.7%가 된다.
		expect(row('ttm').yoy).toEqual([null, null, null, null, 30.3, null, null, null]);
		expect(bundle!.views.quarter!.tabCards.profitability.find((c) => c.key === 'seasonality')?.heat?.yoy[1]).toEqual([37.1, 11.5, 39.9, null]);
		expect(buildQuarterlyFromRows('207940', split)?.is[0]).toMatchObject({ values: [12564, 9995, 10142, 12575, 12857, 12571, 13209, 14903], before: 12575, growth: 18.5 });
		expect(buildAnnualFromRows('207940', split)?.is[0]).toMatchObject({ values: [45570, 34971], before: 34971, growth: 30.3 });
	});

	type Filed = [year: number, q: number, amount: number, ytd: number | null, before?: number | null, beforeYtd?: number];
	const filedRows = (id: string, nm: string, filed: Filed[], scope = 'CFS'): RawRow[] => filed.map(([y, q, amount, ytd, before, beforeYtd]) => ({
		...flow('IS', id, nm, y, q, amount), fs_div: scope, thstrm_add_amount: ytd,
		frmtrm_amount: q === 4 ? before : null, frmtrm_q_amount: q === 4 ? null : before, frmtrm_add_amount: beforeYtd
	}));
	const OPERATING = 'dart_OperatingIncomeLoss';

	it('재작성한 회사의 매출과 영업이익은 같은 기준의 누적을 뺀다', () => {
		const company = [
			...filedRows(REVENUE, '매출액', [
				[2024, 3, 1124705358457, 3450494995192], [2024, 4, 4488280532801, null], [2025, 3, 963433675914, 2846301364027, 1124705358457, 3450494995192],
				[2025, 4, 3235721337340, null, 3810134357114], [2026, 3, 1052227250862, 3015458335742, 794320096760, 2355094967206]
			]),
			...filedRows(OPERATING, '영업이익', [
				[2024, 3, 56859923731, 176260568867], [2024, 4, 130320128409, null], [2025, 3, -55756085788, -107519083851, 56859923731, 176260568867],
				[2025, 4, -147853720731, null, 51103013034], [2026, 3, 61925771570, 128225689794, -70049462619, -157726239282]
			])
		];
		const income = bundleFromRows(company, 'CFS', 'KRW')?.views.ttm?.statements.IS;
		expect(at(income?.find((r) => r.key === 'revenue')?.values)).toBe(3.896084705876);
		expect(at(income?.find((r) => r.key === 'operatingIncome')?.values)).toBe(0.138098208345);
	});

	it('사업보고서 다음에 재작성한 회사는 원래 누적을 빼고, 당해 누적보다 작은 12개월 매출은 비운다', () => {
		const revenue = (rows: Filed[], nm = '매출액') => at(bundleFromRows(filedRows(nm === '매출' ? '-표준계정코드 미사용-' : REVENUE, nm, rows), 'CFS', 'KRW')?.views.ttm?.statements.IS.find((r) => r.key === 'revenue')?.values);
		const restated: Filed[] = [
			[2024, 3, 7180e6, 18810e6, 8190e6, 20940e6], [2024, 4, 21740e6, null, 19480e6], [2025, 1, 4330e6, 4330e6, 3640e6, 3640e6], [2025, 3, 4470e6, 14260e6, 5530e6, 13840e6],
			[2025, 4, 18900e6, null, 21740e6], [2026, 1, 6240e6, 6240e6, 4330e6, 4330e6], [2026, 3, 2350e6, 10490e6, 3590e6, 11670e6]
		];
		expect(revenue(restated)).toBe(0.01513); // 한국첨단솔루션: 10,490 + 18,900 - 14,260
		expect(revenue(restated, '매출')).toBe(0.01513);
		expect(revenue([[2025, 3, 4260e6, 13360e6, 5010e6, 17120e6], [2025, 4, 12340e6, null, 22200e6], [2026, 3, 6740e6, 20260e6, 4260e6, 13360e6]])).toBeNull(); // THE E&M
	});

	it('지배주주순이익을 표준계정코드 없이 적은 회사는 비지배지분과 합쳐 당기순이익이 되는 금액을 사용한다', () => {
		const unused = '-표준계정코드 미사용-';
		const owned = ([[2025, 3, 1634311523, 1632220867, 2090656, 2037864998, 2122053], [2025, 4, 3629261620, -41051290, 3670312910, 347490576, 3670057198], [2026, 3, 9418401, 143859532, -134441131, 87860412, -139637735]] as const).flatMap(
			([y, q, net, owners, minority, ownersTotal, minorityTotal]) => ([[NET, '당기순이익', net], [unused, '비지배지분', minorityTotal], [unused, '지배기업소유지분', ownersTotal], [unused, '지배기업소유지분', owners], [unused, '비지배지분', minority]] as const).map(
				([id, nm, amount], ord) => ({ ...flow('IS', id, nm, y, q, amount), ord, thstrm_add_amount: q === 4 ? null : amount })
			)
		);
		const equity = [...balance('ifrs-full_Equity', '자본총계', 138601234385), ...balance('ifrs-full_EquityAttributableToOwnersOfParent', '지배기업 소유주지분', 71719714740)];
		expect(ratioOf(bundleFromRows([...owned, ...equity], 'CFS', 'KRW'), 'quarter', 'roe')).toBe(-2.1); // (1.44 - 0.41 - 16.32) ÷ 717.2억
	});

	it('올해 처음 연결재무제표를 작성한 회사는 과거 기간의 별도재무제표 금액으로 계산한다', () => {
		const separate = filedRows(REVENUE, '매출액', [[2025, 3, 40913366212, 124031870892], [2025, 4, 170052787103, null, 161872958430], [2026, 3, 50225048578, 141167199258, 40913366212, 124031870892]], 'OFS');
		const company = [...separate, ...separate.slice(2).map((r) => ({ ...r, fs_div: 'CFS' }))];
		const bundle = bundleFromRows(company, undefined, 'KRW');
		expect(bundle?.scope).toBe('CFS');
		expect(at(bundle?.views.ttm?.statements.IS.find((r) => r.key === 'revenue')?.values)).toBe(0.187188115469);
		expect([buildAnnualFromRows('200670', company)?.scope, buildQuarterlyFromRows('200670', company)?.scope]).toEqual(['OFS', 'CFS']);
		const net = filedRows(NET, '당기순이익', [[2025, 3, 300, 700], [2025, 4, 1000, null]], 'OFS');
		const latest = [...filedRows(NET, '당기순이익', [[2026, 3, 300, 900]]), ...filedRows(OWNERS, '지배기업의 소유주에게 귀속되는 당기순이익', [[2026, 3, 200, 600]])];
		const equity = [...balance('ifrs-full_Equity', '자본총계', 9000), ...balance('ifrs-full_EquityAttributableToOwnersOfParent', '지배기업 소유주지분', 6000)].filter((r) => r.bsns_year === 2026 && r.reprt_code === codeOf(3));
		expect(ratioOf(bundleFromRows([...net, ...latest, ...equity], undefined, 'KRW'), 'quarter', 'roe')).toBe(15); // (600 + 1,000 - 700) ÷ 6,000
	});

	it('금액의 단위를 잘못 제출한 보고서를 제외한다', () => {
		const report = (q: number, unit: number) => [asset('CFS', 2024, codeOf(q), 1.6e11 * unit), { ...flow('IS', REVENUE, '매출액', 2024, q, 2e10 * unit), thstrm_add_amount: 2e10 * q * unit }];
		const values = (unit: number) => bundleFromRows([...report(1, 1), ...report(2, unit), ...report(3, 1)], 'CFS', 'KRW')?.views.quarter?.statements.IS.find((r) => r.key === 'revenue')?.values;
		expect([values(1), values(1000)]).toEqual([[0.02, 0.02, 0.02], [0.02, 0.02]]);
	});

	it('취득액을 음수로 공시한 회사도 12개월 합계를 양수로 계산한다', () => {
		const CAPEX = 'ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities';
		const spent = ([[2025, 3, 700], [2025, 4, 1000], [2026, 3, 900]] as const).map(([y, q, amount]) => flow('CF', CAPEX, '유형자산의 취득', y, q, -amount * 1e9));
		const ttm = bundleFromRows([...rows, ...spent], 'CFS', 'KRW')?.views.ttm;
		expect(at(ttm?.statements.CF.find((r) => r.key === 'capex')?.values)).toBe(1.2); // 900 + 1,000 - 700
	});

	it('부채총계를 0으로 제출한 분기의 부채비율은 비운다', () => {
		const zero = [...rows, ...balance('ifrs-full_Liabilities', '부채총계', 1e12)].map((r) =>
			r.account_id === 'ifrs-full_Liabilities' && r.bsns_year === 2026 && r.reprt_code === codeOf(3) ? { ...r, thstrm_amount: '0' } : r);
		const debt = bundleFromRows(zero, 'CFS', 'KRW')?.views.quarter?.ratios.find((r) => r.key === 'debtRatio')?.values;
		expect(debt?.slice(-2)).toEqual([100, null]);
	});

	it('전년 같은 분기 보고서가 없으면 다른 분기로 대체하지 않는다', () => {
		const gap = rows.filter((r) => r.bsns_year !== 2025 || r.reprt_code !== codeOf(3));
		expect(ratioOf(bundleFromRows(gap, 'CFS', 'KRW'), 'quarter', 'roe')).toBeNull();
	});
});

describe('12월 결산이 아닌 회사', () => {
	// 신영증권(3월 결산) 연결 매출(억 원)과 접수번호. bsns_year 는 보고 기간이 끝난 해다.
	const filed = [
		[2025, 1, 70, 70, '20250807000275'], [2025, 2, 60, 130, '20251107000306'], [2025, 3, 50, 180, '20260213002177'],
		[2025, 4, 200, null, '20250829000681'], [2026, 4, 240, null, '20260611000685'], [2026, 2, 90, 170, '20261109000267']
	] as const;
	const rows: RawRow[] = filed.map(([y, q, amount, ytd, no]) => ({
		...flow('IS', 'ifrs-full_Revenue', '매출액', y, q, amount * 1e8), rcept_no: no, thstrm_add_amount: ytd == null ? null : ytd * 1e8
	}));
	const of = (bundle: ReturnType<typeof bundleFromRows>, mode: 'quarter' | 'ttm') =>
		Object.fromEntries(bundle!.views[mode]!.periods.map((p, i) => [p, bundle!.views[mode]!.statements.IS.find((r) => r.key === 'revenue')!.values[i]]));

	it('기간이 끝난 순서로 배열하고 달력 분기로 표시한다', () => {
		const bundle = bundleFromRows(rows, 'CFS', 'KRW');
		expect(of(bundle, 'quarter')).toEqual({ '25Q1': null, '25Q2': 0.007, '25Q3': 0.006, '25Q4': 0.005, '26Q1': 0.006, '26Q3': 0.009 });
		expect(of(bundle, 'ttm')['26Q3']).toBe(0.028); // 170 + 240 - 130. 반기 누적 + 직전 연간 - 전년 반기 누적
		expect(bundle?.views.annual?.periods).toEqual(['FY25', 'FY26']);
	});

	it('결산월을 바꾼 회사는 바꾸기 전의 보고서를 제외한다', () => {
		const old = [[2021, 1, 10, 10, '20210517000001'], [2021, 4, 40, null, '20220318000001']] as const; // 12월 결산이던 해
		const bundle = bundleFromRows([...rows, ...old.map(([y, q, amount, ytd, no]) => ({
			...flow('IS', 'ifrs-full_Revenue', '매출액', y, q, amount * 1e8), rcept_no: no, thstrm_add_amount: ytd == null ? null : ytd * 1e8
		}))], 'CFS', 'KRW');
		expect(bundle?.views.quarter?.periods[0]).toBe('25Q1');
	});

	const report = (year: number, q: number, term: number, filedAt: string) =>
		({ ...flow('IS', 'ifrs-full_Revenue', '매출액', year, q, 1e10), thstrm_nm: `제 ${term} 기`, rcept_no: `${filedAt}000001` });

	it('12월 결산으로 바꾼 해까지의 보고서를 제외한다', () => {
		// 아시아종묘. 2024년까지 9월에 결산했고, 2025년 사업보고서는 10~12월 석 달 금액이다.
		const moved = bundleFromRows([
			report(2023, 4, 20, '20231221'), report(2024, 4, 21, '20241224'), report(2025, 2, 22, '20250527'), report(2025, 4, 23, '20260320'),
			report(2026, 1, 24, '20260515'), report(2026, 2, 24, '20260814'), report(2026, 3, 24, '20261116')
		], 'CFS', 'KRW');
		expect(moved?.views.annual).toBeNull();
		expect(moved?.views.quarter?.periods).toEqual(['26Q1', '26Q2', '26Q3']);
	});

	it('한 해에 두 번 이상 결산하는 리츠는 연간 금액으로 계산하지 않는다', () => {
		const filedAt = { half: [['20251202', 15], ['20261127', 17]], quarter: [['20250312', 15], ['20260311', 19], ['20261209', 22]] } as const; // 신한알파리츠, SK리츠
		for (const reports of Object.values(filedAt)) {
			const rows = reports.map(([day, term], i) => report(2026 - (reports.length - 1 - i), 4, term, day));
			expect(bundleFromRows(rows, 'CFS', 'KRW')).toBeNull();
		}
	});
});

describe('계정명으로 찾는 계정', () => {
	const unused = '-표준계정코드 미사용-';
	const only = (sj: 'IS' | 'CF', id: string, nm: string, key: string) =>
		stmt(bundleFromRows([asset('CFS', 2026, '11013', 1e12), flow(sj, id, nm, 2026, 1, 5e12)], 'CFS', 'KRW'), sj, key).at(-1) ?? null;

	it.each([
		['IS', 'ifrs-full_InvestmentIncome', '투자영업수익', 'revenue'],
		['IS', 'dart_OperatingIncomeInsurance', '보험영업수익', 'revenue'],
		['IS', 'ifrs-full_ProfitLossBeforeTax', '법인세비용차감전순이익(손실)', 'netIncome'],
		['IS', 'ifrs-full_ProfitLossBeforeTax', '법인세비용차감전순이익(손실)', 'incomeTax'],
		['CF', unused, '영업활동으로 인한 자산 부채의 변동', 'cfOperating']
	] as const)('%s %s %s 는 %s 가 아니다', (sj, id, nm, key) => {
		expect(only(sj, id, nm, key)).toBeNull();
	});

	it.each([
		['IS', 'Ⅰ. 매출액', 'revenue'],
		['IS', '수익(매출액)', 'revenue'],
		['IS', '연결 분기순이익(손실)', 'netIncome'],
		['CF', '영업활동으로 인한 순현금흐름', 'cfOperating'],
		['CF', '투자활동으로부터의 순현금유출', 'cfInvesting']
	] as const)('%s %s 는 %s 다', (sj, nm, key) => {
		expect(only(sj, unused, nm, key)).toBe(5);
	});
});
