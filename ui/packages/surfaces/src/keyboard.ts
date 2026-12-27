/** 한 번의 Tab으로 진입한 연속 항목을 키보드로 탐색한다. */
export function moveIndex(key: string, current: number, length: number, mode: 'slider' | 'list') {
	if (!length) return null;
	const up = mode === 'slider' ? 1 : -1;
	switch (key) {
		case 'Home': return 0;
		case 'End': return length - 1;
		case 'ArrowLeft': return Math.max(0, current - 1);
		case 'ArrowRight': return Math.min(length - 1, current + 1);
		case 'ArrowUp': return Math.min(length - 1, Math.max(0, current + up));
		case 'ArrowDown': return Math.min(length - 1, Math.max(0, current - up));
		default: return null;
	}
}

export function chartKey(e: KeyboardEvent, current: number, length: number, select: (index: number) => void) {
	const index = moveIndex(e.key, current, length, 'slider');
	if (index == null) return;
	e.preventDefault();
	select(index);
}

/** 지도 도형에는 HTML button의 기본 키보드 동작이 없다. */
export function mapButtonKey(e: KeyboardEvent, select: () => void) {
	if (e.key === 'Enter' || e.key === ' ') {
		e.preventDefault();
		if (!e.repeat) select();
		return;
	}
	const current = e.currentTarget as SVGElement;
	const buttons = current.ownerSVGElement?.querySelectorAll<SVGElement>('[role="button"]');
	if (!buttons) return;
	const index = moveIndex(e.key, Array.from(buttons).indexOf(current), buttons.length, 'list');
	if (index == null) return;
	e.preventDefault();
	buttons[index]?.focus({ preventScroll: true });
}
