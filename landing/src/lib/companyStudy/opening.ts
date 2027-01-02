// 첫 화면의 결론 한 문장과 이유입니다. 재무제표의 금액만 사용하므로 모든 회사에 같은 규칙을 적용합니다.
// 결론은 매출과 순이익이 어떻게 달라졌는지, 이유는 순이익의 변화에 가장 크게 영향을 준 항목과 현금의 움직임입니다.
import { isFinancial, WORKING, type Item, type Ledger } from './statement';

/** [이번 금액, 비교하는 금액]입니다. 단위는 원입니다. */
export type Pair = [now: number, before: number];
export interface Opening { title: string; reasons: string[] }

/** 금액을 읽기 쉬운 단위로 표시합니다. 이익인지 손실인지는 문장이 설명하므로 부호를 표시하지 않습니다. beside는 나란히 표시하는 금액이며, 1천만 원보다 적은 금액이 아니면 두 금액의 단위를 통일합니다. */
export function won(value: number, beside = value) {
	const size = Math.abs(value), most = Math.max(size, Math.abs(beside));
	const digits = (amount: number, most = 0) => amount.toLocaleString('ko-KR', { maximumFractionDigits: most });
	if (most < 0.995e8 || size < 0.095e8) return size < 5e3 ? '0원' : `${digits(size / 1e4)}만 원`;
	if (size < 99.95e8) return `${digits(size / 1e8, size < 9.95e8 || most < 99.95e8 ? 1 : 0)}억 원`;
	const whole = Math.round(size / 1e8);
	if (whole < 10000) return `${digits(whole)}억 원`;
	return `${digits(Math.floor(whole / 10000))}조${whole % 10000 ? ` ${digits(whole % 10000)}억` : ''} 원`;
}

/** 마지막 글자의 받침에 따라 조사를 선택합니다. 받침 ㄹ에는 '으로' 대신 '로'를 사용합니다. */
export function josa(word: string, [closed, open]: readonly [string, string]) {
	const spoken = word.replace(/\([^)]*\)$/, '');
	const last = (spoken.charCodeAt(spoken.length - 1) - 0xac00) % 28;
	return word + (last > 0 && !(closed === '으로' && last === 8) ? closed : open);
}
const SUBJECT = ['이', '가'] as const, TOPIC = ['은', '는'] as const, OBJECT = ['을', '를'] as const, ALSO = ['도', '도'] as const, WITH = ['과', '와'] as const, INTO = ['으로', '로'] as const;

/** 달라진 방향입니다. 이어 주는 말, 대조하는 말, 끝나는 말, 이유를 나타내는 말, 꾸미는 말의 순서입니다. */
const WORDS = {
	up: ['늘고', '늘었지만', '늘었습니다', '늘어', '늘어난'],
	down: ['줄고', '줄었지만', '줄었습니다', '줄어', '줄어든'],
	same: ['비슷하고', '비슷했지만', '비슷했습니다', '비슷해', '비슷한'],
	bigger: ['커지고', '커졌지만', '커졌습니다', '커져', '커진'],
	smaller: ['작아지고', '작아졌지만', '작아졌습니다', '작아져', '작아진'],
	flip: ['돌아서고', '돌아섰지만', '돌아섰습니다', '돌아서', '돌아선'],
	turn: ['바뀌고', '바뀌었지만', '바뀌었습니다', '바뀌어', '바뀐'],
	born: ['새로 생기고', '새로 생겼지만', '새로 생겼습니다', '새로 생겨', '새로 생긴'],
	gone: ['이번에는 없고', '이번에는 없지만', '이번에는 없습니다', '이번에는 없어', '이번에는 없는']
} as const;
const AND = 0, BUT = 1, END = 2, SO = 3, OF = 4;
/** 한 항목의 변화입니다. good은 좋아졌으면 1, 나빠졌으면 -1, 비슷하면 0이고 because는 앞에 덧붙이는 이유입니다. */
interface Move { name: string; size: string; word: keyof typeof WORDS; good: number; because?: string }

/** 금액의 변화를 비율, 배수, 금액 가운데 읽기 쉬운 것으로 표시합니다. 2%보다 적게 달라지면 비슷한 금액입니다. */
function moved(name: string, [now, before]: Pair, least = 0.02): Move {
	const ratio = now / before, good = Math.sign(now - before);
	if (Math.abs(ratio - 1) < least) return { name, size: '', word: 'same', good: 0 };
	// 1억 원보다 적은 금액의 배수는 변화를 크게 보이게 하므로 금액을 표시합니다.
	const size = ratio >= 9.95 || ratio < 0.1 || (ratio >= 1.995 && Math.abs(before) < 1e8) ? `${won(before, now)}에서 ${josa(won(now, before), INTO)}` : ratio >= 1.995 ? `${ratio.toFixed(1).replace('.0', '')}배로` : `${(Math.abs(ratio - 1) * 100).toFixed(1)}%`;
	return { name, size, word: ratio > 1 ? 'up' : 'down', good };
}
/** 이익과 손실을 구분해 변화를 표시합니다. 이익은 늘거나 줄고 손실은 커지거나 줄어듭니다. */
function earned(kind: '영업' | '순', pair: Pair): Move {
	const [now, before] = pair;
	if (now >= 0 !== before >= 0) return { name: `${kind}손익`, size: `${won(now)} ${now >= 0 ? '흑자로' : '적자로'}`, word: 'flip', good: now >= 0 ? 1 : -1 };
	if (now >= 0) return moved(`${kind}이익`, pair);
	const move = moved(`${kind}손실`, [-now, -before]);
	return { ...move, good: -move.good, word: move.good > 0 ? 'bigger' : move.word };
}
/** 앞에서 설명한 항목과 같은 쪽으로 움직인 항목에 사용하는 조사입니다. '늘고'와 '줄었습니다'처럼 말이 반대이면 '도'를 사용하지 않습니다. */
const also = (before: Move['word'], word: Move['word']) => (['up', 'down'].includes(before) && ['up', 'down'].includes(word) && before !== word ? TOPIC : ALSO);
/** 변화를 차례로 연결해 한 문장이나 절로 작성합니다. 같은 말로 끝나고 단위가 같은 변화는 모아서 마지막에 한 번만 끝맺습니다. 이유(because)는 그 변화에만 해당하므로 모으지 않습니다.
 *  first와 rest는 처음 모은 변화와 나머지에 사용하는 조사입니다. */
