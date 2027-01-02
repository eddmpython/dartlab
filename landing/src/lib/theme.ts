// 테마(다크/라이트) SSOT · 색은 tokens.css(--dl-*) 가 제어하고, 여기선 *어느 화면에 어떤 테마를 쓸지*만 정한다.
// 종이 화면(첫 화면·기업 페이지·카드뉴스·블로그·about·skills·developers·공시뷰어·보고서·산업지도·스캔·변화 감지·기업 비교·검색·인사이트·산업 페이지·데이터·문서)은 늘 라이트(종이색)다.
// 노트북은 밝은 화면으로 열고 노트북 도구 줄의 테마 전환을 따른다. 터미널은 밝은 화면으로 열고 터미널 위 줄의 전환으로 선택한 화면을 따로 저장한다.
// 나머지 화면은 다크다.
// app.html 의 첫 페인트 스크립트가 같은 규칙을 한 번 더 적는다(깜빡임 방지) · 규칙을 바꾸면 둘을 같이 수정한다.
import { writable } from 'svelte/store';
import { browser } from '$app/env';

export type ThemePref = 'dark' | 'light';
const KEY = 'dl-theme';

function initialPref(): ThemePref {
	if (!browser) return 'light';
	try {
		return localStorage.getItem(KEY) === 'dark' ? 'dark' : 'light';
	} catch {
		return 'light';
	}
}

// 노트북 도구 줄의 테마 전환 선호 · 사이트와 같은 밝은 화면(종이) 기본.
export const themePref = writable<ThemePref>(initialPref());

if (browser) {
	themePref.subscribe((v) => {
		try {
			localStorage.setItem(KEY, v);
		} catch {
			/* private mode 등 · 무시 */
		}
	});
}

export function toggleTheme(): void {
	themePref.update((v) => (v === 'light' ? 'dark' : 'light'));
}

// 터미널 밝은/어두운 선택 · 밝은 화면 기본. 노트북 선호와 따로 저장한다.
const TERM_KEY = 'dl-term-theme';
function initialTermPref(): ThemePref {
	if (!browser) return 'light';
	try {
		return localStorage.getItem(TERM_KEY) === 'dark' ? 'dark' : 'light';
	} catch {
		return 'light';
	}
}
export const termThemePref = writable<ThemePref>(initialTermPref());
if (browser) {
	termThemePref.subscribe((v) => {
		try {
			localStorage.setItem(TERM_KEY, v);
		} catch {
			/* private mode 등 · 무시 */
		}
	});
}
export function toggleTermTheme(): void {
	termThemePref.update((v) => (v === 'light' ? 'dark' : 'light'));
}

// base(GH Pages /dartlab) 접두 제거 후 판정한다. 앞에서부터 맞춘다(/viewer/company/... 는 viewer 로 맞는다).
const PAPER_RE = /^\/(?:(?:company|about|skills|blog|developers|cards|viewer|report|map|scan|changes|compare|search|insights|industry|data|cheatsheet|docs|screener|lab\/company)(?:\/|$)|$)/;
const PREF_RE = /^\/notebooks(?:\/|$)/;
const TERM_RE = /^\/terminal(?:\/|$)/;

function strip(pathname: string, base: string): string {
	let p = pathname;
	if (base && p.startsWith(base)) p = p.slice(base.length);
	return p === '' ? '/' : p;
}

export function isPaperPath(pathname: string, base = ''): boolean {
	return PAPER_RE.test(strip(pathname, base));
}

// <html data-theme> + color-scheme 적용. 종이 화면은 라이트, 노트북은 노트북 선호, 터미널은 터미널 선택, 나머지는 다크.
export function applyTheme(pref: ThemePref, pathname: string, base = '', termPref: ThemePref = 'light'): void {
	if (!browser) return;
	const p = strip(pathname, base);
	const eff: ThemePref = PAPER_RE.test(p) ? 'light' : PREF_RE.test(p) ? pref : TERM_RE.test(p) ? termPref : 'dark';
	document.documentElement.dataset.theme = eff;
	document.documentElement.style.colorScheme = eff;
}
