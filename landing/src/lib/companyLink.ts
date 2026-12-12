// 회사 이름 연결 · 어느 화면에서 회사 이름을 눌러도 같은 곳이 열린다.
// 기업 페이지가 있는 회사는 기업 페이지, 없는 회사는 공시뷰어(둘 다 회사 줄에서 터미널·보고서·산업지도로 이동한다).
// 기업 페이지 목록은 빌드가 만든 company/codes.json 을 브라우저에서 한 번만 받는다.
import { browser } from '$app/environment';
import { base } from '$app/paths';
import { writable } from 'svelte/store';

export const companyPageCodes = writable<Set<string>>(new Set());

let started = false;

/** 기업 페이지 목록을 한 번 받는다. 화면 스크립트 맨 위에서 불러도 된다(서버 렌더에서는 아무 일도 하지 않는다). */
export function loadCompanyPageCodes(): void {
	if (!browser || started) return;
	started = true;
	fetch(`${base}/company/codes.json`)
		.then((r) => (r.ok ? r.json() : []))
		.then((codes: string[]) => companyPageCodes.set(new Set(codes)))
		.catch(() => {});
}

/** 회사 이름을 눌렀을 때 여는 주소. */
export function companyHref(code: string | null | undefined, pages: Set<string>): string {
	const c = encodeURIComponent(String(code ?? ''));
	return pages.has(String(code)) ? `${base}/company/${c}` : `${base}/viewer/company/${c}`;
}
