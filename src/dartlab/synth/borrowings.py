"""재무 분석과 신용 평가의 한국어 재무상태표 차입금 합산."""

from __future__ import annotations

_KR_BORROWING_SHORT = ("단기차입금", "차입금단기", "short_term_borrowings")
_KR_BORROWING_LONG = ("장기차입금", "long_term_borrowings")
_KR_BORROWING_UNIFIED = ("차입부채", "차입금", "장기차입부채", "유동성장기차입금")


def sumBorrowingsKorean(bsData: dict, col: str) -> tuple[float, float, float]:
    """한국어 키 BS dict의 차입금 합산.

    Returns:
        (stBorrow, ltBorrow, totalBorrowing)

    Capabilities:
        - 한국어 키 (단기차입금/장기차입금/사채/통합 차입부채) 우선순위 매칭
        - 단/장기 분리 + 합계 반환

    Args:
        bsData: 한국어 키 BS dict.
        col: 기간 컬럼.

    Guide:
        한국어 BS 처리. snakeId 표준 사용 가능하면 sumBorrowings 우선.

    When:
        한국어 BS dict 처리 + AI 한국어 회계 답변.

    How:
        _KR_BORROWING_SHORT/LONG/UNIFIED 순회 → 합계.

    Requires:
        한국어 키 BS dict.

    Raises:
        없음.

    Example:
        >>> sumBorrowingsKorean(bs, "2024")
        (50000000000, 100000000000, 150000000000)

    See Also:
        - sumBorrowings : snakeId 버전

    AIContext:
        한국어 BS 처리 invisible helper.
    """
    stb = 0.0
    for k in _KR_BORROWING_SHORT:
        v = bsData.get(k, {}).get(col)
        if v is not None:
            stb = float(v)
            break
    ltb = 0.0
    for k in _KR_BORROWING_LONG:
        v = bsData.get(k, {}).get(col)
        if v is not None:
            ltb = float(v)
            break
    if stb == 0 and ltb == 0:
        for k in _KR_BORROWING_UNIFIED:
            v = bsData.get(k, {}).get(col)
            if v is not None:
                stb = float(v)
                break
    bondsVal = bsData.get("사채", {}).get(col) or 0
    total = stb + ltb + float(bondsVal)
    return stb, ltb, total
