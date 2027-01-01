// DartLab Terminal · 공유 UI 헬퍼 (bilingual 해석 · tone 클래스 · 포맷).
import type { Bilingual, Company, Lang, Tone } from '../lib/types';

type MaybeBilingual = Bilingual | { kr?: string; en?: string } | string | null | undefined;

export function tx(obj: MaybeBilingual, lang: Lang): string {
	if (obj == null) return '';
	if (typeof obj === 'string') return obj;
	return obj[lang] || obj.kr || obj.en || '';
}
// compact 라벨 · 현재 언어 1개만 (dense)
export function txc(obj: MaybeBilingual, lang: Lang): string {
	if (obj == null) return '';
	if (typeof obj === 'string') return obj;
	return lang === 'en' ? obj.en || obj.kr || '' : obj.kr || obj.en || '';
}

export function toneClass(t: Tone | string | undefined): string {
	return (
		{ up: 'tUp', down: 'tDn', good: 'tGood', warn: 'tWarn', neutral: 'tNeu' } as Record<string, string>
	)[t || 'neutral'] || 'tNeu';
}
// 등급 표시 · 글자는 본문 색이고 앞의 점 색으로 등급을 보인다(우수 보라, 양호 연보라, 주의 주황, 위험 빨강, 판단 없음 회색).
// 증감 색(빨강 상승, 파랑 하락)과 섞이지 않게 등급은 이 클래스만 쓴다.
export function gradeClass(t: Tone | string | undefined): string {
	return (
		'gDot ' +
		(({ up: 'gUp', good: 'gGood', warn: 'gWarn', down: 'gDn', neutral: 'gNeu' } as Record<string, string>)[t || 'neutral'] || 'gNeu')
	);
}
// 파생 신용은 다섯 항목이 모두 공시된 회사만 산출한다. 산출하지 않은 회사는 없는 항목을 밝힌다.
export function creditMissing(co: Company, lang: Lang): string {
	const f = co.fundamentals;
	const missing = [
		f.dr == null && { kr: '부채비율', en: 'debt ratio' },
		f.cr == null && { kr: '유동비율', en: 'current ratio' },
		f.opm == null && { kr: '영업이익률', en: 'operating margin' },
		co.financials.cf.op == null && { kr: '영업현금흐름', en: 'operating cash flow' },
		f.roe == null && { kr: 'ROE', en: 'ROE' }
	].filter((item) => !!item);
	const names = missing.map((item) => item[lang]).join(', ');
	return lang === 'en' ? `No derived credit: ${names} not available (${f.basis}).` : `신용 산출 불가: ${names} 값 없음 (${f.basis}).`;
}
export function chgClass(n: number | null | undefined): string {
	return n != null && n > 0 ? 'tUp' : n != null && n < 0 ? 'tDn' : 'tNeu';
}

export function fmtNum(n: number | null | undefined, d = 0): string {
	if (n == null || Number.isNaN(n)) return '·';
	return n.toLocaleString('en-US', { minimumFractionDigits: d, maximumFractionDigits: d });
}
export function fmtAbbr(n: number | null | undefined): string {
	if (n == null || Number.isNaN(n)) return '·';
	const a = Math.abs(n);
	if (a >= 1e12) return (n / 1e12).toFixed(2) + 'T';
	if (a >= 1e9) return (n / 1e9).toFixed(2) + 'B';
	if (a >= 1e6) return (n / 1e6).toFixed(1) + 'M';
	if (a >= 1e3) return (n / 1e3).toFixed(0) + 'K';
	return '' + n;
}
export function sign(n: number | null | undefined, d = 2): string {
	if (n == null || Number.isNaN(n)) return '·';
	return (n > 0 ? '+' : '') + fmtNum(n, d);
}
// 미니 스파크라인 polyline points (min-max 정규화) · 티커 스트립·KPI·좌측 레일 공유
export function sparkPts(s: number[], w = 34, h = 11): string {
	const lo = Math.min(...s);
	const hi = Math.max(...s);
	const rng = hi - lo || 1;
	return s.map((v, i) => `${((i / (s.length - 1)) * w).toFixed(1)},${(h - ((v - lo) / rng) * (h - 1.5) - 0.75).toFixed(1)}`).join(' ');
}

// heat color for sector/change cells (zip 팔레트: 상승=초록, 하락=빨강)
export function heat(v: number, max = 1): string {
	const t = Math.max(-1, Math.min(1, v / max));
	if (t >= 0) return `rgba(52, 211, 153, ${0.06 + t * 0.45})`;
	return `rgba(240, 97, 111, ${0.06 + -t * 0.45})`;
}

// 'LIVE' 라벨 금지 · 모든 소스가 EOD·일배치·분기공시 캐시(실시간 아님). 실데이터/파생만 구분.
export const PROV: Record<string, { kr: string; en: string; cls: string; t: Bilingual }> = {
	real: { kr: '실데이터', en: 'REAL', cls: 'pReal', t: { kr: '공시·시세 원천 실데이터 (EOD·일배치)', en: 'real source data (EOD · daily batch)' } },
	derived: { kr: '파생', en: 'DERIVED', cls: 'pDeriv', t: { kr: '실데이터에서 계산 (엔진출력 아님)', en: 'computed from real data' } },
	wire: { kr: '재구성', en: 'RECON', cls: 'pWire', t: { kr: '실 지표 기반 재구성', en: 'reconstructed from real metrics' } }
};
