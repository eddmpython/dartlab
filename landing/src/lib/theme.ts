// 테마(다크/라이트) SSOT · 색은 tokens.css(--dl-*) 가 제어하고, 여기선 *어느 화면에 어떤 테마를 쓸지*만 정한다.
// 종이 화면(첫 화면·기업 페이지·카드뉴스·블로그·about·skills·developers·공시뷰어)은 늘 라이트(종이색)다. 읽는 화면이라 한 가지로 고정한다.
// 노트북은 코드 화면이라 노트북 도구 줄의 테마 전환을 따른다. 나머지 도구 화면(터미널·scan·map)은 늘 다크다.
// app.html 의 첫 페인트 스크립트가 같은 규칙을 한 번 더 적는다(깜빡임 방지) · 규칙을 바꾸면 둘을 같이 수정한다.
import { writable } from 'svelte/store';
import { browser } from '$app/environment';

export type ThemePref = 'dark' | 'light';
const KEY = 'dl-theme';

function initialPref(): ThemePref {
	if (!browser) return 'dark';
	try {
		return localStorage.getItem(KEY) === 'light' ? 'light' : 'dark';
	} catch {
		return 'dark';
	}
}

// 노트북 도구 줄의 테마 전환 선호 · 다크 기본.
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

// base(GH Pages /dartlab) 접두 제거 후 판정한다. 앞에서부터 맞춘다(/viewer/company/... 는 viewer 로 맞는다).
const PAPER_RE = /^\/(?:(?:company|about|skills|blog|developers|cards|viewer|report|map)(?:\/|$)|$)/;
const PREF_RE = /^\/notebooks(?:\/|$)/;

function strip(pathname: string, base: string): string {
	let p = pathname;
	if (base && p.startsWith(base)) p = p.slice(base.length);
	return p === '' ? '/' : p;
}

export function isPaperPath(pathname: string, base = ''): boolean {
	return PAPER_RE.test(strip(pathname, base));
}

// <html data-theme> + color-scheme 적용. 종이 화면은 라이트, 노트북은 선호, 나머지는 다크.
export function applyTheme(pref: ThemePref, pathname: string, base = ''): void {
	if (!browser) return;
	const p = strip(pathname, base);
	const eff: ThemePref = PAPER_RE.test(p) ? 'light' : PREF_RE.test(p) ? pref : 'dark';
	document.documentElement.dataset.theme = eff;
	document.documentElement.style.colorScheme = eff;
}
