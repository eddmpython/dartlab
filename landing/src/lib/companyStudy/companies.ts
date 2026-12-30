import type { IndexRow } from '@dartlab/ui-contracts';

// 공시를 대조한 기업만 검색 결과와 정적 페이지에 포함합니다.
export const profiles = [
	{
		code: '021240', name: '코웨이', peer: '284740', appliance: true,
		business: '정수기와 공기청정기 등을 대여하고 정기적으로 관리합니다.',
		note: '멤버십을 포함한 전체 제품 기준입니다.',
		products: ['정수기', '공기청정기', '비데', '매트리스', '렌탈']
	},
	{
		code: '284740', name: '쿠쿠홈시스', peer: '021240', appliance: true,
		business: '정수기와 비데 등 생활가전을 판매하거나 대여합니다.',
		note: '일시불에는 금융리스 매출이 포함됩니다.',
		products: ['정수기', '공기청정기', '비데', '렌탈']
	},
	{
		code: '003230', name: '삼양식품', peer: '004370', appliance: false,
		business: '불닭볶음면과 삼양라면 등 면류와 스낵을 제조해 판매합니다.',
		note: '봉지면·용기면·스낵류 등을 포함합니다.',
		products: ['불닭볶음면', '라면', '삼양라면', '면스낵', '소스']
	},
	{
		code: '004370', name: '농심', peer: '003230', appliance: false,
		business: '신라면과 안성탕면 등 라면과 스낵, 음료를 판매합니다.',
		note: '매출에누리 등을 차감하기 전의 라면 매출입니다.',
		products: ['라면', '신라면', '안성탕면', '새우깡', '음료', '백산수']
	}
];

export type Profile = (typeof profiles)[number];
export const profileFor = (code: string) => profiles.find((item) => item.code === code);

/** 검색 색인의 회사명과 종목코드를 우선하고 제품명으로 검색한 기업도 한 번만 표시합니다. */
export function companyMatches(rows: (IndexRow & { market: '한국' | '미국' })[], query: string, limit: number) {
	const q = query.trim().toLowerCase();
	if (!q) return [];
	const starts: typeof rows = [];
	const contains: typeof rows = [];
	for (const row of rows) {
		const name = row.corpName?.toLowerCase() ?? '';
		const code = row.stockCode?.toLowerCase() ?? '';
		if (name.startsWith(q) || code.startsWith(q)) starts.push(row);
		else if (name.includes(q)) contains.push(row);
		if (starts.length >= limit) return starts;
	}
	const results = [...starts, ...contains];
	for (const { code, name, products } of profiles) {
		if (results.some((row) => row.stockCode === code)) continue;
		if (name.includes(q) || code.includes(q) || products.some((item) => item.includes(q.replaceAll(' ', '')))) {
			results.push({ stockCode: code, corpName: name, industry: '', revenue: null, market: '한국' });
		}
	}
	return results.slice(0, limit);
}
