import { describe, expect, it } from 'vitest';
import type { TerminalFinance } from '@dartlab/ui-contracts';
import { annualWindow, quarterWindow } from './window';

const view = (periods: string[]): TerminalFinance => ({ periods }) as unknown as TerminalFinance;

describe('보고서 기간', () => {
	it('실적이 과거 범위를 크게 벗어난 최신 분기도 포함한다', () => {
		// SK하이닉스 매출(조 원). 2026년 2·3분기가 과거 최대의 1.4배를 넘어 보고서에서 빠졌던 사례.
		const periods = ['25Q1', '25Q2', '25Q3', '25Q4', '26Q1', '26Q2', '26Q3'];
		const revenue = [17.64, 22.23, 24.45, 32.83, 52.58, 79.32, 104.62];
		const win = quarterWindow(view(periods), 6)!;
		expect(win.periods).toEqual(['25Q2', '25Q3', '25Q4', '26Q1', '26Q2', '26Q3']);
		expect(win.pick(revenue).at(-1)).toBe(104.62);
		expect(win.yoy(revenue).at(-1)).toBe(327.9);
		expect(win.qoq(revenue).at(-1)).toBe(31.9);
	});

	it('빠진 분기는 빈 칸으로 두고 떨어진 분기와 비교하지 않는다', () => {
		const periods = ['24Q3', '24Q4', '25Q1', '25Q4', '26Q1', '26Q2', '26Q3'];
		const revenue = [10, 11, 12, 15, 16, 17, 18];
		const win = quarterWindow(view(periods), 6)!;
		expect(win.periods).toEqual(['25Q2', '25Q3', '25Q4', '26Q1', '26Q2', '26Q3'].slice(2));
		expect(quarterWindow(view(periods), 8)!.pick(revenue)).toEqual([11, 12, null, null, 15, 16, 17, 18]);
		// 네 칸 앞은 2025년 1분기지만 전년 동기는 공시가 없는 2025년 3분기다.
		expect(win.yoy(revenue).at(-1)).toBeNull();
		expect(win.qoq(revenue)[0]).toBeNull();
		expect(win.yoy(revenue)[1]).toBe(33.3);
	});

	it('연간도 빠진 해를 건너뛰어 비교하지 않는다', () => {
		const win = annualWindow(view(['FY22', 'FY23', 'FY25']), 4)!;
		expect(win.periods).toEqual(['2022', '2023', '2024', '2025']);
		expect(win.yoy([100, 110, 150])).toEqual([null, 10, null, null]);
	});

	it('비교할 기간이 두 개보다 적으면 만들지 않는다', () => {
		expect(quarterWindow(view(['26Q3']), 6)).toBeNull();
		expect(quarterWindow(view([]), 6)).toBeNull();
	});
});
