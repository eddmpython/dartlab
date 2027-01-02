import { describe, expect, it } from 'vitest';
import { change, josa, openingOf, standing, termsOf, won } from './opening';
import { ITEMS, type Item, type Ledger } from './statement';

/** 금액(억 원)은 [이번 분기, 1년 전, 직전 분기] 순서입니다. 나머지 분기에는 past의 금액을 사용합니다. */
type Amounts = Partial<Record<Item, [now: number, before?: number, last?: number]>>;
function company(amounts: Amounts, { names = {}, past = {}, quarters = 5, scopes }: { names?: Ledger['names']; past?: Partial<Record<Item, number>>; quarters?: number; scopes?: Ledger['scopes'] } = {}): Ledger {
	const at = quarters - 1;
	const all: Amounts = { currentAssets: [100, 100, 100], ...amounts };
	const values = Object.fromEntries(ITEMS.map((item) => [item, Array.from({ length: quarters }, (_, i) => {
		const [now, before, last] = all[item] ?? [];
		const amount = i === at ? now : i === at - 4 ? before : i === at - 1 && last != null ? last : past[item];
		return amount == null ? null : amount * 1e8;
	})])) as Ledger['values'];
	return {
		axis: Array.from({ length: quarters }, (_, i) => `${2026 - Math.floor((at + 1 - i) / 4)}Q${4 - ((at - i) % 4) || 4}`), receipts: [], scopes: scopes ?? Array(quarters).fill('CFS'), names, values,
		yearly: Object.fromEntries(ITEMS.map((item) => [item, values[item].map((now, i) => (now == null || values[item][i - 4] == null ? null : [now, values[item][i - 4]!]))])) as Ledger['yearly']
	};
}
const say = (...args: Parameters<typeof company>) => { const ledger = company(...args), at = ledger.axis.length - 1; return openingOf(ledger, at, at - 4, '1년 전')!; };

