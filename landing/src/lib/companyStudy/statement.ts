// 한 회사의 분기별 금액입니다. 터미널, 기업 페이지와 같은 기간 계산(periods.ts)을 사용하며 모든 회사에 같은 항목을 사용합니다.
import type { Num } from '@dartlab/ui-contracts';
import { isStock, Q_BY_CODE, type FinanceScope, type RawRow } from '@dartlab/ui-runtime/data/finance/accounts';
import { financePeriods } from '@dartlab/ui-runtime/data/finance/periods';

/** 늘어나면 영업활동에서 현금이 나가는 자산과, 줄어들면 현금이 나가는 부채입니다. */
export const WORKING = { assets: ['receivables', 'contractAssets', 'leaseReceivables', 'longLeaseReceivables', 'inventories', 'advancesPaid'], debts: ['payables', 'contractLiabilities', 'advancesReceived', 'otherPayables'] } as const;
/** 은행, 보험, 증권에만 있는 영업이익의 항목입니다. */
const FINANCIAL = ['netInterest', 'interestIncome', 'interestCosts', 'netFees', 'feeIncome', 'feeCosts', 'insuranceNet', 'investmentNet', 'creditLosses'] as const;
export const ITEMS = [
	'revenue', 'costOfSales', 'sga', 'operatingIncome', 'otherIncome', 'otherCosts', 'otherNet', 'financeIncome', 'financeCosts', 'financeNet',
	'equityNet', 'equityGains', 'equityLosses', 'pretaxIncome', 'incomeTax', 'discontinuedIncome', 'netIncome',
	'cfOperating', 'cfWorkingCapital', 'currentAssets', 'cash', 'equity', ...WORKING.assets, ...WORKING.debts, ...FINANCIAL
] as const;
export type Item = (typeof ITEMS)[number];
/** 금액이 있는 보고서에만 기재하는 항목입니다. 비교하는 두 기간 가운데 한쪽에만 있으면 나머지는 0입니다. */
const SOMETIMES: readonly Item[] = ['otherIncome', 'otherCosts', 'otherNet', 'financeIncome', 'financeCosts', 'financeNet', 'equityNet', 'equityGains', 'equityLosses', 'incomeTax', 'discontinuedIncome'];

/** axis는 달력 분기 이름이며 과거부터 최신 순서입니다. 금액의 단위는 원이고, 손익과 현금흐름은 그 분기의 석 달 금액, 나머지는 분기 말 잔액입니다. */
export interface Ledger {
	axis: string[];
	/** 분기마다 금액을 읽은 보고서의 접수번호입니다. */
	receipts: string[];
	/** 분기마다 금액을 읽은 재무제표의 종류입니다. 종류가 다른 두 분기의 금액은 비교하지 않습니다. */
	scopes: FinanceScope[];
	values: Record<Item, Num[]>;
	/** 1년 전과 같은 기준으로 비교하는 [이번 금액, 1년 전 금액]입니다. 기준이 달라 비교할 수 없으면 null입니다. */
	yearly: Record<Item, ([now: number, before: number] | null)[]>;
	/** 최신 보고서에 기재된 계정 이름입니다. */
	names: Partial<Record<Item, string>>;
}
/** 은행, 보험, 증권은 자산을 유동자산과 비유동자산으로 구분하지 않습니다. */
export const isFinancial = ({ values }: Pick<Ledger, 'values'>) => values.currentAssets.every((amount) => amount == null);

/** 최근 3년의 분기 금액을 계산합니다. */
export function ledgerOf(rows: RawRow[], length = 12): Ledger | null {
	const fin = financePeriods(rows, true);
	const last = fin?.periods.at(-1);
	if (!fin || !last) return null;
	const end = 4 * last.y + last.q - 1;
	const quarters = Array.from({ length }, (_, i) => end - length + 1 + i).map((order) => ({ y: Math.floor(order / 4), q: (order % 4) + 1 }));
	const receipts = new Map<string, string>();
	for (const { bsns_year, reprt_code, rcept_no } of fin.rows) {
		const key = `${bsns_year}-${Q_BY_CODE[String(reprt_code)]}`;
		if (rcept_no && rcept_no > (receipts.get(key) ?? '')) receipts.set(key, rcept_no);
	}
	// 2분기나 3분기 보고서에 처음 기재한 항목은 직전까지 금액이 없으므로 누적 금액이 그 분기의 금액입니다.
	const amount = (item: Item, y: number, q: number) => fin.amount('quarter', item, y, q) ?? (SOMETIMES.includes(item) && (q === 2 || q === 3) && fin.amount('annual', item, y, q - 1) == null ? fin.amount('annual', item, y, q) : null);
	const plain = quarters.some(({ y, q }) => fin.amount('quarter', 'currentAssets', y, q) != null);
	const each = <T>(read: (item: Item, y: number, q: number) => T | null) => Object.fromEntries(ITEMS.map((item) => [item, quarters.map(({ y, q }) => (plain && FINANCIAL.some((one) => one === item) ? null : read(item, y, q)))])) as Record<Item, (T | null)[]>;
	// 계정 이름 앞의 번호를 제거합니다.
	const names = ITEMS.map((item) => [item, fin.accountName(item, last.y, last.q)?.replace(/^\s*(?:\(?\d+\)?[.)]?|[IVXⅠ-Ⅻ]+[.)])\s*/, '').replace(/\s+/g, ' ').trim()] as const).filter(([, name]) => name);
	return {
		axis: quarters.map(({ y, q }) => fin.quarterLabel(y, q)),
		receipts: quarters.map(({ y, q }) => receipts.get(`${y}-${q}`) ?? ''),
		scopes: quarters.map(({ y, q }) => fin.scopeOf(y, q)),
		values: each(amount),
		yearly: each((item, y, q) => {
			const pair = isStock(item) ? null : fin.compared('quarter', item, y, q);
			if (pair || !SOMETIMES.includes(item)) return pair && [pair.now, pair.before];
			const [now, before] = [y, y - 1].map((year) => amount(item, year, q));
			return now == null && before == null ? null : [now ?? 0, before ?? 0];
		}),
		names: Object.fromEntries(names)
	};
}