function speak(moves: Move[], form: number, first: readonly [string, string] = TOPIC, rest = TOPIC as readonly [string, string]) {
	const kind = ({ word, size, because }: Move) => `${word} ${because || size.endsWith('%')}`;
	const kinds = [...new Set(moves.map(kind))].map((one) => moves.filter((move) => kind(move) === one));
	return kinds.map((list, i) => {
		const [{ word }] = list as [Move], before = kinds[i - 1]?.[0]!.word, particle = !before ? first : rest === ALSO ? also(before, word) : before === word ? ALSO : rest;
		const said = list.map(({ name, size, because }, k) => [because, josa(name, particle), k < list.length - 1 ? size.replace('배로', '배') : size].filter(Boolean).join(' '));
		return `${said.join(', ')} ${WORDS[word][i < kinds.length - 1 ? AND : form]}`;
	}).join(' ');
}

/** 순이익의 변화를 나눈 항목입니다. effect는 그 항목이 순이익을 늘리거나(+) 줄인(-) 금액, inner는 영업손익에 포함한 지분법손익입니다. */
interface Part { name: string; pair: Pair; effect: number; inner?: Pair }
type Of = (item: Item) => Pair | null;
const diff = ([now, before]: Pair) => now - before;
const both = (read: (i: 0 | 1) => number): Pair => [read(0), read(1)];
const part = (name: string, pair: Pair, sign = 1): Part => ({ name, pair, effect: sign * diff(pair) });
const larger = (a: Part, b: Part) => Math.abs(b.effect) - Math.abs(a.effect);

/** 순이익의 변화를 영업손익, 기타손익, 금융손익, 지분법손익, 법인세, 중단영업손익으로 나눕니다. 합계는 순이익의 변화와 같습니다. */
function partsOf(of: Of): Part[] {
	const [operating, pretax, net] = [of('operatingIncome'), of('pretaxIncome'), of('netIncome')];
	if (!operating || !net) return [];
	if (!pretax) return [part('영업손익', operating)];
	const sum = (add: Item[], take: Item[] = []) => both((i) => add.reduce((total, item) => total + (of(item)?.[i] ?? 0), 0) - take.reduce((total, item) => total + (of(item)?.[i] ?? 0), 0));
	const outside = both((i) => pretax[i] - operating[i]);
	const close = (a: Pair, b: Pair) => ([0, 1] as const).every((i) => Math.abs(a[i] - b[i]) <= Math.max(1e7, Math.abs(b[i]) * 0.02));
	// 법인세는 보고서마다 부호가 다르므로 세전이익과 순이익의 차이로 계산하고, 공시한 금액과 다르면 이름을 사용하지 않습니다.
	const discontinued = sum(['discontinuedIncome']);
	const tax = both((i) => pretax[i] + discontinued[i] - net[i]);
	const stated = of('incomeTax');
	const taxed = !stated || ([0, 1] as const).every((i) => Math.abs(Math.abs(tax[i]) - Math.abs(stated[i])) <= Math.max(2e7, Math.abs(diff(net)) * 0.1));
	// 총액과 순액을 함께 공시하는 보고서가 있으므로 공시한 항목 가운데 세전이익과 가장 가깝게 일치하는 조합을 선택합니다. 영업외손익이 전체 합계이면 기타손익으로 사용하지 않습니다.
	const filed = (...options: [add: Item[], take?: Item[]][]) => {
		const shown = options.filter(([add, take = []]) => [...add, ...take].some(of));
		return shown.length ? shown.map(([add, take]) => sum(add, take)) : [[0, 0] as Pair];
	};
	const whole = close(sum(['otherNet']), outside) && ['financeIncome', 'financeCosts', 'financeNet'].some((item) => of(item as Item)?.some(Boolean));
	const others = filed([['otherIncome'], ['otherCosts']], ...(whole ? [] : [[['otherNet']] as [Item[]]]));
	const finances = filed([['financeIncome'], ['financeCosts']], [['financeNet']]);
	// 올해와 지난해 보고서가 같은 손익을 다른 이름으로 공시하면 한쪽만 사용합니다.
	const equities = filed([['equityNet']], [['equityGains'], ['equityLosses']], [['equityGains']], [[], ['equityLosses']], [['equityNet', 'equityGains'], ['equityLosses']]);
	// 지분법손익을 영업손익에 포함하는 지주회사는 영업외손익에서 제외해야 합계가 일치합니다.
	const held = equities.find((pair) => pair.some(Boolean));
	if (held) equities.push([0, 0]);
	const { rest, other, finance, equity } = others.flatMap((other) => finances.flatMap((finance) => equities.map((equity) => ({ other, finance, equity, rest: both((i) => outside[i] - other[i] - finance[i] - equity[i]) }))))
		.sort((a, b) => Math.max(...a.rest.map(Math.abs)) - Math.max(...b.rest.map(Math.abs)))[0]!;
	const list = [part('기타손익', other), part('금융손익', finance), part('지분법손익', equity)];
	// 이름을 확인하지 못한 금액이 가장 큰 항목의 20분의 1을 넘으면 영업외손익으로 합해서 설명합니다.
	// 환율과 파생상품의 손익을 기타손익과 금융손익에 나누어 기재해 두 항목이 서로 상쇄되는 회사도 같습니다.
	const [x, y] = [diff(other), diff(finance)];
	const offset = x > 0 !== y > 0 && Math.min(Math.abs(x), Math.abs(y)) >= Math.max(Math.abs(x), Math.abs(y)) / 2 && Math.abs(diff(equity)) < Math.max(Math.abs(x), Math.abs(y)) / 2;
	const known = Math.max(...rest.map(Math.abs)) <= Math.max(1e7, Math.max(...list.map(({ effect }) => Math.abs(effect))) / 20);
	// 영업외손익의 변화가 금융비용처럼 한 항목에서 생겼으면 그 항목의 이름을 사용합니다.
	const total = part('영업외손익', outside);
	const single = ([['기타수익', 'otherIncome', 1], ['기타비용', 'otherCosts', -1], ['금융수익', 'financeIncome', 1], ['금융비용', 'financeCosts', -1]] as const).flatMap(([name, item, sign]) => { const pair = of(item); return pair && pair[0] >= 0 && pair[1] >= 0 ? [part(name, pair, sign)] : []; })
		.find(({ effect }) => Math.abs(effect - total.effect) <= Math.abs(total.effect) * 0.2);
	return [{ ...part('영업손익', operating), inner: known && !equity.some(Boolean) ? held : undefined }, ...(known && !offset ? list : [single ?? total]), part(taxed ? '법인세비용' : '', tax, -1), part('중단영업손익', discontinued)];
}