describe('첫 화면의 결론', () => {
	it.each<[string, Amounts, string]>([
		['매출과 순이익이 반대로 움직이면 대조합니다', { revenue: [1531, 1000], netIncome: [24, 100] }, '1년 전보다 매출은 53.1% 늘었지만 순이익은 76.0% 줄었습니다.'],
		['같은 방향이고 단위가 같으면 동사를 한 번만 사용합니다', { revenue: [1200, 1000], netIncome: [150, 100] }, '1년 전보다 매출은 20.0%, 순이익은 50.0% 늘었습니다.'],
		['비율과 배수는 나누어 표현합니다', { revenue: [1200, 1000], netIncome: [510, 100] }, '1년 전보다 매출은 20.0% 늘고 순이익도 5.1배로 늘었습니다.'],
		['매출은 순이익과 함께 늘었는데 영업이익만 줄었으면 영업이익과 순이익을 대조합니다', { revenue: [1200, 1000], operatingIncome: [40, 80], netIncome: [110, 100] }, '1년 전보다 영업이익은 50.0% 줄었지만 순이익은 10.0% 늘었습니다.'],
		['매출이 비슷하고 영업손실과 순손실이 반대로 움직여도 두 손실을 대조합니다', { revenue: [1000, 1000], operatingIncome: [-30, -12], netIncome: [-60, -100] }, '1년 전보다 영업손실은 2.5배로 커졌지만 순손실은 40.0% 줄었습니다.'],
		['영업손익이 흑자가 됐으면 비교하는 분기의 적자를 함께 표시합니다', { revenue: [1000, 1000], operatingIncome: [16.6, -5], netIncome: [-86, -10] }, '영업손익은 1년 전 적자에서 16.6억 원 흑자로 돌아섰지만 순손실은 8.6배로 커졌습니다.'],
		['순이익에 비해 매우 적은 영업이익은 결론에 사용하지 않습니다', { revenue: [900, 1000], operatingIncome: [0.9, 0.1], netIncome: [-12, -9.1] }, '1년 전보다 매출은 10.0% 줄고 순손실은 31.9% 커졌습니다.'],
		['적자가 되면 이번 금액을 표시합니다', { revenue: [1112, 1000], netIncome: [-47.6, 65] }, '매출은 1년 전보다 11.2% 늘었지만 순손익은 47.6억 원 적자로 돌아섰습니다.'],
		['매출이 두 배를 넘으면 배수로 표시합니다', { revenue: [2700, 1000], netIncome: [10.3, -5] }, '매출은 1년 전의 2.7배로 늘고 순손익은 10.3억 원 흑자로 돌아섰습니다.'],
		['매출이 늘고 순손실도 늘면 손실은 커졌다고 표현합니다', { revenue: [1241, 1000], netIncome: [-59, -10] }, '1년 전보다 매출은 24.1% 늘었지만 순손실은 5.9배로 커졌습니다.'],
		['매출과 순손실이 함께 줄면 손실은 작아졌다고 표현합니다', { revenue: [650, 1000], netIncome: [-66, -100] }, '1년 전보다 매출은 35.0% 줄었지만 순손실은 34.0% 작아졌습니다.'],
		['2%보다 적게 달라지면 비슷하다고 표현합니다', { revenue: [1019, 1000], netIncome: [370, 100] }, '매출은 1년 전과 비슷했지만 순이익은 3.7배로 늘었습니다.'],
		['순이익이 비슷하면 매출에 비교하는 분기를 연결합니다', { revenue: [731, 1000], netIncome: [-99, -100] }, '매출은 1년 전보다 26.9% 줄었지만 순손실은 비슷했습니다.'],
		['매출과 순이익이 모두 비슷할 수 있습니다', { revenue: [1005, 1000], netIncome: [101, 100] }, '매출과 순이익이 모두 1년 전과 비슷했습니다.'],
		['열 배 넘게 달라지면 금액을 표시합니다', { revenue: [8.6, 294], netIncome: [-45, -10] }, '매출은 1년 전 294억 원에서 8.6억 원으로 줄고 순손실은 4.5배로 커졌습니다.'],
		['매출이 없어진 회사는 0원으로 표시합니다', { revenue: [0, 31.1], netIncome: [-2.6, -10] }, '매출은 1년 전 31.1억 원에서 0원으로 줄었지만 순손실은 74.0% 작아졌습니다.'],
		['매출이 없는 회사는 순손실만 표시합니다', { revenue: [0, 0], netIncome: [-81, -104] }, '매출 없이 순손실 81억 원을 냈습니다.'],
		['매출이 순손실에 비해 매우 적으면 금액을 표시합니다', { revenue: [4.6, 5.5], netIncome: [-68.4, -70] }, '매출 4.6억 원에 순손실 68.4억 원을 냈습니다.'],
		['은행과 보험, 증권은 매출 대신 영업이익을 사용합니다', { currentAssets: undefined, revenue: [9000, 5000], operatingIncome: [1207, 639], netIncome: [1000, 357] }, '1년 전보다 영업이익은 88.9% 늘고 순이익도 2.8배로 늘었습니다.'],
		['영업손익과 순손익이 모두 적자가 되면 한 번만 끝맺습니다', { currentAssets: undefined, operatingIncome: [-5023, 2228], netIncome: [-4056, 3400] }, '영업손익은 1년 전 흑자에서 5,023억 원 적자로, 순손익은 4,056억 원 적자로 돌아섰습니다.'],
		['1년 전 금액이 없으면 이번 분기만 설명합니다', { revenue: [330], netIncome: [-1.7] }, '매출 330억 원에 순손실 1.7억 원을 냈습니다.']
	])('%s', (_, amounts, title) => expect(say(amounts).title).toBe(title));
});

