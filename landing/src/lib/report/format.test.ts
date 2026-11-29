// 보고서 금액 표시 · 한국 회사(DART)는 원화 그대로, 미국 회사(EDGAR)는 같은 1조 단위 값에 '달러'를 붙인다.
// 미국 회사 보고서가 원화처럼 읽히지 않게 고정한다(기업 페이지의 짧은 보고서와 /report 가 같이 쓴다).
import { describe, it, expect } from 'vitest';
import { currencyOf, fmtAmt1, fmtRange, scaleAmt } from './format';

describe('보고서 금액의 통화', () => {
	it('번들 currency 가 USD 일 때만 달러, 나머지는 원화', () => {
		expect(currencyOf('USD')).toBe('USD');
		expect(currencyOf('KRW')).toBe('KRW');
		expect(currencyOf(undefined)).toBe('KRW');
	});

	it('문장 금액 · 원화는 지금처럼 접미 없이, 달러는 달러를 붙인다', () => {
		expect(fmtAmt1(0.391)).toBe('3,910억');
		expect(fmtAmt1(0.391, 'USD')).toBe('3,910억 달러');
		expect(fmtAmt1(1.4, 'USD')).toBe('1.4조 달러');
		expect(fmtAmt1(null, 'USD')).toBe('-');
	});

	it('표 단위 · 원화는 억원, 달러는 억 달러', () => {
		expect(scaleAmt([0.391, 0.12]).unit).toBe('억원');
		expect(scaleAmt([0.391, 0.12], 'USD').unit).toBe('억 달러');
		expect(scaleAmt([0.391, 0.12], 'USD').scale).toBe(scaleAmt([0.391, 0.12]).scale);
	});

	it('범위 · 달러는 끝에 한 번만 붙인다', () => {
		expect(fmtRange(1.2, 3.4, '조')).toBe('1.2조 ~ 3.4조');
		expect(fmtRange(1.2, 3.4, '조', 'USD')).toBe('1.2조 ~ 3.4조 달러');
		expect(fmtRange(0.01, 0.05, '조', 'USD')).toBe('100억 ~ 500억 달러');
	});
});
