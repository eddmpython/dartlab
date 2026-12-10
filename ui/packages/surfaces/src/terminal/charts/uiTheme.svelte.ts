// 화면 밝기 공유 상태 · 인라인 스타일로 색을 넣는 컴포넌트(전략 색 점, 백테스트 리포트 선)가 읽는다.
// <html data-theme> 변경을 MutationObserver 로 따라간다. 캔버스는 그리는 시점에 readTheme() 를 직접 읽는다.
import { readTheme, type UiTheme } from './chartPalette';

const ui = $state<{ theme: UiTheme }>({ theme: readTheme() });

if (typeof document !== 'undefined') {
	new MutationObserver(() => { ui.theme = readTheme(); }).observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
}

export function uiTheme(): UiTheme {
	return ui.theme;
}
