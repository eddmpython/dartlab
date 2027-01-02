import type { Lang } from './types';

export interface SymbolMatch {
	requested: string;
	shown: string | null;
	gap: 'preferred' | 'noFinance' | 'unknown' | null;
}

export function symbolNotice({ requested, gap }: SymbolMatch, current: { code: string; name: string } | null, lang: Lang): string {
	if (!gap) return '';
	const company = current && `${current.name}(${current.code})`;
	if (lang === 'en') {
		if (gap === 'preferred') return `${requested} is a preferred share. Showing the common stock of the same company, ${company}.`;
		const reason = gap === 'noFinance' ? `No financial data is provided for ${requested} (REIT, SPAC, ETF and similar).` : `${requested} is not in the list of listed companies. It may be delisted or mistyped.`;
		return `${reason} ${company ? `Still showing ${company}.` : 'Choose another company.'}`;
	}
	if (gap === 'preferred') return `요청한 ${requested} 종목은 우선주입니다. 같은 회사의 보통주 ${company} 화면을 표시합니다.`;
	const reason = gap === 'noFinance' ? `요청한 ${requested} 종목은 재무 자료를 제공하지 않습니다(리츠, 스팩, ETF 등).` : `요청한 ${requested} 종목은 상장 종목 목록에 없습니다. 상장폐지되었거나 종목코드가 다를 수 있습니다.`;
	return `${reason} ${company ? `현재 화면은 ${company}입니다.` : '다른 회사를 선택하십시오.'}`;
}
