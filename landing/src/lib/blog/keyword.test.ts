// 글 카드 썸네일의 핵심키워드 · 줄표 뒤 한 구절만, 단어 안의 하이픈·가운뎃점·음수 부호에서는 자르지 않는다.
import { describe, it, expect } from 'vitest';
import { deriveKeyword } from './keyword';

const EM = String.fromCodePoint(0x2014);

describe('deriveKeyword', () => {
	it('em 대시 뒤 구절, 콜론 앞까지', () => {
		expect(deriveKeyword(`코웨이 (021240) ${EM} 9년간 주인이 3번 바뀌었는데 왜 손익엔 흔적이 없나`)).toBe('9년간 주인이 3번 바뀌었는데 왜 손익엔 흔적이 없나');
		expect(deriveKeyword(`S-Oil (010950) ${EM} 손익은 롤러코스터, 현금은 딴 박자: 가격을 못 정하는 정유사`)).toBe('손익은 롤러코스터, 현금은 딴 박자');
		expect(deriveKeyword(`Nike (NKE) ${EM} 세계 1위가 매출 -10%, 주가 -55%`)).toBe('세계 1위가 매출 -10%, 주가 -55%');
	});

	it('띄어 쓴 하이픈도 줄표로 본다', () => {
		expect(deriveKeyword('BGF리테일 (282330) - 9조 매출, 2,500억 천장')).toBe('9조 매출, 2,500억 천장');
	});

	it('줄표가 없으면 제목 그대로, 가운뎃점·붙은 하이픈에서는 자르지 않는다', () => {
		expect(deriveKeyword('바이오·제약 공시는 어디가 과열 신호인가')).toBe('바이오·제약 공시는 어디가 과열 신호인가');
		expect(deriveKeyword('K-뷰티 수출 지도')).toBe('K-뷰티 수출 지도');
	});
});
