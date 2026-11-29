// 기업 페이지(/company/<코드>) · 한 회사의 이야기 글, 카드뉴스, 핵심 숫자, 업종 위치를 빌드할 때 모아 HTML 에 넣는다.
// 글이나 카드뉴스가 있는 회사만 만든다. 숫자는 사이트를 빌드할 때마다 공시 재무에서 새로 넣는다.
import { error } from '@sveltejs/kit';
import { isKrStockCode } from '@dartlab/ui-contracts';
import { getCompanyPosts } from '$lib/blog/posts';
import { companyAnnual, companyCards, companyPageCodes, industryPlace } from '$lib/server/companyData';
import type { Currency } from '$lib/report/format';
import type { CompanyAnnualFinance } from '@dartlab/ui-runtime/data/finance/annual';
import type { EntryGenerator, PageServerLoad } from './$types';

export const prerender = true;

/** 글이나 카드뉴스가 있는 회사만 미리 만든다. */
export const entries: EntryGenerator = async () => (await companyPageCodes()).map((code) => ({ code }));

/** 1억 단위 값 → '4조 9,636억원', '3,910억 달러' 처럼 읽는 글. */
function eokLabel(value: number, currency: Currency): string {
	const sign = value < 0 ? '-' : '';
	const abs = Math.round(Math.abs(value));
	const jo = Math.floor(abs / 10000);
	const eok = abs % 10000;
	const unit = currency === 'USD' ? ' 달러' : '원';
	if (jo === 0) return `${sign}${eok.toLocaleString('ko-KR')}억${unit}`;
	return `${sign}${jo.toLocaleString('ko-KR')}조${eok ? ` ${eok.toLocaleString('ko-KR')}억` : ''}${unit}`;
}

/** 전년 대비 변화 글. 전년이 적자였거나 0이면 비율 대신 흑자·적자 전환만 쓴다. */
function changeLabel(current: number, prior: number | null | undefined): string {
	if (prior == null) return '';
	if (prior > 0 && current < 0) return '적자 전환';
	if (prior < 0 && current > 0) return '흑자 전환';
	if (prior <= 0) return '';
	const pct = ((current - prior) / prior) * 100;
	return `전년보다 ${pct >= 0 ? '+' : ''}${pct.toFixed(1)}%`;
}

interface CompanyNumber {
	label: string;
	value: string;
	change: string;
}

/** 최근 사업연도의 매출, 영업이익, 영업이익률, 순이익. */
function headlineNumbers(annual: CompanyAnnualFinance | null, currency: Currency): { year: string; scope: string; items: CompanyNumber[]; opMargin: number | null } | null {
	if (!annual?.asOf) return null;
	const row = (key: string) => annual.is.find((r) => r.key === key)?.values ?? [];
	const revenue = row('revenue');
	const op = row('operatingIncome');
	const net = row('netIncome');
	const items: CompanyNumber[] = [];
	if (revenue[0] != null) items.push({ label: '매출', value: eokLabel(revenue[0], currency), change: changeLabel(revenue[0], revenue[1]) });
	if (op[0] != null) items.push({ label: '영업이익', value: eokLabel(op[0], currency), change: changeLabel(op[0], op[1]) });
	let opMargin: number | null = null;
	if (revenue[0] && op[0] != null) {
		opMargin = Math.round((op[0] / revenue[0]) * 1000) / 10;
		const prior = revenue[1] && op[1] != null ? Math.round((op[1] / revenue[1]) * 1000) / 10 : null;
		const diff = prior == null ? '' : `전년보다 ${opMargin - prior >= 0 ? '+' : ''}${(opMargin - prior).toFixed(1)}%p`;
		items.push({ label: '영업이익률', value: `${opMargin.toFixed(1)}%`, change: diff });
	}
	if (net[0] != null) items.push({ label: '순이익', value: eokLabel(net[0], currency), change: changeLabel(net[0], net[1]) });
	return items.length ? { year: annual.asOf, scope: annual.scope === 'OFS' ? '별도' : '연결', items, opMargin } : null;
}

export const load: PageServerLoad = async ({ params, fetch }) => {
	const code = params.code;
	const posts = getCompanyPosts(code);
	const cards = (await companyCards()).filter((card) => card.code === code);
	if (posts.length === 0 && cards.length === 0) throw error(404, `기업 페이지가 없는 회사입니다: ${code}`);

	const story = posts.find((post) => post.category === 'company-reports') ?? posts[0] ?? null;
	const corpName = story?.corpName || cards[0]?.name || code;
	const kr = isKrStockCode(code);
	const { annual: finance, currency } = await companyAnnual(code);
	const numbers = headlineNumbers(finance, currency);
	const place = kr ? await industryPlace(code, numbers?.opMargin ?? null, fetch) : null;

	return {
		code,
		corpName,
		kr,
		story,
		// 맨 위 이야기 카드에 이미 올린 글은 아래 글 목록에서 뺀다.
		posts: posts.filter((post) => post.slug !== story?.slug),
		cards,
		numbers,
		// 공시 재무 표는 최신 연도가 앞이라, 그래프는 왼쪽에서 오른쪽으로 시간이 가게 뒤집는다.
		chart: finance?.charts.is ? [...finance.charts.is].reverse() : null,
		// 핵심 숫자와 그래프의 금액 단위. 한국 회사는 억원, 미국 회사는 억 달러다.
		amountUnit: currency === 'USD' ? '억 달러' : '억원',
		place
	};
};
