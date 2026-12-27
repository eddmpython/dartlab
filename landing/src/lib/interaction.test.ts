import { afterEach, describe, expect, it, vi } from 'vitest';
import { chartKey, mapButtonKey, moveIndex } from '@dartlab/ui-surfaces/keyboard';
import { modal } from '@dartlab/ui-surfaces/modal';

afterEach(() => { vi.unstubAllGlobals(); });

describe('차트와 지도 키보드 탐색', () => {
	it('슬라이더와 목록의 위아래 방향을 구별하고 양 끝과 빈 자료를 처리한다', () => {
		expect(moveIndex('ArrowUp', 1, 3, 'slider')).toBe(2);
		expect(moveIndex('ArrowUp', 1, 3, 'list')).toBe(0);
		expect(moveIndex('ArrowDown', 1, 3, 'slider')).toBe(0);
		expect(moveIndex('ArrowDown', 1, 3, 'list')).toBe(2);
		expect(moveIndex('ArrowLeft', 0, 3, 'slider')).toBe(0);
		expect(moveIndex('ArrowRight', 2, 3, 'list')).toBe(2);
		expect(moveIndex('Home', 2, 3, 'slider')).toBe(0);
		expect(moveIndex('End', 0, 3, 'list')).toBe(2);
		expect(moveIndex('End', 0, 0, 'list')).toBeNull();
	});

	it('차트에서 탐색 키만 처리하고 Tab은 브라우저에 위임한다', () => {
		const select = vi.fn();
		const preventDefault = vi.fn();
		chartKey({ key: 'Tab', preventDefault } as unknown as KeyboardEvent, 1, 3, select);
		expect(preventDefault).not.toHaveBeenCalled();
		expect(select).not.toHaveBeenCalled();
		chartKey({ key: 'ArrowRight', preventDefault } as unknown as KeyboardEvent, 1, 3, select);
		expect(preventDefault).toHaveBeenCalledOnce();
		expect(select).toHaveBeenCalledWith(2);
	});

	it('지도에서 항목 간 초점을 이동하고 Enter와 공백은 각각 한 번만 선택한다', () => {
		const next = { focus: vi.fn() };
		const current = { ownerSVGElement: { querySelectorAll: () => [current, next] } };
		const select = vi.fn();
		for (const [key, repeat] of [['ArrowRight', false], ['Enter', false], [' ', false], [' ', true]] as const) {
			mapButtonKey({ key, repeat, currentTarget: current, preventDefault() {} } as unknown as KeyboardEvent, select);
		}
		expect(next.focus).toHaveBeenCalledOnce();
		expect(select).toHaveBeenCalledTimes(2);
	});
});

describe('공용 대화상자', () => {
	it('배경 클릭과 취소를 구별하고 해제 시 초점과 이벤트를 복구한다', () => {
		class Control {
			isConnected = true;
			focus = vi.fn();
		}
		const opener = new Control();
		const body = new Control();
		const doc = { activeElement: opener, body };
		vi.stubGlobal('HTMLElement', Control);
		vi.stubGlobal('document', doc);
		const node = Object.assign(new EventTarget(), {
			showModal: vi.fn(), close: vi.fn()
		});
		const dismiss = vi.fn();
		const detach = modal(dismiss)(node as unknown as HTMLDialogElement);
		expect(node.showModal).toHaveBeenCalledOnce();
		const cancel = new Event('cancel', { cancelable: true });
		node.dispatchEvent(cancel);
		expect(cancel.defaultPrevented).toBe(true);
		node.dispatchEvent(new Event('click'));
		expect(dismiss.mock.calls).toEqual([['cancel'], ['backdrop']]);
		doc.activeElement = body;
		detach?.();
		expect(node.close).toHaveBeenCalledOnce();
		expect(opener.focus).toHaveBeenCalledOnce();
		node.dispatchEvent(new Event('click'));
		expect(dismiss).toHaveBeenCalledTimes(2);
	});
});
