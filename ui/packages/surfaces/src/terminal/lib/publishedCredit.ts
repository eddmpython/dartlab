import type { LensProductBundle } from '@dartlab/ui-contracts';
import type { Bilingual, Credit, CreditTrack, Num } from './types';

const AXIS_EN: Record<string, string> = {
	채무상환능력: 'Debt service',
	자본구조: 'Capital structure',
	유동성: 'Liquidity',
	현금흐름: 'Cash flow',
	사업안정성: 'Business stability',
	재무신뢰성: 'Reporting quality',
	공시리스크: 'Disclosure risk'
};

const amount = (v: unknown): Num => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export function publishedCredit(bundle: LensProductBundle | null): Credit | null {
	const product = bundle?.products.credit;
	if (!product || product.status === 'blocked' || product.status === 'notApplicable') return null;
	const { healthScore, pdEstimate, axes } = product.payload;
	const { period, asOf } = product.time;
	const quarterly = period?.includes('Q');
	return {
		grade: product.conclusion.label,
		healthScore: amount(healthScore),
		pd: amount(pdEstimate),
		tracks: (Array.isArray(axes) ? (axes as { name: string; score: number }[]) : []).map(
			({ name, score }): CreditTrack => ({ kr: name, en: AXIS_EN[name] ?? name, score: Math.round(100 - score) })
		),
		basis: {
			kr: `${quarterly ? `${period} · 12개월` : `FY${period}`} 기준, ${asOf} 산출`,
			en: `${quarterly ? `${period} · 12 months` : `FY${period}`}, graded ${asOf}`
		}
	};
}

export function creditUnavailable(bundle: LensProductBundle | null): Bilingual {
	if (!bundle) return {
		kr: '발행된 신용등급이 없습니다. 등급은 국내 상장사를 대상으로 매주 산출합니다.',
		en: 'No credit grade has been published. Grades are computed weekly for companies listed in Korea.'
	};
	const product = bundle.products.credit;
	const withheld = product?.gaps.find((gap) => gap.id === 'credit.calibration')?.reason;
	return withheld
		? { kr: withheld, en: 'The credit engine withheld a grade: a financial company, or too few disclosed figures.' }
		: { kr: '등급에 필요한 재무제표가 부족하여 신용등급을 산출하지 못했습니다.', en: 'No grade: the financial statements needed for a credit grade are incomplete.' };
}

export function creditScores({ healthScore, pd }: Credit): Bilingual {
	const join = (health: string, probability: string) =>
		[healthScore != null && `${health} ${Math.round(healthScore)}/100`, pd != null && `${probability} ${pd.toFixed(2)}%`].filter(Boolean).join(' · ');
	return { kr: join('건전도', '부도확률'), en: join('health', 'PD') };
}
