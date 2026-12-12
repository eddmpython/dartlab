"""재무 시계열 값 계산 primitive SSOT. 전기대비 증감률과 최신 유효값.

수익성·성장·안정성·효율·ROIC 다섯 축이 증감률 세 줄을 각자 갖고 있었고, insight 의
이상징후와 지배구조 신호가 최신 유효값 네 줄을 각자 갖고 있었다. 한쪽만 고치면 같은
재무 시계열을 읽는 두 축이 서로 다른 답을 냈다.

수치 규약:
- 증감률은 직전값이 None 또는 0 이면 None. 예외를 던지지 않는다.
- 직전값의 절대값으로 나눠 부호를 보존한다 (적자 축소가 음수 성장으로 뒤집히지 않는다).
- 소수 둘째 자리 반올림은 표시 단위가 % 라서 붙어 있다.

``dartlab.core.ratios._yoy`` 는 이름만 같은 다른 함수다. 그쪽은 시계열과 인덱스를 받아
``yoyPct`` 로 위임하며 부호 전환을 None 으로 막는다. 이쪽은 스칼라 둘만 받고 부호가
바뀌어도 그대로 계산한다. 둘을 합치면 값이 달라지므로 따로 둔다.
"""

from __future__ import annotations


def _yoy(cur, prev) -> float | None:
    """전기대비 증감률 계산.

    Returns
    -------
    float | None
        YoY 변화율 (%). 계산 불가 시 None.
    """
    if cur is None or prev is None or prev == 0:
        return None
    return round((cur - prev) / abs(prev) * 100, 2)


def profitTurn(cur, prev) -> str | None:
    """이익의 부호가 적자 쪽에 걸친 해의 표기. 증감률이 의미를 잃는 구간을 말로 대신한다.

    흑자에서 적자로 넘어간 해의 증감률은 직전 흑자 규모에 따라 -150% 도 -900% 도 된다.
    숫자의 크기가 아무것도 말하지 않으므로 분석 보고서는 퍼센트 대신 적자전환,
    흑자전환, 적자지속으로 적는다. 증감률 값 자체는 ``_yoy`` 가 그대로 계산하고,
    이 함수는 표시할 말만 돌려준다.

    Returns
    -------
    str | None
        "적자전환", "흑자전환", "적자지속" 가운데 하나. 둘 다 흑자이거나 값이 없으면 None.
    """
    if cur is None or prev is None:
        return None
    if prev > 0 and cur < 0:
        return "적자전환"
    if prev < 0 and cur > 0:
        return "흑자전환"
    if prev < 0 and cur < 0:
        return "적자지속"
    return None


def _latestNotNone(values: list):
    """뒤에서부터 첫 non-None 값. 전부 결측이면 None.

    Parameters
    ----------
    values : list
        시계열 값 목록. 뒤쪽이 최신이다.

    Returns
    -------
    Any | None
        가장 최근 non-None 값.
    """
    for v in reversed(values):
        if v is not None:
            return v
    return None