/** 이익이나 손실이 얼마에서 얼마로 달라졌는지 설명합니다. */
function shifted({ name, pair: [now, before], effect }: Part, when: string): Move {
	const tax = name === '법인세비용', good = Math.sign(effect);
	const side = (value: number) => (tax ? (value >= 0 ? '비용' : '수익') : value >= 0 ? '이익' : '손실');
	const called = (value: number) => (/손익$|^법인세/.test(name) ? name.replace(tax ? '비용' : '손익', side(value)) : name);
	const [to, was] = [won(now, before), won(before, now)];
	const item = !/^(영업|세전)손익$/.test(name);
	if (item && Math.abs(now) < Math.abs(before) * 0.001) return { name: `${when}에 있던 ${called(before)} ${was}`, size: '', word: 'gone', good };
	if (item && Math.abs(before) < Math.abs(now) * 0.001) return { name: `${called(now)} ${to}`, size: '', word: 'born', good };
	if (now > 0 !== before > 0) return { name: tax ? '법인세' : name, size: `${was} ${side(before)}에서 ${to} ${josa(side(now), INTO)}`, word: 'turn', good };
	return to === was ? { name: called(now), size: josa(when, WITH), word: 'same', good: 0 } : { name: called(now), size: `${was}에서 ${josa(to, INTO)}`, word: Math.abs(now) > Math.abs(before) ? 'up' : 'down', good };
}

/** 은행, 보험, 증권의 영업이익을 구성하는 항목입니다. 순액을 공시하지 않으면 수익에서 비용을 뺍니다. */
const FINANCIAL: [name: string, net?: Item, add?: Item, take?: Item][] = [['순이자손익', 'netInterest', 'interestIncome', 'interestCosts'], ['순수수료손익', 'netFees', 'feeIncome', 'feeCosts'], ['보험손익', 'insuranceNet'], ['투자손익', 'investmentNet'], ['신용손실', undefined, undefined, 'creditLosses']];

/** 영업손익이 달라진 이유입니다. 매출총이익(매출에서 매출원가를 뺀 금액), 판매비와관리비, 영업손익에 포함한 지분법손익 가운데 영향이 가장 큰 항목을 사용하고, 매출총이익이면 매출과 매출원가 가운데 영향이 큰 쪽으로 설명합니다. */
function because(of: Of, { pair: operating, inner }: Part, sales: Pair | null, when: string): string {
	const total = diff(operating), way = Math.sign(total), better = way > 0;
	if (!sales) {
		const read = (item?: Item) => (item ? of(item) : null);
		const item = FINANCIAL.flatMap(([name, net, add, take]) => {
			const pair = read(net) ?? (read(add) || read(take) ? both((i) => (read(add)?.[i] ?? 0) - (read(take)?.[i] ?? 0)) : null);
			return !pair ? [] : add || net ? [part(name, pair)] : pair.every((amount) => amount < 0) ? [part(name, both((i) => -pair[i]), -1)] : [];
		}).filter(({ effect }) => effect * way >= Math.abs(total) / 2 && Math.abs(effect) <= Math.abs(total) * 3).sort(larger)[0];
		if (item) return speak([shifted(item, when)], SO, SUBJECT);
	}
	const cost = (item: Item) => { const pair = of(item); return pair?.some((amount) => amount > 0) ? pair : null; };
	const [goods, admin] = [cost('costOfSales'), cost('sga')], grown = sales ? sales[0] / sales[1] : 1, steady = Math.abs(grown - 1) < 0.02;
	const turnover = of('revenue'), all = turnover && both((i) => turnover[i] - operating[i]);
	/** 영업손익을 바꾼 비용입니다. 매출과 함께 달라졌지만 매출보다 적게 달라진 비용은 '만'으로 구분하고, 되돌린 비용이 있어 석 달 금액이 음수이면 비율을 표시하지 않습니다. */
	const spent = (name: string, pair: Pair): string => {
		const rate = pair[0] / pair[1] - 1, direct = diff(pair) * way < 0;
		if (!pair.every((amount) => amount > 0)) return direct ? `${josa(name, SUBJECT)} ${WORDS[better ? 'down' : 'up'][SO]}` : '';
		if (steady && Math.abs(rate) < 0.005) return '';
		// 한 비용이 영업손익 변화의 절반도 설명하지 못하면 영업비용 전체로 설명합니다.
		if (direct && all && pair !== all && Math.abs(diff(pair)) < Math.abs(total) / 2 && Math.abs(diff(all) + total) < Math.abs(diff(pair) + total)) return whole();
		if (Math.abs(rate) < 0.02 && !steady) return `${josa(name, TOPIC)} 거의 ${better ? '늘' : '줄'}지 않아`;
		// 매출이 크게 달라지지 않았으면 비용이 달라진 금액이 영업손익의 변화를 바로 설명합니다.
		if (direct) return `${josa(name, SUBJECT)} ${Math.abs(grown - 1) < 0.05 ? won(diff(pair)) : moved('', pair, 0).size} ${WORDS[better ? 'down' : 'up'][SO]}`;
		return steady ? '' : rate >= 1 ? `${josa(name, SUBJECT)} 매출보다 적게 늘어` : `${josa(name, TOPIC)} ${(Math.abs(rate) * 100).toFixed(1)}%만 ${WORDS[better ? 'up' : 'down'][SO]}`;
	};
	const whole = () => (all && diff(all) * way < 0 && all.every((amount) => amount > 0) && Math.abs(all[0] / all[1] - 1) >= 0.005 ? spent('영업비용', all) : '');
	// 매출원가를 나누어 공시하지 않았거나 매출원가에 모든 영업비용을 기재한 회사는 영업비용으로 설명합니다.
	const entire = all && goods && !admin && ([0, 1] as const).every((i) => Math.abs(all[i] - goods[i]) <= Math.abs(all[i]) * 0.01);
	/** 매출총이익이 달라진 이유입니다. 매출과 매출원가가 모두 이익을 같은 쪽으로 바꿨으면 금액이 큰 쪽, 함께 늘거나 줄었으면 매출이 늘거나 줄어 생긴 이익과 매출원가율이 달라져 생긴 이익 가운데 큰 쪽을 사용합니다. */
	const gross = () => {
		const sold = `매출이 ${WORDS[grown > 1 ? 'up' : 'down'][SO]}`, name = entire ? '영업비용' : '매출원가';
		if (!sales) return goods ? spent(name, goods) : '';
		if (!goods || goods[1] > sales[1]) return steady || diff(sales) * way < 0 ? (goods ? spent(name, goods) : '') : goods && -diff(goods) * way > Math.abs(diff(sales)) ? spent(name, goods) : sold;
		const volume = diff(sales) * (1 - goods[1] / sales[1]) * way, saved = (goods[1] * grown - goods[0]) * way, direct = -diff(goods) * way;
		const bySales = direct > 0 ? diff(sales) * way > direct : volume >= saved;
		return bySales && !steady ? sold : spent(name, goods);
	};
	const list: [effect: number, text: () => string][] = [];
	if (sales || goods) list.push([(sales ? diff(sales) : 0) - (goods ? diff(goods) : 0), gross]);
	if (admin) list.push([-diff(admin), () => spent('판매비와관리비', admin)]);
	const equity = (pair: Pair) => () => speak([shifted(part('지분법손익', pair), when)], SO, SUBJECT);
	if (inner) list.push([diff(inner), equity(inner)]);
	// 이름을 확인하지 못한 비용입니다. 지분법손익의 변화와 같으면 지분법손익으로, 아니면 영업비용 전체로 설명합니다.
	const other = total - list.reduce((sum, [effect]) => sum + effect, 0), held = inner ? null : of('equityNet') ?? of('equityGains');
	list.push([other, held && Math.abs(diff(held) - other) <= Math.abs(other) * 0.2 ? equity(held) : whole]);
	const [effect, text] = list.sort(([a], [b]) => (b - a) * way)[0]!;
	if (effect * way < Math.abs(total) / 3) return '';
	// 매출원가는 늘고 판매비와관리비는 줄어 서로 상쇄되면 한 항목으로 설명하지 않습니다.
	const offset = goods && admin && diff(goods) * diff(admin) < 0 && steady && Math.min(Math.abs(diff(goods)), Math.abs(diff(admin))) >= Math.max(Math.abs(diff(goods)), Math.abs(diff(admin))) / 2;
	return offset ? whole() : text();
}

