// 보고서 금액 표시 · 한국 회사(DART)는 원화 그대로, 미국 회사(EDGAR)는 같은 1조 단위 값에 '달러'를 붙인다.
// 미국 회사 보고서가 원화처럼 읽히지 않게 고정한다(기업 페이지의 짧은 보고서와 /report 가 같이 쓴다).
import { describe, it, expect } from 'vitest';
import { currencyOf, fmtAmt1, fmtRange, pYear, scaleAmt, withEulReul, withIGa, withRo } from './format';
import { readTrend } from './series';

it('연간 라벨은 4자리 연도로, 분기 라벨은 그대로 표시한다', () => {
	expect(['FY23', 'CY25', '26Q3'].map(pYear)).toEqual(['2023', '2025', '26Q3']);
});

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

describe('보고서 문장의 조사와 기간 말', () => {
	it('받침 있는 금액 뒤에는 으로, 없거나 ㄹ 받침이면 로', () => {
		expect(withRo('3,910억')).toBe('3,910억으로');
		expect(withRo('1.2조')).toBe('1.2조로');
		expect(withRo('45일')).toBe('45일로');
		expect(withRo('120억 달러')).toBe('120억 달러로');
		expect(withRo('12.3%')).toBe('12.3%로');
	});

	it('회사명 뒤 이/가, 금액 뒤 을/를은 끝 글자 받침으로 고른다', () => {
		expect(withIGa('오리온')).toBe('오리온이');
		expect(withIGa('삼성전자')).toBe('삼성전자가');
		expect(withIGa('KT&G')).toBe('KT&G가');
		expect(withEulReul('2,593억', '(10.1%)')).toBe('2,593억(10.1%)을');
		expect(withEulReul('1.2조', '(8.0%)')).toBe('1.2조(8.0%)를');
	});

	it('분기 값의 추세는 직전 분기로 말하고 여러 해라고 쓰지 않는다', () => {
		const q = readTrend([10, 9, 8, 7, 6, 5, 4, 6], true, '분기');
		expect(q).toBe('처음보다는 낮아졌으나 직전 분기에 반등했습니다');
		expect(readTrend([10, 9, 8, 7, 6, 5, 4, 6])).toBe('처음보다는 낮아졌으나 직전 해에 반등했습니다');
		expect(readTrend([1, 2, 3, 4], true, '분기')).toBe('전반적으로 개선되는 흐름입니다');
	});

	it('중간 고점 뒤 반등은 전반적 개선으로 읽지 않는다', () => {
		// 오리온 26Q3 영업이익률 6분기
		expect(readTrend([15.6, 16.6, 18.1, 17.8, 14.8, 16.3], true, '분기')).toBe('직전 분기에 반등했으나 앞선 고점에는 못 미칩니다');
		expect(readTrend([16.3, 14.8, 13.1, 13.4, 16.6, 15.2], true, '분기')).toBe('직전 분기에 다시 낮아졌으나 앞선 저점보다는 높습니다');
	});
});
