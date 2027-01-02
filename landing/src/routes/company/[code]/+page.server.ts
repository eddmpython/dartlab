// 기업 페이지(/company/<코드>) · 한 회사의 이야기 글, 카드뉴스, 핵심 숫자, 최근 분기, 산업지도 위치를 빌드할 때 모아 HTML 에 넣는다.
// 기업 한눈에는 대조를 완료한 공시 해설을 사용합니다. 연간·분기 실적은 빌드 시 갱신합니다.
import { error } from '@sveltejs/kit';
import { isKrStockCode } from '@dartlab/ui-contracts';
import { getCompanyPosts } from '$lib/blog/posts';
import { companyStudy } from '$lib/companyStudy/study.server';
import { companyAnnual, companyCards, companyFinance, companyMarket, companyPageCodes, industryPlace } from '$lib/server/companyData';
import { PUBLISHED_CARD_NEWS, PUBLISHED_REELS } from '$lib/instagram';
import type { Currency } from '$lib/report/format';
import type { CompanyAnnualFinance, CompanyQuarterlyFinance, FinanceStmtRow, MarginRow } from '@dartlab/ui-runtime/data/finance/annual';
import type { EntryGenerator, PageServerLoad } from './$types';

export const prerender = true;

/** 공시 해설이나 게시물이 있는 회사의 페이지를 생성합니다. */
export const entries: EntryGenerator = async () => (await companyPageCodes()).map((code) => ({ code }));

/** 1억 단위 값 → '4조 9,636억', '3,910억 달러' 처럼 읽는 글. 한국 회사는 원을 붙이지 않는다. */
function eokLabel(value: number, currency: Currency): string {
	const sign = value < 0 ? '-' : '';
	const abs = Math.round(Math.abs(value));
	const jo = Math.floor(abs / 10000);
	const eok = abs % 10000;
	const unit = currency === 'USD' ? ' 달러' : '';
	if (jo === 0) return `${sign}${eok.toLocaleString('ko-KR')}억${unit}`;
	return `${sign}${jo.toLocaleString('ko-KR')}조${eok ? ` ${eok.toLocaleString('ko-KR')}억` : ''}${unit}`;
}

/** 분기 표의 짧은 금액 · 1조 이상은 '1.41조', 그 아래는 '2,580억'. */
function eokShort(value: number | null): string {
	if (value == null) return '-';
	if (Math.abs(value) >= 10000) return `${(value / 10000).toFixed(2)}조`;
	return `${Math.round(value).toLocaleString('ko-KR')}억`;
}

/** 전년 대비 변화. up·down 은 화면에서 빨강·파랑으로 그린다. 전년이 적자였거나 0이면 비율 대신 흑자·적자 전환만 쓴다. */
interface Change {
	dir: 'up' | 'down' | 'flat';
	text: string;
}

const dirOf = (change: number): Change['dir'] => (change > 0 ? 'up' : change < 0 ? 'down' : 'flat');

function changeOf(current: number, { before, growth }: FinanceStmtRow): Change | null {
	if (before == null || growth == null) return null;
	if (before > 0 && current < 0) return { dir: 'down', text: '적자 전환' };
	if (before < 0 && current > 0) return { dir: 'up', text: '흑자 전환' };
	return before > 0 ? { dir: dirOf(growth), text: `${Math.abs(growth).toFixed(1)}%` } : null;
}

function marginChange(current: number, { before }: MarginRow): Change | null {
	if (before == null) return null;
	const diff = Math.round((current - before) * 10) / 10;
	return { dir: dirOf(diff), text: `${Math.abs(diff).toFixed(1)}%p` };
}

interface CompanyNumber {
	label: string;
	value: string;
	change: Change | null;
}

/** 최근 사업연도의 매출, 영업이익, 영업이익률, 순이익. */
function headlineNumbers(annual: CompanyAnnualFinance | null, currency: Currency): { year: string; scope: string; items: CompanyNumber[]; opMargin: number | null } | null {
	if (!annual?.asOf) return null;
	const items: CompanyNumber[] = [];
	const add = (key: string, label: string) => {
		const row = annual.is.find((r) => r.key === key);
		const value = row?.values[0];
		if (row && value != null) items.push({ label, value: eokLabel(value, currency), change: changeOf(value, row) });
	};
	add('revenue', '매출');
	add('operatingIncome', '영업이익');
	const opMargin = annual.opMargin.values[0] ?? null;
	if (opMargin != null) items.push({ label: '영업이익률', value: `${opMargin.toFixed(1)}%`, change: marginChange(opMargin, annual.opMargin) });
	add('netIncome', '순이익');
	return items.length ? { year: annual.asOf, scope: annual.scope === 'OFS' ? '별도' : '연결', items, opMargin } : null;
}