describe('첫 화면의 이유', () => {
	const why = (...args: Parameters<typeof say>) => say(...args).reasons[0];
	it('영업이익이 달라진 이유는 매출총이익과 판매비와관리비를 비교하고, 매출총이익이면 매출과 매출원가를 비교해 설명합니다', () => {
		const changed = (revenue: [number, number], costOfSales: [number, number], sga: [number, number], rest = 0) => {
			const operatingIncome = [revenue[0] - costOfSales[0] - sga[0] - rest, revenue[1] - costOfSales[1] - sga[1]] as [number, number];
			return why({ revenue, costOfSales, sga, operatingIncome, pretaxIncome: operatingIncome, netIncome: operatingIncome });
		};
		expect(changed([1525, 1000], [930, 800], [95, 100])).toBe('매출원가는 16.3%만 늘어 영업이익이 100억 원에서 500억 원으로 늘었습니다.');
		expect(changed([1200, 1000], [960, 800], [120, 100])).toBe('매출이 늘어 영업이익이 100억 원에서 120억 원으로 늘었습니다.');
		expect(changed([1000, 1000], [850, 800], [100, 100])).toBe('매출원가가 50억 원 늘어 영업이익이 100억 원에서 50억 원으로 줄었습니다.');
		expect(changed([800, 1000], [700, 800], [90, 100])).toBe('매출원가는 12.5%만 줄어 영업이익이 100억 원에서 10억 원으로 줄었습니다.');
		expect(changed([1100, 1000], [805, 800], [110, 100])).toBe('매출원가는 거의 늘지 않아 영업이익이 100억 원에서 185억 원으로 늘었습니다.');
		expect(changed([0.2, 1.2], [0.4, 0.3], [9.9, 16.3])).toBe('판매비와관리비가 39.3% 줄어 영업손실이 15.4억 원에서 10.1억 원으로 줄었습니다.');
		// 앞 분기에 기재한 비용을 되돌려 음수가 된 비용은 비율 없이 설명합니다.
		expect(changed([550, 1000], [440, 800], [-20, 110])).toBe('판매비와관리비가 줄어 영업이익이 90억 원에서 130억 원으로 늘었습니다.');
		// 매출과 매출원가의 변화가 각각 커도 매출총이익은 늘었으면 판매비와관리비가 이유입니다.
		expect(changed([1500, 1000], [1200, 800], [400, 100])).toBe('판매비와관리비가 4배로 늘어 영업손익이 100억 원 이익에서 100억 원 손실로 바뀌었습니다.');
		// 두 배 넘게 늘어난 비용은 비율로 설명하면 적게 늘어난 것으로 읽히지 않습니다.
		expect(changed([3000, 1000], [1800, 800], [110, 100])).toBe('매출원가가 매출보다 적게 늘어 영업이익이 100억 원에서 1,090억 원으로 늘었습니다.');
		// 한 비용은 늘고 다른 비용은 줄었거나, 한 비용이 영업이익 변화의 절반보다 적으면 영업비용 전체로 설명합니다.
		expect(changed([1000, 1000], [835, 800], [50, 100])).toBe('영업비용이 15억 원 줄어 영업이익이 100억 원에서 115억 원으로 늘었습니다.');
		expect(changed([1010, 1000], [790, 800], [85, 100])).toBe('영업비용이 25억 원 줄어 영업이익이 100억 원에서 135억 원으로 늘었습니다.');
		// 공시한 비용이 모두 줄었는데 영업이익도 줄었으면 이유를 확인할 수 없으므로 금액만 설명합니다.
		expect(changed([870, 1000], [640, 800], [80, 100], 110)).toBe('영업이익이 100억 원에서 40억 원으로 줄었습니다.');
		expect(why({ revenue: [1000, 1000], operatingIncome: [140, 100], pretaxIncome: [140, 100], netIncome: [140, 100] })).toBe('영업비용이 40억 원 줄어 영업이익이 100억 원에서 140억 원으로 늘었습니다.');
	});
	it('지분법손익을 영업손익에 포함한 지주회사는 지분법손익을 영업이익의 이유로 설명합니다', () => {
		const holding = { revenue: [2040, 2000], costOfSales: [1600, 1480], sga: [120, 100], operatingIncome: [320, 420], equityNet: [108, 223] } satisfies Amounts;
		expect(why({ ...holding, pretaxIncome: [320, 420], netIncome: [320, 420] })).toBe('지분법이익이 223억 원에서 108억 원으로 줄어 영업이익이 420억 원에서 320억 원으로 줄었습니다.');
	});
	const base = { revenue: [1200, 1000], costOfSales: [900, 800], sga: [100, 100] } satisfies Amounts;
	it('순이익과 반대로 움직인 영업이익을 먼저, 원인을 마지막에 설명합니다', () => {
		expect(why({ ...base, operatingIncome: [200, 100], otherIncome: [10, 20], otherCosts: [290, 10], pretaxIncome: [-80, 110], netIncome: [-80, 110] })).toBe('영업이익은 2배로 늘었지만 기타손익이 10억 원 이익에서 280억 원 손실로 바뀌었습니다.');
		expect(why({ ...base, operatingIncome: [50, 90], financeCosts: [124, 12], pretaxIncome: [-74, 78], netIncome: [-74, 78] })).toBe('금융손실이 12억 원에서 124억 원으로 늘고 영업이익은 90억 원에서 50억 원으로 줄었습니다.');
		expect(why({ ...base, operatingIncome: [101, 100], equityNet: [-40, 30], pretaxIncome: [61, 130], netIncome: [61, 130] })).toBe('영업이익은 1년 전과 비슷했지만 지분법손익이 30억 원 이익에서 40억 원 손실로 바뀌었습니다.');
	});
	it('영업이익을 금액으로 설명하면 한 항목만, 증감률로 설명하면 두 항목까지 추가합니다', () => {
		// 금융손실이 영업이익의 증가를 대부분 상쇄했으면 마지막에 추가합니다.
		expect(why({ ...base, operatingIncome: [200, 100], financeCosts: [110, 20], pretaxIncome: [90, 80], netIncome: [90, 80] })).toBe('매출원가는 12.5%만 늘어 영업이익이 100억 원에서 200억 원으로 늘었습니다. 다만 금융손실은 20억 원에서 110억 원으로 늘었습니다.');
		// 영업손실과 금융손실만 설명하면 흑자가 된 이유를 알 수 없으므로 지분법이익을 추가합니다.
		expect(why({ ...base, operatingIncome: [-70, -10], financeCosts: [5, 140], equityNet: [95, 50], pretaxIncome: [20, -100], netIncome: [20, -100] })).toBe('영업비용이 25.7% 늘어 영업손실이 커졌지만 금융손실이 140억 원에서 5억 원으로 줄고 지분법이익은 50억 원에서 95억 원으로 늘었습니다.');
		// 세전손실인데 순이익을 낸 회사는 법인세의 증감 대신 순이익을 낸 까닭을 설명합니다.
		const worse = { ...base, costOfSales: [1060, 780], operatingIncome: [40, 120] } satisfies Amounts;
		expect(why({ ...worse, otherCosts: [90, 5], pretaxIncome: [-50, 115], incomeTax: [-80, 15], netIncome: [30, 100] })).toBe('기타손실이 5억 원에서 90억 원으로 늘었습니다. 매출원가가 35.9% 늘어 영업이익은 120억 원에서 40억 원으로 줄었습니다. 법인세수익 80억 원이 세전손실 50억 원보다 많아 순이익을 냈습니다.');
		expect(why({ ...worse, otherCosts: [60, 25], pretaxIncome: [-20, 95], incomeTax: [-50, 15], netIncome: [30, 80] })).toBe('매출원가가 35.9% 늘어 영업이익이 120억 원에서 40억 원으로 줄었습니다. 법인세수익 50억 원이 세전손실 20억 원보다 많아 순이익을 냈습니다.');
		expect(why({ ...worse, otherCosts: [95, 25], discontinuedIncome: [28, 16], pretaxIncome: [-55, 95], incomeTax: [-49, 11], netIncome: [22, 100] })).toBe('매출원가가 35.9% 늘어 영업이익이 120억 원에서 40억 원으로 줄었습니다. 영업외손실은 25억 원에서 95억 원으로 늘었습니다. 법인세수익 49억 원과 중단영업이익 28억 원이 세전손실 55억 원보다 많아 순이익을 냈습니다.');
	});
	it('순이익의 절반 이상이 법인세수익이면 법인세를, 설명한 항목으로 흑자를 낸 까닭을 알 수 없으면 영업외손익을 추가합니다', () => {
		expect(why({ ...base, costOfSales: [840, 800], operatingIncome: [260, 100], equityNet: [0, 60], pretaxIncome: [260, 160], incomeTax: [-270, -20], netIncome: [530, 180] })).toBe('법인세수익이 20억 원에서 270억 원으로 늘었습니다. 매출원가는 5.0%만 늘어 영업이익도 100억 원에서 260억 원으로 늘었습니다.');
		expect(why({ revenue: [860, 1000], operatingIncome: [-10, 2], financeIncome: [58, 36], pretaxIncome: [48, 38], incomeTax: [28, 11], netIncome: [20, 27] })).toBe('법인세비용이 11억 원에서 28억 원으로 늘었습니다. 매출이 줄어 영업손익도 2억 원 이익에서 10억 원 손실로 바뀌었습니다. 영업외이익 58억 원이 영업손실보다 많아 순이익을 냈습니다.');
	});
	it('법인세가 결론을 결정했으면 세전이익과 법인세를 설명합니다', () => {
		const tax = { ...base, operatingIncome: [100, 90], otherCosts: [0, 10], pretaxIncome: [100, 80], incomeTax: [60, 10], netIncome: [40, 70] } satisfies Amounts;
		expect(why(tax)).toBe('세전이익은 80억 원에서 100억 원으로 늘었지만 법인세비용이 10억 원에서 60억 원으로 늘었습니다.');
		expect(why({ ...tax, revenue: [1000, 1000], pretaxIncome: [-20, -10], operatingIncome: [-20, -10], otherCosts: undefined, incomeTax: [-50, 5], netIncome: [30, -15] })).toBe('법인세수익 50억 원이 세전손실 20억 원보다 많아 순이익을 냈습니다.');
		// 공시한 법인세와 계산한 금액이 다르면 법인세를 이유로 사용하지 않습니다.
		expect(say({ ...tax, incomeTax: [20, 10] }).reasons).toEqual([]);
	});
	it('기타손익과 금융손익이 서로 상쇄되면 영업외손익으로 설명하고, 새로 생기거나 없어진 항목을 구분합니다', () => {
		expect(why({ ...base, operatingIncome: [115, 100], otherIncome: [300, 10], financeCosts: [420, 10], pretaxIncome: [-5, 100], netIncome: [-5, 100] })).toBe('영업이익은 15.0% 늘었지만 영업외손실 120억 원이 새로 생겼습니다.');
		expect(why({ ...base, operatingIncome: [90, 100], discontinuedIncome: [0, 50], pretaxIncome: [90, 100], netIncome: [90, 150] })).toBe('1년 전에 있던 중단영업이익 50억 원이 이번에는 없고 영업이익도 100억 원에서 90억 원으로 줄었습니다.');
	});
	it('영업외손익이 한 항목에서 생겼으면 그 이름을 사용하고, 작은 항목은 합해서 설명합니다', () => {
		// 지분법처분손실처럼 이름을 확인하지 못한 금액이 있어 항목을 나눌 수 없습니다.
		expect(why({ ...base, operatingIncome: [115, 100], financeCosts: [136, 1], pretaxIncome: [-41, 99], netIncome: [-41, 99], otherIncome: [0, 0] })).toBe('영업이익은 15.0% 늘었지만 금융비용이 1억 원에서 136억 원으로 늘었습니다.');
		expect(why({ ...base, operatingIncome: [200, 100], otherIncome: [30, 0], financeIncome: [35, 0], pretaxIncome: [265, 100], netIncome: [265, 100] })).toBe('매출원가는 12.5%만 늘어 영업이익이 100억 원에서 200억 원으로 늘었습니다. 영업외이익 65억 원도 새로 생겼습니다.');
		// 영업이익보다 크게 달라진 항목이 두 개이면 영업이익 대신 두 항목을 설명합니다.
		expect(why({ ...base, operatingIncome: [107, 117], otherCosts: [87, 6], financeIncome: [0, 36], financeCosts: [50, 0], pretaxIncome: [-30, 147], netIncome: [-30, 147] })).toBe('금융손익이 36억 원 이익에서 50억 원 손실로 바뀌고 기타손실도 6억 원에서 87억 원으로 늘었습니다.');
		// 순이익과 같은 방향이지만 영향이 매우 작은 영업이익은 생략합니다.
		expect(why({ ...base, operatingIncome: [95, 100], equityNet: [-90, 30], pretaxIncome: [5, 130], netIncome: [5, 130] })).toBe('지분법손익이 30억 원 이익에서 90억 원 손실로 바뀌었습니다.');
		// 그래도 순이익의 변화보다 훨씬 큰 항목만 설명했으면 반대로 움직인 항목을 추가합니다.
		expect(why({ ...base, operatingIncome: [110, 100], otherCosts: [150, 30], discontinuedIncome: [0, -125], pretaxIncome: [-40, 70], netIncome: [-40, -55] })).toBe('1년 전에 있던 중단영업손실 125억 원이 이번에는 없습니다. 다만 기타손실은 30억 원에서 150억 원으로 늘었습니다.');
	});
	it('영업이익의 이유가 다음 항목까지 설명하는 것으로 읽히지 않게 나누어 설명합니다', () => {
		expect(why({ ...base, costOfSales: [800, 800], sga: [90, 260], operatingIncome: [-20, -60], revenue: [870, 1000], equityNet: [-5, -45], pretaxIncome: [-25, -105], netIncome: [-25, -105] })).toBe('판매비와관리비가 65.4% 줄어 영업손실이 60억 원에서 20억 원으로 줄었습니다. 지분법손실도 45억 원에서 5억 원으로 줄었습니다.');
	});
	it('은행과 보험, 증권은 영업이익을 구성하는 항목으로 설명합니다', () => {
		expect(why({ currentAssets: undefined, operatingIncome: [1207, 639], insuranceNet: [1250, 29], pretaxIncome: [1207, 639], netIncome: [1207, 639] })).toBe('보험이익이 29억 원에서 1,250억 원으로 늘어 영업이익이 639억 원에서 1,207억 원으로 늘었습니다.');
		expect(why({ currentAssets: undefined, operatingIncome: [800, 500], interestIncome: [900, 700], interestCosts: [300, 340], pretaxIncome: [800, 500], netIncome: [800, 500] })).toBe('순이자이익이 360억 원에서 600억 원으로 늘어 영업이익이 500억 원에서 800억 원으로 늘었습니다.');
	});
});

