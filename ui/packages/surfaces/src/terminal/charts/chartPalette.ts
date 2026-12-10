// 차트 색 묶음 · 캔버스(klinecharts 지표·오버레이)는 CSS 변수를 읽지 못해 <html data-theme> 를 보고 색을 고른다.
// 'light' | 'dark' 는 사이트(theme.ts)가 정한 화면, '' 는 data-theme 이 없는 로컬 앱(기존 어두운 색 그대로).
// 사이트의 두 화면은 같은 규칙에 바탕 값만 다르다: 빨강·파랑은 증감과 손익(이익 빨강, 손실·낙폭 파랑)에만 쓰고,
// 강조와 전략 선은 보라·주황 계열, 중립은 회색이다.

export type UiTheme = 'light' | 'dark' | '';

/** 지금 화면 밝기 · 그리는 시점에 읽는다(SSR 은 ''). */
export function readTheme(): UiTheme {
	if (typeof document === 'undefined') return '';
	const t = document.documentElement.dataset.theme;
	return t === 'light' || t === 'dark' ? t : '';
}

// 보조선(rgb 문자열): band 적정주가 밴드, refHi·refLo·refPrev 52주 고가·저가·전일종가, evDisc·evReport 공시·실적 마커.
export type ChartPalette = { up: string; dn: string; upWick: string; dnWick: string; flat: string; upRgb: string; dnRgb: string; area: string; gridH: string; gridV: string; axis: string; tick: string; tipText: string; tipBg: string; lastText: string; cross: string; crossBg: string; accentRgb: string; band: string; refHi: string; refLo: string; refPrev: string; evDisc: string; evReport: string; lines: string[] | null };

export function chartPalette(theme: UiTheme | string): ChartPalette {
	if (theme === 'light') {
		return { up: '#d42f33', dn: '#1d64dc', upWick: '#d42f33', dnWick: '#1d64dc', flat: '#8f8c96', upRgb: '212,47,51', dnRgb: '29,100,220', area: '91,63,208', gridH: 'rgba(23,22,29,0.07)', gridV: 'rgba(23,22,29,0.04)', axis: '#e6e3dc', tick: '#5d5b66', tipText: '#17161d', tipBg: 'rgba(255,255,255,0.94)', lastText: '#ffffff', cross: 'rgba(23,22,29,0.45)', crossBg: '#5b3fd0', accentRgb: '91,63,208', band: '91,63,208', refHi: '212,47,51', refLo: '29,100,220', refPrev: '143,140,150', evDisc: '91,63,208', evReport: '224,138,0', lines: ['#5b3fd0', '#e08a00', '#8f8c96', '#2b2160', '#a093e6'] };
	}
	if (theme === 'dark') {
		return { up: '#ff5b5f', dn: '#4f8dff', upWick: '#ff5b5f', dnWick: '#4f8dff', flat: '#8c8999', upRgb: '255,91,95', dnRgb: '79,141,255', area: '143,123,255', gridH: 'rgba(236,235,242,0.06)', gridV: 'rgba(236,235,242,0.03)', axis: '#2c2a36', tick: '#a9a6b6', tipText: '#ecebf2', tipBg: 'rgba(27,26,35,0.94)', lastText: '#ffffff', cross: 'rgba(236,235,242,0.5)', crossBg: '#8f7bff', accentRgb: '143,123,255', band: '143,123,255', refHi: '255,91,95', refLo: '79,141,255', refPrev: '140,137,153', evDisc: '143,123,255', evReport: '240,169,59', lines: ['#8f7bff', '#f0a93b', '#a9a6b6', '#c9bfff', '#6b5bd6'] };
	}
	return { up: '#34d399', dn: '#f0616f', upWick: '#5eead4', dnWick: '#fb7185', flat: '#8b919e', upRgb: '52,211,153', dnRgb: '240,97,111', area: '91,155,240', gridH: 'rgba(48,58,78,0.55)', gridV: 'rgba(38,46,62,0.3)', axis: '#222b3a', tick: '#8b919e', tipText: '#cfd3dc', tipBg: 'rgba(14,17,23,0.85)', lastText: '#0b0e14', cross: 'rgba(255,255,255,0.6)', crossBg: '#ff3f6f', accentRgb: '255,63,111', band: '96,165,250', refHi: '240,97,111', refLo: '96,165,250', refPrev: '139,145,158', evDisc: '34,211,238', evReport: '255,63,111', lines: null };
}

