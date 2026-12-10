// 오늘의 주요 공시. 터미널과 같은 시장 공시 목록(runtime filing.marketFeed)을 브라우저에서 받아
// 가장 최근 날짜의 한국 상장사 공시 가운데 아래 분류만 남긴다. 터미널의 6탭 분류(marketFeedCategory)는
// 임원 소유 보고 같은 지분 공시까지 신호로 묶어 첫 화면 10줄을 채우므로, 첫 화면은 회사 사정이 바로
// 보이는 공시 이름만 고른다. 같은 회사의 같은 분류는 한 줄만 둔다.
import { isKrStockCode } from '@dartlab/ui-contracts';
import type { HomeFiling, HomeFilings } from './homeTypes';

// 빨강·파랑은 숫자의 증감에만 쓰므로 분류 색에서 뺀다.
const RULES: { test: RegExp; category: string; color: string }[] = [
	{ test: /단일판매|공급계약/, category: '계약', color: '#0f766e' },
	{ test: /자기주식/, category: '자사주', color: '#b45309' },
	{ test: /배당/, category: '배당', color: '#15803d' },
	{ test: /최대주주/, category: '최대주주', color: '#6b21a8' },
	{ test: /유상증자|무상증자/, category: '증자', color: '#be185d' },
	{ test: /타법인주식/, category: '지분 취득', color: '#0e7490' },
	{ test: /매출액또는손익|잠정\)?실적/, category: '실적', color: '#c2410c' }
];

function plainName(reportNm: string): { name: string; corrected: boolean } {
	let name = reportNm.replace(/\s+/g, '').replace(/ㆍ/g, '·');
	const corrected = /\[[^\]]*정정\]/.test(name);
	name = name.replace(/^\[[^\]]*\]/, '');
	name = name.replace(/^주요사항보고서\((.*)\)$/, '$1');
	return { name, corrected };
}

/** 가장 최근 날짜의 주요 공시. 받지 못하면 null 이다. */
export async function loadTodayFilings(limit = 10): Promise<HomeFilings | null> {
	const { getPublicRuntime } = await import('$lib/runtime/publicRuntime');
	const feed = await getPublicRuntime().filing.marketFeed().catch(() => []);
	const picked = feed
		.filter((row) => isKrStockCode(row.stockCode) && row.rceptDate)
		.map((row) => ({ row, rule: RULES.find((r) => r.test.test(row.reportNm.replace(/\s+/g, ''))) }))
		.filter((hit): hit is { row: (typeof feed)[number]; rule: (typeof RULES)[number] } => !!hit.rule);
	if (picked.length === 0) return null;
	// 아침처럼 오늘 공시가 아직 적으면 주요 공시가 있는 가장 최근 날짜를 쓴다.
	const date = picked.reduce((max, hit) => (hit.row.rceptDate > max ? hit.row.rceptDate : max), '');
	const seen = new Set<string>();
	const rows: HomeFiling[] = [];
	for (const { row, rule } of picked) {
		if (row.rceptDate !== date) continue;
		const key = `${row.stockCode}|${rule.category}`;
		if (seen.has(key)) continue;
		seen.add(key);
		rows.push({
			rceptNo: row.rceptNo,
			stockCode: row.stockCode,
			corpName: row.corpName,
			category: rule.category,
			color: rule.color,
			...plainName(row.reportNm),
			url: row.url
		});
	}
	return { date, total: rows.length, rows: rows.slice(0, limit) };
}