/** 순이익이 달라진 이유입니다. 영향이 큰 항목부터, 순이익의 변화를 설명하는 데 필요한 만큼만 설명합니다. repeats는 결론에서 설명한 영업손익만 다시 설명하는 문장입니다.
 *  against는 순이익과 반대로 움직인 영업손익을 설명하는 방법입니다. 증감률을 설명하거나(brief), 결론에서 증감률을 설명했으면 달라진 이유만 추가하거나(why) 생략합니다(none). */
function cause(of: Of, net: Pair, sales: Pair | null, when: string, against: 'brief' | 'why' | 'none'): { text?: string; repeats?: boolean } {
	const way = Math.sign(diff(net)), pretax = of('pretaxIncome');
	let parts = partsOf(of), total = diff(net);
	const discontinued = parts.at(-1)!, tax = parts.find(({ name }) => name === '법인세비용'), mixed = pretax != null && pretax[0] >= 0 !== net[0] >= 0;
	/** 금액이 더 큰 항목 때문에 순이익이나 순손실을 낸 까닭입니다. 항목의 이름은 순이익이면 앞의 것, 순손실이면 다음 것을 사용합니다. */
	const beats = (items: [names: [string, string], amount: number][], than: [string, string], least?: number) => {
		const side = net[0] >= 0 ? 0 : 1, most = Math.max(...items.map(([, amount]) => Math.abs(amount)));
		// 단위를 통일한 두 금액이 같으면 각각 읽기 쉬운 단위로 표시합니다.
		const same = least != null && won(most, least) === won(least, most);
		const list = items.map(([names, amount]) => `${names[side]} ${won(amount, same ? amount : least)}`).reduce((all, item) => `${josa(all, WITH)} ${item}`);
		return `${josa(list, SUBJECT)} ${than[side]}${least == null ? '' : ` ${won(least, same ? least : most)}`}보다 많아 ${side ? '순손실' : '순이익'}을 냈습니다.`;
	};
	const TAX: [string, string] = ['법인세수익', '법인세비용'], PRETAX: [string, string] = ['세전손실', '세전이익'];
	// 세전손실인데 순이익을 냈거나 세전이익인데 순손실을 낸 회사는 법인세의 증감 대신 그 까닭을 설명합니다.
	const taxed = mixed && tax && pretax && Math.abs(tax.pair[0]) > Math.abs(pretax[0]) ? beats([[TAX, tax.pair[0]]], PRETAX, pretax[0]) : '';
	if (taxed) { parts = parts.filter((one) => one !== tax); total -= tax!.effect; }
	else if (tax && pretax) {
		// 세전이익은 늘었는데 순이익은 줄어든 회사처럼 법인세가 결론을 결정했고 영업손익의 변화가 법인세보다 작으면 세전이익과 법인세만 설명합니다.
		const decisive = tax.effect * way > 0 && (diff(pretax) * way < 0 || mixed) && Math.abs(parts[0]!.effect) <= Math.abs(tax.effect) && Math.abs(parts.at(-1)!.effect) < Math.abs(tax.effect) / 4;
		if (decisive && against === 'brief' && parts[0]!.pair.every((amount) => amount >= 0 === pretax[0] >= 0)) parts = [part('세전손익', pretax), tax];
		// 이익이 늘면 법인세도 늘어나므로, 세전이익과 함께 그 절반까지 움직인 법인세는 세전손실인데 순이익을 낸 회사처럼 결과가 달라졌을 때만 설명합니다.
		else if (tax.effect * way < 0 && !mixed && diff(pretax) * way >= Math.abs(tax.effect) * 2) { parts = parts.filter((one) => one !== tax); total -= tax.effect; }
	}
	const toward = (sign: number) => parts.filter(({ effect }) => effect * sign > 0).sort(larger);
	const [same, opposite] = [toward(way), toward(-way)], [core, main] = [parts[0], same[0]];
	if (!core || (!main?.name && !taxed)) return {};
	if (!main?.name || (taxed && total * way <= 0)) return { text: taxed };
	const flat = core.pair[0] > 0 === core.pair[1] > 0 && (moved('', core.pair).word === 'same' || won(...core.pair) === won(core.pair[1], core.pair[0]));
	// 영향이 가장 큰 항목의 10분의 1보다 작은 영업손익은 생략합니다. 순이익과 반대로 움직였으면 마지막에 추가하는 항목이 있을 때만 생략합니다. 영업손익보다 크게 움직인 항목이 두 개이면 영업손익 대신 두 항목을 설명합니다.
	const leads = core.effect * way > 0 && (!flat || core === main), minor = leads && core !== main && !!same[1]?.name && same[1] !== core && !!same[0]?.name, slight = minor || (core !== main && Math.abs(core.effect) < Math.abs(main.effect) / 10 && (leads ? core.pair.every((amount) => amount > 0) : !flat));
	const told: Part[] = [];
	const share = () => [core, ...told].reduce((sum, { effect }) => sum + effect, 0) / total;
	// 설명한 항목의 이번 금액을 더한 결과가 순이익의 흑자나 적자와 같아야 계산이 맞는 것으로 읽힙니다.
	const added = ({ name, pair }: Part) => (name.endsWith('비용') ? -pair[0] : pair[0]);
	const agrees = () => [core, ...told].reduce((sum, one) => sum + added(one), 0) > 0 === net[0] > 0;
	const operating = core.name === '영업손익';
	const least = (one: Part, size: number) => one !== core && one.name && Math.abs(one.effect) >= Math.abs(main.effect) * size;
	// 한 문장에 숫자가 많으면 이해하기 어려우므로, 영업손익을 금액으로 설명하면 한 항목만, 아니면 두 항목까지 추가합니다.
	const room = leads && !minor ? 1 : 2;
	for (const one of same) {
		const needed = (share() < 0.75 && least(one, 0.5)) || ((share() < 0.5 || (!agrees() && added(one) > 0 === net[0] > 0) || (one === tax && pretax && diff(pretax) * way < 0)) && least(one, 0.2));
		if (told.length < room && (one === main ? one !== core : needed)) told.push(one);
	}
	// 기타손익, 금융손익, 지분법손익이 각각은 작아도 합하면 영업손익의 절반이 넘으면 영업외손익으로 설명합니다.
	const outside = pretax && of('operatingIncome') ? part('영업외손익', both((i) => pretax[i] - of('operatingIncome')![i])) : undefined;
	if (leads && core === main && !told.length && operating && outside && outside.effect * way > 0 && least(outside, 0.5)) told.push(outside);
	// 설명한 항목만으로는 흑자나 적자가 된 이유를 알 수 없거나, 한 항목만 추가할 수 있는데 나머지 영업외 항목도 같은 방향으로 크게 움직였으면 영업외손익 전체를 설명합니다.
	const beyond = ({ name }: Part) => /^(기타|금융|지분법)/.test(name), gap = () => Math.abs(1 - share()) + (agrees() ? 0 : 1);
	if (operating && outside && outside.effect * way > 0 && (!agrees() || (room === 1 && told.some(beyond) && same.some((one) => beyond(one) && !told.includes(one) && least(one, 0.5))))) {
		const [kept, was] = [told.slice(), gap()];
		told.splice(0, told.length, ...[...told.filter((one) => !beyond(one)), outside].sort(larger));
		if (told.length > room || gap() >= was) told.splice(0, told.length, ...kept);
	}
	// 영업손익을 결론에서 설명한 금융회사는 다음으로 큰 항목을 추가합니다.
	if (against === 'none' && leads && !told.length) told.push(...same.filter((one) => least(one, 0.2)).slice(0, 1));
	// 세전이익을 공시하지 않아 영업손익만 알 수 있으면 순이익 변화의 절반 이상을 설명할 때만 사용합니다.
	if (!pretax && share() < 0.5) return {};
	// 순이익의 절반 이상이 법인세수익이면 영업손익만으로 순이익을 낸 것으로 읽히지 않게 법인세를 추가합니다.
	const refund = !told.length && !taxed && tax && tax.effect * way > 0 && net[0] > 0 && -tax.pair[0] >= net[0] / 2;
	// 설명한 항목의 합이 전체 변화보다 훨씬 크거나 결과와 맞지 않으면 반대로 움직인 항목을 마지막에 추가합니다. 세전이익과 순이익의 흑자나 적자가 다르면 법인세를 추가합니다.
	const counter = (one?: Part) => one && opposite.includes(one) && least(one, 0.2);
	const rest = told.length >= room && !slight ? undefined : mixed && !taxed && counter(tax) ? tax : share() > (refund || !(leads || slight) ? 2 : 1.5) || !(agrees() || taxed) ? opposite.find(counter) : undefined;
	if (refund && !rest) told.push(tax);
	const reason = operating && !slight && (against === 'why' || Math.abs(core.effect) >= Math.abs(main.effect) / 2) ? because(of, core, sales, when) : '';
	const stated = (leads && !slight ? [core, ...told] : told).sort(larger).map((one) => ({ ...shifted(one, when), because: one === core ? reason : '' }));
	// 영업손익이 달라진 이유가 다음 항목까지 설명하는 것으로 읽히지 않게 문장을 나눕니다.
	const end = (stated.some(({ because }) => because) ? stated.map((move) => [move]) : [stated]).map((list, i) => `${speak(list, END, i ? also(stated[i - 1]!.word, list[0]!.word) : SUBJECT, ALSO)}.`).join(' ');
	if (rest) told.push(rest);
	// 영업이익을 냈는데 순손실인 회사처럼 설명한 항목만으로 결과를 알 수 없으면, 세전이익과 순이익의 흑자나 적자가 다른 회사는 법인세와 중단영업손익으로, 아니면 영업외손익으로 그 까닭을 설명합니다.
	const level = () => {
		if (taxed || agrees()) return taxed;
		const closed = discontinued.pair[0], decided = tax && pretax && mixed ? ([[TAX, -tax.pair[0]], [['중단영업이익', '중단영업손실'], closed]] as [[string, string], number][]).filter(([, amount]) => amount && amount > 0 === net[0] >= 0) : [];
		if (decided.length) return beats(decided, PRETAX, pretax![0]);
		const beyond = operating && outside && outside.pair[0] >= 0 !== core.pair[0] >= 0 && outside.pair[0] >= 0 === net[0] >= 0 && Math.abs(outside.pair[0]) > Math.abs(core.pair[0]);
		return beyond ? beats([[['영업외이익', '영업외손실'], outside.pair[0]]], ['영업손실', '영업이익'], leads && !slight ? undefined : core.pair[0]) : '';
	};
	const after = [rest && `다만 ${speak([shifted(rest, when)], END)}.`, level()].filter(Boolean).map((text) => ` ${text}`).join('');
	if (leads || (slight && rest) || against === 'none' || (against === 'why' && (!reason || rest))) return { text: end + after, repeats: against === 'none' && stated.length === 1 && !stated[0]!.because && leads && !slight && !rest };
	const [now, before] = core.pair, brief = operating ? earned('영업', core.pair) : shifted(core, when), flipped = now >= 0 !== before >= 0;
	const lead: Move = against === 'why' ? { ...brief, because: reason, size: flipped ? (now >= 0 ? '흑자로' : '적자로') : '', word: flipped ? 'flip' : Math.abs(now) < Math.abs(before) ? 'down' : now >= 0 ? 'up' : 'bigger' } : flat ? { ...brief, size: josa(when, WITH), word: 'same' } : brief;
	const opened = (form: number) => speak([lead], form, against === 'why' ? SUBJECT : TOPIC);
	return { text: (`${opened(BUT)} ${end}`.length > 95 ? `${opened(END)}. 하지만 ${end}` : `${opened(BUT)} ${end}`) + after };
}