describe('현금과 최근 분기', () => {
	const profit = { revenue: [1200, 1000], operatingIncome: [110, 100], pretaxIncome: [110, 100], netIncome: [110, 100] } satisfies Amounts;
	const loss = { revenue: [800, 1000], operatingIncome: [-60, -40], pretaxIncome: [-60, -40], netIncome: [-60, -40] } satisfies Amounts;
	const money = (...args: Parameters<typeof say>) => say(...args).reasons[1];
	it('순이익을 냈는데 현금이 나갔으면 가장 크게 달라진 자산과 부채를 설명합니다', () => {
		const names = { payables: '매입채무', contractAssets: '계약자산', receivables: '매출채권' };
		expect(money({ ...profit, cfOperating: [-400], cash: [500, 500, 600], payables: [200, 200, 800], cfWorkingCapital: [-550] }, { names })).toBe('순이익을 냈지만 영업활동에서는 현금 400억 원이 나갔습니다. 석 달 동안 매입채무가 600억 원 줄어든 영향이 큽니다.');
		expect(money({ ...profit, cfOperating: [-400], cash: [500, 500, 600], contractAssets: [400, 400, 180], receivables: [300, 300, 140], cfWorkingCapital: [-500] }, { names })).toBe('순이익을 냈지만 영업활동에서는 현금 400억 원이 나갔습니다. 석 달 동안 계약자산이 220억 원, 매출채권이 160억 원 늘어난 영향이 큽니다.');
		// 현금흐름표의 합계와 맞지 않는 잔액의 변화는 이유로 사용하지 않습니다.
		expect(money({ ...profit, cfOperating: [-400], cash: [500, 500, 600], payables: [200, 200, 800], cfWorkingCapital: [30] }, { names })).toBe('순이익을 냈지만 영업활동에서는 현금 400억 원이 나갔습니다.');
		// 순이익의 20분의 1보다 적게 나갔으면 설명하지 않습니다.
		expect(money({ ...profit, cfOperating: [-5], cash: [500, 500, 500] })).toBeUndefined();
		// 현금이 절반 넘게 줄었으면 이유 대신 잔액을 설명합니다.
		expect(money({ ...profit, cfOperating: [-40], cash: [50, 300, 120] })).toBe('순이익을 냈지만 영업활동에서는 현금 40억 원이 나갔습니다. 현금및현금성자산은 직전 분기 말 120억 원에서 50억 원으로 줄었습니다.');
	});
	it('적자 회사는 나간 현금과 남은 잔액을 함께 설명하고, 절반 넘게 줄었으면 석 달 전 잔액과 비교합니다', () => {
		expect(money({ ...loss, cfOperating: [-50], cash: [30, 90, 81] })).toBe('영업활동에서 현금 50억 원이 나갔고 현금및현금성자산은 직전 분기 말 81억 원에서 30억 원으로 줄었습니다.');
		expect(money({ ...loss, cfOperating: [-50], cash: [110, 90, 81] })).toBe('영업활동에서 현금 50억 원이 나갔지만 현금및현금성자산은 직전 분기 말 81억 원에서 110억 원으로 늘었습니다.');
		// 영업활동에서 나간 현금이 줄어든 잔액의 절반보다 적으면 영업활동 때문에 줄어든 것으로 읽히지 않게 문장을 나눕니다.
		expect(money({ ...loss, cfOperating: [-20], cash: [30, 90, 81] })).toBe('영업활동에서 현금 20억 원이 나갔습니다. 현금및현금성자산은 직전 분기 말 81억 원에서 30억 원으로 줄었습니다.');
		expect(money({ ...loss, cfOperating: [-2], cash: [40, 90, 45] })).toBeUndefined();
		expect(money({ ...loss, cfOperating: [70], cash: [110, 90, 81] })).toBe('순손실을 냈지만 영업활동에서는 현금 70억 원이 들어왔습니다.');
		// 영업활동에서 현금이 들어왔는데 잔액이 크게 달라졌거나, 적게 사용했는데 잔액이 두 배를 넘으면 잔액을 설명합니다.
		expect(money({ ...loss, cfOperating: [70], cash: [30, 90, 81] })).toBe('순손실을 냈지만 영업활동에서는 현금 70억 원이 들어왔습니다. 현금및현금성자산은 직전 분기 말 81억 원에서 30억 원으로 줄었습니다.');
		expect(money({ ...loss, cfOperating: [-2], cash: [700, 90, 74] })).toBe('현금및현금성자산은 직전 분기 말 74억 원에서 700억 원으로 늘었습니다.');
		// 이번 분기에 처음 연결재무제표를 작성했으면 직전 분기의 별도재무제표와 비교하지 않습니다.
		expect(money({ ...loss, cfOperating: [-50], cash: [30, 90, 81] }, { scopes: ['CFS', 'OFS', 'OFS', 'OFS', 'CFS'] })).toBe('영업활동에서 현금 50억 원이 나갔고 분기 말 현금및현금성자산은 30억 원입니다.');
	});
	it('흑자나 적자가 1년 전과 같아도 직전 분기와 다르면 직전 분기의 순이익을 설명합니다', () => {
		expect(say({ ...loss, netIncome: [-60, -40, 112], cfOperating: [-50], cash: [30, 90, 81] }).reasons.slice(1)).toEqual(['직전 분기에는 순이익 112억 원을 냈습니다.', '영업활동에서 현금 50억 원이 나갔고 현금및현금성자산은 직전 분기 말 81억 원에서 30억 원으로 줄었습니다.']);
		expect(say({ ...profit, netIncome: [110, 100, -20] }).reasons.slice(1)).toEqual(['직전 분기에는 순손실 20억 원을 냈습니다.']);
		// 1년 전과 다르고 직전 분기와 같으면 이어진 분기의 수를 설명합니다.
		expect(say({ ...loss, netIncome: [-60, 40, -30], operatingIncome: [-60, 40], pretaxIncome: [-60, 40] }, { past: { netIncome: -20 } }).reasons[1]).toMatch(/^\d{4}년 \d분기부터 4개 분기 연속 순손실을 냈습니다\.$/);
		// 결론에서 적자가 된 사실을 설명했으면 반복하지 않습니다.
		expect(say({ ...loss, netIncome: [-60, 40, 30], operatingIncome: [-60, 40], pretaxIncome: [-60, 40] }).reasons).toHaveLength(1);
	});
	it('현금에 설명할 것이 없으면 최근 분기의 기록이나 영업이익률을 설명합니다', () => {
		const past = { netIncome: 90, operatingIncome: 90 };
		expect(money(profit, { past, quarters: 12 })).toBe('순이익은 최근 12개 분기 가운데 가장 많습니다.');
		expect(money({ ...loss, netIncome: [-60, 40], operatingIncome: [-60, 40], pretaxIncome: [-60, 40] }, { past, quarters: 12 })).toBe('순손익은 최근 12개 분기 가운데 첫 적자입니다.');
		expect(money({ ...profit, operatingIncome: [110, -40], pretaxIncome: [110, -40], netIncome: [110, -40] }, { past: { netIncome: -20, operatingIncome: -20 }, quarters: 12 })).toBe('순손익은 최근 12개 분기 가운데 첫 흑자입니다.');
		expect(money({ ...profit, operatingIncome: [180, 100], pretaxIncome: [180, 100], netIncome: [180, 100] }, { past: { netIncome: 400, operatingIncome: 400 }, quarters: 12 })).toBe('영업이익률은 10.0%에서 15.0%로 높아졌습니다.');
		// 순이익이 늘었는데 영업이익률이 낮아졌으면 결론과 어긋나므로 설명하지 않습니다.
		expect(money({ ...profit, operatingIncome: [101, 100], netIncome: [150, 100], pretaxIncome: [150, 100], otherIncome: [49, 0] }, { past: { netIncome: 400, operatingIncome: 400 }, quarters: 12 })).toBeUndefined();
	});
});