/** '26Q3' → '2026년 3분기'. */
function quarterLabel(period: string): string {
	const m = period.match(/^(\d{2})Q([1-4])$/);
	return m ? `20${m[1]}년 ${m[2]}분기` : period;
}

/** 받침 있는 글자로 끝나면 '으로', 없거나 ㄹ 받침이면 '로'. */
function withRo(text: string): string {
	const last = text.charCodeAt(text.length - 1) - 0xac00;
	if (last < 0 || last >= 11172) return '로';
	const final = last % 28;
	return final === 0 || final === 8 ? '로' : '으로';
}

/** 최근 분기 요약 · 최신 분기의 매출과 전년 같은 분기 대비 변화, 영업이익률, 최근 4개 분기 표. */
function latestQuarter(quarterly: CompanyQuarterlyFinance | null) {
	if (!quarterly?.asOf) return null;
	const row = (key: string) => quarterly.is.find((r) => r.key === key);
	const revenue = row('revenue');
	const op = row('operatingIncome');
	const last = quarterly.periods.length - 1;
	const rev = revenue?.values[last];
	if (!revenue || rev == null) return null;
	const margin = (i: number) => quarterly.opMargin.values[i] ?? null;
	const revenueText = eokLabel(rev, 'KRW');
	const rows = [];
	for (let i = last; i >= Math.max(0, last - 3); i--) {
		rows.push({ label: quarterLabel(quarterly.periods[i]), revenue: eokShort(revenue.values[i]), op: eokShort(op?.values[i] ?? null), opMargin: margin(i) });
	}
	return {
		label: quarterLabel(quarterly.periods[last]),
		revenue: revenueText,
		revenueRo: withRo(revenueText),
		change: changeOf(rev, revenue),
		opMargin: margin(last),
		rows
	};
}

export const load: PageServerLoad = async ({ params, fetch }) => {
	const code = params.code;
	const posts = getCompanyPosts(code);
	const cards = (await companyCards()).filter((card) => card.code === code);
	// 인스타그램에 릴스나 카드뉴스만 게시한 회사도 기업 페이지를 만든다(게시물이 이 페이지로 연결된다).
	const published = [...PUBLISHED_CARD_NEWS, ...PUBLISHED_REELS].find((item) => item.code === code);
	const study = companyStudy(code);
	if (!study && posts.length === 0 && cards.length === 0 && !published) throw error(404, `기업 페이지가 없는 회사입니다: ${code}`);

	const story = posts.find((post) => post.category === 'company-reports') ?? posts[0] ?? null;
	const corpName = study?.profile.name || story?.corpName || cards[0]?.name || published?.corpName || code;
	const kr = isKrStockCode(code);
	const { annual: finance, currency } = await companyAnnual(code);
	const numbers = headlineNumbers(finance, currency);
	const [place, market, quarterly, pageCodes] = await Promise.all([
		kr ? industryPlace(code, numbers?.opMargin ?? null, fetch) : null,
		kr ? companyMarket(code, fetch) : null,
		kr ? companyFinance(code).then((f) => f.quarterly) : null,
		companyPageCodes()
	]);
	const pages = new Set(pageCodes);

	return {
		code,
		study,
		corpName,
		kr,
		market: kr ? market : '미국',
		story,
		// 이야기 글을 앞에 두고 나머지 글을 잇는다.
		posts: story ? [story, ...posts.filter((post) => post.slug !== story.slug)] : posts,
		cards,
		numbers,
		quarter: latestQuarter(quarterly),
		// 공시 재무 표는 최신 연도가 앞이라, 그래프는 왼쪽에서 오른쪽으로 시간이 가게 뒤집는다.
		chart: finance?.charts.is ? [...finance.charts.is].reverse() : null,
		// 핵심 숫자와 그래프의 금액 단위. 한국 회사는 억원, 미국 회사는 억 달러다.
		amountUnit: currency === 'USD' ? '억 달러' : '억원',
		place: place && {
			...place,
			// 공급사는 기업 페이지가 있으면 그 페이지로, 없으면 산업지도에서 그 회사를 연다.
			suppliers: place.suppliers.map((s) => ({ ...s, hasPage: pages.has(s.code) }))
		}
	};
};