/** 이익과 현금의 움직임이 다르거나 손실로 현금이 줄어드는 회사에 현금을 설명합니다. */
function cash({ values, names, scopes }: Ledger, at: number, net: number) {
	const value = (item: Item, i = at) => (scopes[i] === scopes[at] ? (values[item][i] ?? null) : null);
	const [flow, left, held] = [value('cfOperating'), value('cash'), value('cash', at - 1)];
	const known = left != null && held != null, halved = known && left < held / 2, doubled = known && left >= 1e9 && left > held * 2, changed = known && Math.abs(left - held) >= held * 0.02;
	const balance = changed ? `현금및현금성자산은 직전 분기 말 ${won(held, left)}에서 ${josa(won(left, held), INTO)} ${left < held ? '줄었' : '늘었'}습니다.` : left != null ? `분기 말 현금및현금성자산은 ${won(left)}입니다.` : '';
	// 순이익에 비해 적은 금액과, 적자 회사가 남은 현금에 비해 적게 사용한 금액은 설명하지 않습니다. 대신 잔액이 석 달 사이 크게 달라졌으면 잔액을 설명합니다.
	if (flow == null || Math.abs(flow) < Math.max(1e8, Math.abs(net) * (net > 0 ? 0.05 : 0.2), net < 0 && flow < 0 ? (left ?? 0) * 0.05 : 0)) return halved || (doubled && net < 0) ? balance : undefined;
	const amount = josa(won(flow), SUBJECT);
	// 영업활동에서 나간 현금이 줄어든 잔액의 절반보다 적으면 문장을 나누고, 차입이나 증자로 잔액이 늘었으면 대조합니다.
	if (net < 0 && flow < 0) return `영업활동에서 현금 ${amount} 나갔${!balance ? '습니다.' : changed && left > held ? `지만 ${balance}` : changed && held - left > -flow * 2 ? `습니다. ${balance}` : `고 ${balance}`}`;
	if (net > 0 === flow > 0) return undefined;
	const way = Math.sign(flow);
	const result = way < 0 ? `순이익을 냈지만 영업활동에서는 현금 ${amount} 나갔습니다.` : `순손실을 냈지만 영업활동에서는 현금 ${amount} 들어왔습니다.`;
	if (halved || (doubled && way < 0)) return `${result} ${balance}`;
	// 석 달 동안 늘거나 줄어든 자산과 부채입니다. 현금흐름표의 합계와 방향이 같고 순이익과 현금의 차이를 절반 이상 설명할 때만 이유로 사용합니다.
	const half = Math.abs(flow - net) / 2;
	const moves = [...WORKING.assets.map((item) => [item, -1] as const), ...WORKING.debts.map((item) => [item, 1] as const)].flatMap(([item, sign]) => {
		const [now, before] = [value(item), value(item, at - 1)];
		return names[item] && now != null && before != null ? [{ name: names[item], size: won(now - before), word: now > before ? 'up' : 'down', good: 0, cash: way * sign * (now - before) } as const] : [];
	}).sort((a, b) => b.cash - a.cash);
	const used = moves.slice(0, moves[0] && moves[0].cash >= half ? 1 : 2), sum = used.reduce((total, { cash }) => total + cash, 0);
	const stated = (value('cfWorkingCapital') ?? 0) * way;
	return used.every(({ cash }) => cash > 0) && sum >= half && stated >= Math.max(half, sum * 0.7) ? `${result} 석 달 동안 ${speak(used, OF, SUBJECT, SUBJECT)} 영향이 큽니다.` : result;
}