// 전략 슬롯 색은 슬롯을 구분하는 값으로 저장한다(로컬 앱 색). 사이트 화면은 그리는 시점에 같은 순서의 기준 색으로 대응시킨다.
export const LEGACY_STRAT = ['#fbbf24', '#38bdf8', '#a78bfa'];
export const LEGACY_COMBO = '#e879f9';
export const LEGACY_BH = '#8b919e';

// 오버레이·백테스트 레이어 색. rgb 문자열은 투명도를 붙여 쓴다.
export type MarkColors = {
	up: string; dn: string; upRgb: string; dnRgb: string; // 증감·손익
	flatRgb: string; // 중립(미청산 구간, 100 기준선)
	onMark: string; // 증감 색 칸 위 글자
	avwap: string; onAvwap: string; // AVWAP 선과 그 글자 칸
	note: string; noteBg: string; noteBorder: string; // 글 메모
	splitRgb: string; split: string; splitMute: string; // 학습/검증 구간
	chipBg: string; chipText: string; // 매매 마커 가격 칸
	gateRgb: string; // 재무 게이트 구간
	behindRgb: string; // B&H 대비 열위 음영(낙폭 색과 구분)
	strat: string[]; combo: string; bh: string;
	cmp: string[]; // 종목비교 선 3색
	poc: string; // 매물대 최대 거래 가격선
	snapBg: string; snapText: string; // 이미지 저장 바탕과 출처 글자
	hoverInk: string; // 가리킨 점 테두리
};

export function markColors(theme: UiTheme): MarkColors {
	if (theme === 'light') {
		return { up: '#d42f33', dn: '#1d64dc', upRgb: '212,47,51', dnRgb: '29,100,220', flatRgb: '143,140,150', onMark: '#ffffff', avwap: '#e08a00', onAvwap: '#17161d', note: '#2b2160', noteBg: 'rgba(255,255,255,0.94)', noteBorder: 'rgba(91,63,208,0.45)', splitRgb: '91,63,208', split: '#5b3fd0', splitMute: '#8f8c96', chipBg: 'rgba(255,255,255,0.88)', chipText: '#5d5b66', gateRgb: '143,140,150', behindRgb: '143,140,150', strat: ['#5b3fd0', '#e08a00', '#2b2160'], combo: '#a093e6', bh: '#8f8c96', cmp: ['#5b3fd0', '#e08a00', '#2b2160'], poc: 'rgba(91,63,208,0.85)', snapBg: '#ffffff', snapText: '#5d5b66', hoverInk: '#17161d' };
	}
	if (theme === 'dark') {
		return { up: '#ff5b5f', dn: '#4f8dff', upRgb: '255,91,95', dnRgb: '79,141,255', flatRgb: '169,166,182', onMark: '#ffffff', avwap: '#f0a93b', onAvwap: '#121118', note: '#c9bfff', noteBg: 'rgba(27,26,35,0.92)', noteBorder: 'rgba(143,123,255,0.5)', splitRgb: '143,123,255', split: '#8f7bff', splitMute: '#a9a6b6', chipBg: 'rgba(27,26,35,0.8)', chipText: '#a9a6b6', gateRgb: '169,166,182', behindRgb: '169,166,182', strat: ['#8f7bff', '#f0a93b', '#c9bfff'], combo: '#6b5bd6', bh: '#a9a6b6', cmp: ['#8f7bff', '#f0a93b', '#c9bfff'], poc: 'rgba(201,191,255,0.85)', snapBg: '#1b1a23', snapText: '#a9a6b6', hoverInk: '#ecebf2' };
	}
	return { up: '#34d399', dn: '#f0616f', upRgb: '52,211,153', dnRgb: '240,97,111', flatRgb: '139,145,158', onMark: '#0b0e14', avwap: '#fbbf24', onAvwap: '#0b0e14', note: '#fbbf24', noteBg: 'rgba(11,14,20,0.88)', noteBorder: 'rgba(251,191,36,0.5)', splitRgb: '96,165,250', split: '#60a5fa', splitMute: '#8b919e', chipBg: 'rgba(10,14,21,0.72)', chipText: '#aeb6c2', gateRgb: '120,140,170', behindRgb: '167,139,250', strat: LEGACY_STRAT, combo: LEGACY_COMBO, bh: LEGACY_BH, cmp: ['#38bdf8', '#f472b6', '#a3e635'], poc: 'rgba(236, 72, 153,0.85)', snapBg: '#0b0e14', snapText: '#7b828f', hoverInk: '#c8cfdb' };
}