describe('금액과 용어의 표시', () => {
	it('나란히 표시하는 두 금액의 단위를 통일합니다', () => {
		expect([won(1.2345e12), won(99.94e8), won(3.2e7), won(0)]).toEqual(['1조 2,345억 원', '99.9억 원', '3,200만 원', '0원']);
		expect([won(9.1e7, 2.5e8), won(7.81e9, 1.663e11), won(2.5e6, 4.4e8)]).toEqual(['0.9억 원', '78억 원', '250만 원']);
		expect([josa('3,708억 원 손실', ['으로', '로']), josa('인원(명)', ['이', '가']), josa('사유', ['이', '가'])]).toEqual(['3,708억 원 손실로', '인원(명)이', '사유가']);
	});
	it('결론과 이유에 사용한 용어의 뜻만 세 개까지 표시합니다', () => {
		const terms = (title: string, ...reasons: string[]) => termsOf({ title, reasons }).map(({ name }) => name);
		expect(terms('1년 전보다 매출은 20.0%, 순이익은 50.0% 늘었습니다.', '순이익은 최근 12개 분기 가운데 가장 많습니다.')).toEqual([]);
		expect(terms('1년 전보다 영업이익은 2배로 늘었지만 순이익은 24.0% 줄었습니다.', '지분법손익이 30억 원 이익에서 40억 원 손실로 바뀌었습니다.')).toEqual(['지분법손익', '영업이익']);
		// 소수점이 있는 금액 다음에 수익이 있어도 법인세수익의 뜻을 표시합니다.
		expect(terms('1년 전보다 순이익은 50.0% 늘었습니다.', '매출원가가 6.3% 늘어 영업이익이 줄었지만 법인세가 1.5억 원 비용에서 5.2억 원 수익으로 바뀌었습니다.', '순이익을 냈지만 영업활동에서는 현금 2억 원이 나갔습니다.')).toEqual(['법인세수익', '영업활동 현금흐름', '영업이익']);
	});
	it('은행과 보험, 증권은 매출과 현금 대신 자본을 표시하고 전환과 큰 변화를 구분합니다', () => {
		expect(standing(company({ revenue: [10], operatingIncome: [1], netIncome: [1], cash: [5], equity: [9] })).map(({ name }) => name)).toEqual(['매출', '영업이익', '순이익', '현금및현금성자산']);
		expect(standing(company({ currentAssets: undefined, revenue: [10], operatingIncome: [1], netIncome: [1], cash: [5], equity: [9] })).map(({ name }) => name)).toEqual(['영업이익', '순이익', '자본총계']);
		expect([change(110, 100), change(-5, 10), change(-3, -6), change(400, 100), change(2000, 100), change(0, 5)]).toEqual(['+10.0%', '적자 전환', '손실 50.0% 감소', '4배', '', '']);
	});
});