/** 이익이 최근 분기 가운데 가장 많거나 적은지 설명합니다. 결론과 방향이 같을 때만 사용합니다. */
function record({ values, scopes }: Ledger, at: number, way: number, operating: Pair | null) {
	const found = (kind: '영업' | '순', item: Item) => {
		const filed = values[item].slice(0, at + 1).map((value, i) => (scopes[i] === scopes[at] ? value : null));
		const list = filed.slice(filed.lastIndexOf(null) + 1) as number[], now = list.at(-1)!, past = list.slice(0, -1);
		if (list.length < 8 || (way > 0 ? now <= Math.max(0, ...past) : now >= Math.min(...past))) return undefined;
		const [name, text] = way > 0 ? (past.every((value) => value < 0) ? ['손익', '첫 흑자입니다'] : ['이익', '가장 많습니다']) : now >= 0 ? ['이익', '가장 적습니다'] : past.some((value) => value < 0) ? ['손실', '가장 큽니다'] : ['손익', '첫 적자입니다'];
		return `${josa(kind + name, TOPIC)} 최근 ${list.length}개 분기 가운데 ${text}.`;
	};
	// 영업손익은 비교하는 분기보다 10% 넘게 달라졌을 때만 설명합니다.
	return found('순', 'netIncome') ?? (operating && Math.abs(diff(operating)) >= Math.abs(operating[1]) * 0.1 ? found('영업', 'operatingIncome') : undefined);
}

