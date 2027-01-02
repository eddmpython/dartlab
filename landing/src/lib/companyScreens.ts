import { commonStockCode, isKrStockCode } from '@dartlab/ui-contracts';

export interface CompanyCondition {
	period: string;
	vs: string[];
}

export type ScreenKey = 'overview' | 'viewer' | 'terminal' | 'report' | 'map' | 'compare';

export interface CompanyScreen {
	key: ScreenKey;
	label: string;
	en: string;
	href: string;
}

const LABELS: { key: ScreenKey; label: string; en: string }[] = [
	{ key: 'overview', label: '개요', en: 'Company' },
	{ key: 'viewer', label: '공시뷰어', en: 'Viewer' },
	{ key: 'terminal', label: '터미널', en: 'Terminal' },
	{ key: 'report', label: '보고서', en: 'Report' },
	{ key: 'map', label: '산업지도', en: 'Map' },
	{ key: 'compare', label: '기업 비교', en: 'Compare' }
];

export function splitCodes(value: string | null): string[] {
	return (value ?? '').split(',').filter(Boolean);
}

export function readCondition(params: Pick<URLSearchParams, 'get'>): CompanyCondition {
	const codes = splitCodes(params.get('codes'));
	return {
		period: params.get('period') ?? '',
		vs: codes.length ? codes.slice(1) : splitCodes(params.get('vs'))
	};
}

export function requestedCompany(requested: string, companies: { code: string; name: string }[]): { code: string; notice: string } {
	const code = requested.trim().toUpperCase();
	const common = commonStockCode(code);
	const company = common && companies.find((candidate) => candidate.code === common);
	if (!company) return { code, notice: '' };
	return { code: company.code, notice: `요청한 ${code} 종목은 우선주입니다. 같은 회사의 보통주 ${company.name}(${company.code}) 화면을 표시합니다.` };
}

function query(params: Record<string, string[]>): string {
	const parts = Object.entries(params)
		.map(([key, values]) => [key, values.filter(Boolean)] as const)
		.filter(([, values]) => values.length)
		.map(([key, values]) => `${key}=${values.map(encodeURIComponent).join(',')}`);
	return parts.length ? `?${parts.join('&')}` : '';
}

export function comparisonHref(base: string, codes: string[], period: string): string {
	return `${base}/compare${query({ codes, period: [period] })}`;
}

export function companyHrefs(base: string, code: string, condition: CompanyCondition): Record<ScreenKey, string> {
	const period = [condition.period];
	const vs = condition.vs.filter((other) => other !== code);
	const path = encodeURIComponent(code);
	return {
		overview: `${base}/company/${path}${query({ period, vs })}`,
		viewer: `${base}/viewer/company/${path}${query({ period, vs })}`,
		terminal: `${base}/terminal${query({ sym: [code], period, vs })}`,
		report: `${base}/report${query({ sym: [code], period, vs })}`,
		map: `${base}/map${query({ focus: [code], period, vs })}`,
		compare: comparisonHref(base, [code, ...vs], condition.period)
	};
}

export function companyScreens(
	base: string,
	code: string,
	condition: CompanyCondition,
	has: { overview: boolean; map?: boolean }
): CompanyScreen[] {
	const hrefs = companyHrefs(base, code, condition);
	const onMap = (has.map ?? true) && isKrStockCode(code);
	const opens: Partial<Record<ScreenKey, boolean>> = { overview: has.overview, map: onMap, compare: onMap };
	return LABELS.filter(({ key }) => opens[key] ?? true).map((item) => ({ ...item, href: hrefs[item.key] }));
}
