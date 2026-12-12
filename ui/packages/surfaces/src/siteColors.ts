// 캔버스·그래프 프로그램처럼 CSS 변수를 읽지 못하는 곳이 쓰는 기준 색.
// 사이트(<html data-theme="light|dark">)는 tokens.css 의 기준 색과 같은 값을 쓰고,
// data-theme 이 없는 로컬 앱은 호출한 곳이 넘긴 기존 색을 그대로 쓴다(terminal/charts/chartPalette.ts 와 같은 규칙).
// 색의 뜻: accent 강조(보라), accent2 두 번째 계열(연보라), warn 주의·두 번째 대비(주황), bad 위험(빨강),
// down 내린 숫자(파랑), neutral 중립(회색). 초록은 쓰지 않는다.

export type SiteTone = 'accent' | 'accent2' | 'warn' | 'bad' | 'down' | 'neutral';

const LIGHT: Record<SiteTone, string> = {
	accent: '#5b3fd0',
	accent2: '#9c88ec',
	warn: '#e08a00',
	bad: '#d42f33',
	down: '#1d64dc',
	neutral: '#8f8c96'
};

const DARK: Record<SiteTone, string> = {
	accent: '#8f7bff',
	accent2: '#c9bfff',
	warn: '#f0a93b',
	bad: '#ff5b5f',
	down: '#4f8dff',
	neutral: '#8c8999'
};

/** 지금 화면의 기준 색. 로컬 앱(data-theme 없음)과 SSR 은 legacy 를 돌려준다. */
export function siteColor(tone: SiteTone, legacy: string): string {
	if (typeof document === 'undefined') return legacy;
	const theme = document.documentElement.dataset.theme;
	if (theme === 'light') return LIGHT[tone];
	if (theme === 'dark') return DARK[tone];
	return legacy;
}