/** 영업이익률의 변화입니다. 0.5%포인트 이상 달라졌고 영업이익, 순이익과 방향이 같을 때만 설명합니다. */
function margin(operating: Pair | null, sales: Pair | null, way: number) {
	// 지분법이익을 매출에 포함하지 않는 지주회사는 영업이익이 매출보다 많습니다.
	if (!sales || !operating || operating.some((profit, i) => profit <= 0 || profit > sales[i]!)) return undefined;
	const [now, before] = both((i) => Math.round((operating[i] / sales[i]) * 1000) / 10);
	return (now - before) * way >= 0.5 && diff(operating) * way > 0 ? `영업이익률은 ${before.toFixed(1)}%에서 ${now.toFixed(1)}%로 ${now > before ? '높아졌' : '낮아졌'}습니다.` : undefined;
}

/** 두 변화를 결론 한 문장으로 연결합니다. 좋아지거나 나빠진 방향이 같으면 이어 주고, 다르면 대조합니다. */
function headline(first: Move, last: Move, when: string) {
	// 매출과 순손실이 함께 줄었으면 순손실은 좋아진 것으로 읽히게 '작아졌습니다'로 표현합니다.
	const loss = (move: Move): Move => (first.good !== last.good && first.word === last.word && move.name.endsWith('손실') ? { ...move, word: 'smaller' } : move);
	const tied = (a: Move, b: Move) => (a.good === b.good ? speak([a, b], END) : `${speak([loss(a)], BUT)} ${speak([loss(b)], END)}`);
	if (first.word === 'same' && last.word === 'same') return `${josa(first.name, WITH)} ${josa(last.name, SUBJECT)} 모두 ${josa(when, WITH)} 비슷했습니다.`;
	// 증감률과 배수가 이어지면 비교하는 분기를 문장 앞에 한 번만 표시하고, 아니면 첫 항목에 연결합니다.
	const { size, word } = first, rate = size.endsWith('%'), times = size.endsWith('배로');
	const since = word === 'flip' ? `${when} ${first.good > 0 ? '적자에서' : '흑자에서'} ${size}` : rate ? `${when}보다 ${size}` : times ? `${when}의 ${size}` : size ? `${when} ${size}` : josa(when, WITH);
	return (rate || times) && !['flip', 'same'].includes(last.word) ? `${when}보다 ${tied(first, last)}.` : `${tied({ ...first, size: since }, last)}.`;
}

/** 비교하는 분기(from)와 보고 있는 분기(at)의 금액으로 결론과 이유를 작성합니다. when은 비교하는 분기의 이름입니다. */
export function openingOf(ledger: Ledger, at: number, from: number, when: string): Opening | null {
	const value = (item: Item, i = at) => ledger.values[item][i] ?? null;
	// 은행, 보험, 증권은 매출과 영업활동 현금흐름의 의미가 달라 사용하지 않습니다.
	const plain = !isFinancial(ledger);
	const of: Of = (item) => {
		if (item === 'revenue' && !plain) return null;
		if (from === at - 4) return ledger.yearly[item][at] ?? null;
		const [now, before] = [value(item), ledger.scopes[from] === ledger.scopes[at] ? value(item, from) : null];
		return now == null || before == null ? null : [now, before];
	};
	const now = value('netIncome'), net = of('netIncome');
	if (now == null) return null;
	const sale = plain ? value('revenue') : null, found = of('revenue');
	const say = (amount: number) => `${amount >= 0 ? '순이익' : '순손실'} ${josa(won(amount), OBJECT)} 냈습니다.`;
	const result = `${sale == null || sale < 0 ? '' : sale ? `매출 ${won(sale)}에 ` : '매출 없이 '}${say(now)}`;
	if (!net) return { title: result, reasons: [`비교할 수 있는 ${when} 금액이 없습니다.`] };

	const sales = found && found[0] >= 0 && found[1] > 0 ? found : null, operating = of('operatingIncome');
	const last = earned('순', net), way = Math.sign(diff(net));
	// 1년 전과 흑자나 적자가 같아도 직전 분기와 다르면 직전 분기의 순이익을, 1년 전과 다르지만 직전 분기와 같으면 이어진 분기의 수를 설명합니다.
	const prior = from === at - 4 && ledger.scopes[at - 1] === ledger.scopes[at] ? value('netIncome', at - 1) : null;
	let run = 1;
	while (at >= run && value('netIncome', at - run) != null && ledger.scopes[at - run] === ledger.scopes[at] && value('netIncome', at - run)! >= 0 === now >= 0) run++;
	const turned = net[1] >= 0 !== now >= 0;
	const flipped = prior == null || prior >= 0 === now >= 0 === !turned ? undefined : turned ? `${ledger.axis[at - run + 1]!.replace('Q', '년 ')}분기부터 ${run}개 분기 연속 ${now >= 0 ? '순이익' : '순손실'}을 냈습니다.` : `직전 분기에는 ${say(prior)}`;
	const money = plain ? cash(ledger, at, now) : undefined, more = money ?? (flipped ? undefined : (record(ledger, at, way, operating) ?? margin(operating, sales, way)));
	const opening = (title: string, ...texts: (string | undefined)[]) => ({ title, reasons: texts.filter((text) => text !== undefined) });
	const profit = operating && earned('영업', operating), first = sales ? moved('매출', sales) : profit;
	// 매출이 없거나 순손실의 10분의 1보다 적은 회사는 매출의 증감 대신 금액을 표시합니다.
	if (!first || (sale != null && (sale <= 0 || found) && (!sales || (now < 0 && Math.max(...sales) < Math.min(...net.map(Math.abs)) * 0.1)))) {
		const before = last.word === 'flip' ? `${when}에는 ${say(net[1])}` : last.word === 'same' ? `${speak([{ ...last, size: josa(when, WITH) }], END)}.` : `${when}보다 ${speak([last], END)}.`;
		return opening(result, [before, cause(of, net, sales, when, 'brief').text].filter(Boolean).join(' '), flipped, money);
	}
	// 결론은 순이익과 반대로 움직인 항목을 대조합니다. 매출이 비슷하거나 순이익과 같은 방향이면 매출 대신 반대로 움직인 영업이익을 사용합니다. 순이익이 좋아졌는데 영업이익이 나빠진 회사는 좋은 소식으로만 읽히지 않게 항상 영업이익을 사용합니다.
	const size = (pair: Pair) => Math.max(...pair.map(Math.abs));
	const against = !!(sales && profit && last.good && (last.good > 0 || first.good !== -last.good) && profit.good === -last.good && Math.abs(diff(operating)) >= Math.abs(diff(net)) * (last.good > 0 ? 0.05 : 0.1) && size(operating) >= size(net) * 0.1);
	const why = cause(of, net, sales, when, against ? 'why' : sales ? 'brief' : 'none');
	return opening(headline(against ? profit! : first, last, when), why.repeats && (flipped ?? more) ? undefined : why.text, flipped, more);
}

