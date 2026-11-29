/**
 * 카드 썸네일 위에 얹을 핵심키워드(카드뉴스 헤드라인). 제목을 그대로 쓰지 않고 hook 한 구절만 뽑는다.
 * "회사 (코드) [줄표] hook" 이면 hook, hook 에 ':' 가 있으면 앞부분(핵심). 줄표가 없으면 제목 그대로.
 *
 * 줄표는 첫 em/en 대시나 띄어 쓴 하이픈(' - ')만 본다. 'S-Oil', '매출 -10%', '바이오·제약' 안의 하이픈과
 * 가운뎃점에서는 자르지 않는다(06-30 일괄 치환이 [·-] 로 바꿔 대시 제목은 통째로, 하이픈·가운뎃점 제목은
 * 중간부터 나왔다). 줄표 글자는 코드 포인트로 쓴다.
 */
export function deriveKeyword(title: string): string {
	let s = title.trim();
	const dash = s.match(/[\u{2014}\u{2013}]|\s-\s/u);
	if (dash?.index != null) s = s.slice(dash.index + dash[0].length).trim();
	const colon = s.search(/[:：]/);
	if (colon > 0) s = s.slice(0, colon).trim();
	return s || title.trim();
}