/** 저장된 전략·조합·B&H 색 → 지금 화면의 색. 로컬 앱과 모르는 색은 그대로. */
export function stratColor(c: string | null | undefined, theme: UiTheme): string {
	const v = (c ?? LEGACY_BH).toLowerCase();
	if (!theme) return c ?? LEGACY_BH;
	const m = markColors(theme);
	const i = LEGACY_STRAT.indexOf(v);
	if (i >= 0) return m.strat[i];
	if (v === LEGACY_COMBO) return m.combo;
	if (v === LEGACY_BH) return m.bh;
	return c ?? m.bh;
}

// 재무·거시 카드 계열 색. 로컬 앱 카드는 지표마다 정한 기존 색(파랑·분홍·초록·노랑 등)을 그대로 쓰고,
// 사이트 화면은 그 색을 계열(파랑→보라, 분홍·빨강·주황→주황, 초록→진보라, 보라→연보라, 노랑→연주황, 청록→회색)로 대응시킨다.
// 한 카드 안에서 같은 색이 겹치면 아직 쓰지 않은 순서 색을 쓴다. var(...) 처럼 이미 화면을 따르는 값은 그대로 둔다.
const PAPER_SERIES = {
	light: ['#5b3fd0', '#e08a00', '#2b2160', '#a093e6', '#f3c27a', '#8f8c96'],
	dark: ['#8f7bff', '#f0a93b', '#c9bfff', '#6b5bd6', '#c98a2e', '#a9a6b6']
};
const PAPER_NEUTRAL = { light: '#b8b5bd', dark: '#67646f' };
const SERIES_FAMILY: Record<string, number> = {};
for (const c of ['#5b9bf0', '#60a5fa', '#3b82f6', '#2563eb', '#5681c4', '#38bdf8', '#93c5fd']) SERIES_FAMILY[c] = 0;
for (const c of ['#ec4899', '#f472b6', '#f97316', '#fb923c', '#f0616f', '#ef4444', '#ea4647', '#d65b56', '#e879f9']) SERIES_FAMILY[c] = 1;
for (const c of ['#34d399', '#22c55e', '#10b981', '#3fb950', '#4ade80', '#a3e635']) SERIES_FAMILY[c] = 2;
for (const c of ['#a78bfa', '#c084fc', '#8b5cf6', '#818cf8']) SERIES_FAMILY[c] = 3;
for (const c of ['#fbbf24', '#f59e0b', '#eab308', '#facc15']) SERIES_FAMILY[c] = 4;
for (const c of ['#22d3ee', '#14b8a6', '#2dd4bf', '#06b6d4']) SERIES_FAMILY[c] = 5;
const NEUTRAL_SERIES = new Set(['#64748b', '#475569', '#94a3b8', '#a3a8b3', '#6b7280', '#8b919e', '#9ca3af']);

/** 카드 하나의 계열 색 목록을 지금 화면의 색으로 대응시킨다(로컬 앱은 그대로). */
export function paperSeriesColors(colors: (string | null | undefined)[], theme: UiTheme): string[] {
	if (!theme) return colors.map((c) => c ?? '');
	const pal = PAPER_SERIES[theme];
	const used = new Set<number>();
	return colors.map((c0) => {
		const c = (c0 ?? '').toLowerCase();
		if (!c || c.startsWith('var(')) return c0 ?? '';
		if (NEUTRAL_SERIES.has(c)) return PAPER_NEUTRAL[theme];
		let k = SERIES_FAMILY[c];
		if (k == null || used.has(k)) k = pal.findIndex((_, i) => !used.has(i));
		if (k < 0) return pal[pal.length - 1];
		used.add(k);
		return pal[k];
	});
}