/** 결론과 이유에 사용한 용어의 뜻입니다. 앞에 있는 용어부터 세 개까지 표시합니다. */
const TERMS: [find: RegExp, name: string, text: string][] = [
	[/영업외(손익|이익|손실)/, '영업외손익', '이자, 환율, 투자, 자산 처분처럼 영업활동 밖에서 생긴 손익'],
	[/기타(손익|이익|손실|수익|비용)/, '기타손익', '자산의 처분과 손상, 환율처럼 영업활동 밖에서 생긴 손익'],
	[/금융(손익|이익|손실|수익|비용)/, '금융손익', '이자, 환율, 금융상품에서 생긴 손익'],
	[/지분법(손익|이익|손실)/, '지분법손익', '경영에 영향을 줄 만큼 지분을 보유한 회사의 손익 가운데 이 회사의 몫'],
	[/중단영업(손익|이익|손실)/, '중단영업손익', '매각하거나 그만두는 사업에서 생긴 손익'],
	[/세전(손익|이익|손실)/, '세전손익', '법인세를 빼기 전의 이익이나 손실'],
	[/법인세수익|법인세[가는도] (?:[^.]|\.\d)*수익/, '법인세수익', '돌려받거나 앞으로 줄어들 법인세를 이익에 더한 금액'],
	[/순이자(손익|이익|손실)/, '순이자손익', '받은 이자에서 지급한 이자를 뺀 금액'],
	[/순수수료(손익|이익|손실)/, '순수수료손익', '받은 수수료에서 지급한 수수료를 뺀 금액'],
	[/신용손실/, '신용손실', '빌려준 돈 가운데 돌려받지 못할 것으로 예상한 금액'],
	[/계약부채/, '계약부채', '제품이나 서비스를 제공하기 전에 미리 받은 대금'],
	[/계약자산/, '계약자산', '제품이나 서비스를 제공했지만 아직 청구하지 않은 대금'],
	[/^(순이익을 냈지만 |순손실을 냈지만 )?영업활동에서/, '영업활동 현금흐름', '영업하면서 실제로 들어오고 나간 현금. 외상 대금, 재고, 감가상각비 때문에 순이익과 다름'],
	[/영업(손익|이익|손실)[은이도]/, '영업이익', '본업에서 얻은 이익'],
	[/매출원가/, '매출원가', '판매한 제품과 서비스를 만들거나 사 오는 데 든 비용']
];
export const termsOf = ({ title, reasons }: Opening) => TERMS.filter(([find]) => [title, ...reasons].some((text) => find.test(text))).slice(0, 3).map(([, name, text]) => ({ name, text }));

/** 결론 아래에 한 줄씩 표시하는 수치입니다. 모두 높을수록 좋습니다. state는 증감 대신 표시하는 상태, text는 단위를 사용하지 않는 표시 방법입니다. */
export interface Gauge {
	name: string;
	unit: string;
	digits?: number;
	values: (number | null)[];
	state?: (value: number) => [text: string, good: boolean];
	text?: (value: number) => string;
}
/** 모든 회사에 같은 항목을 사용하는 다섯 수치입니다. 은행, 보험, 증권은 매출과 현금 대신 자본을 표시합니다. */
export function standing({ values }: Ledger): Gauge[] {
	const money = (name: string, item: Item, state?: Gauge['state']): Gauge => ({ name, unit: '', values: values[item], state, text: (value) => (value < 0 ? '−' : '') + won(value) });
	const plain = !isFinancial({ values });
	return [
		...(plain ? [money('매출', 'revenue')] : []), money('영업이익', 'operatingIncome'), money('순이익', 'netIncome'),
		...(plain ? [money('영업활동 현금흐름', 'cfOperating', (value) => (value < 0 ? ['현금 유출', false] : ['현금 유입', true])), money('현금및현금성자산', 'cash')] : [money('자본총계', 'equity')])
	].filter((gauge) => gauge.values.some((value) => value != null));
}
/** 비교하는 금액보다 달라진 비율입니다. 손실은 손실이 얼마나 달라졌는지 표시하고, 열 배가 넘으면 표시하지 않습니다. */
export function change(now: number, before: number) {
	if (now === before) return '변동 없음';
	if (!now || !before) return '';
	if (now > 0 !== before > 0) return now > 0 ? '흑자 전환' : '적자 전환';
	const ratio = now / before;
	if (ratio >= 10 || ratio <= 0.1) return '';
	const size = ratio >= 3 ? `${ratio.toFixed(1).replace('.0', '')}배` : `${Math.abs((ratio - 1) * 100).toFixed(1)}%`;
	if (now < 0) return `손실 ${size}${ratio >= 3 ? '' : ratio > 1 ? ' 증가' : ' 감소'}`;
	return ratio >= 3 ? size : (ratio > 1 ? '+' : '−') + size;
}
