"""정기보고서 표의 구분 값: 이사 구분과 주식 종류.

임원 현황의 등기임원 구분(``rgist_exctv_at``)과 최대주주 현황의 주식 종류(``stock_knd``)는
회사와 시기마다 표기가 다르다. 사외이사 수, 이사회 구성, 최대주주 지분율은 이 모듈의
기준으로 집계한다.
"""

from __future__ import annotations

import polars as pl

# 2026년 7월 시행 상법 개정으로 사외이사의 명칭이 독립이사로 변경되었다. 2026년 공시부터
# 같은 사람이 '독립이사'로 기재되므로 사외이사 수는 두 이름을 함께 집계한다.
OUTSIDE_DIRECTOR_KINDS: tuple[str, ...] = ("사외이사", "독립이사")

# 이사회 구성원(등기이사). 감사, 집행임원, 미등기임원은 이사회 밖이므로 사외이사비율의
# 분모에 넣지 않는다.
BOARD_DIRECTOR_KINDS: tuple[str, ...] = ("사내이사", "기타비상무이사", *OUTSIDE_DIRECTOR_KINDS)


def votingCommonShare(column: str = "stock_knd") -> pl.Expr:
    """주식 종류 칸이 의결권 있는 보통주인 행을 선택하는 조건.

    회사마다 '보통주', '보통주식', '의결권있는주식', '의결권 있는 주식(보통주)'처럼
    다르게 기재한다. 공백을 지운 값이 '보통주'나 '의결권'으로 시작하고 '없'을 포함하지
    않으면 의결권 있는 보통주로 판정한다. 우선주, 종류주식, 기타, 합계, '-'는 선택하지 않는다.
    """
    kind = pl.col(column).cast(pl.Utf8).str.replace_all(r"\s+", "")
    voting = kind.str.starts_with("보통주") | kind.str.starts_with("의결권")
    return (voting & ~kind.str.contains("없")).fill_null(False)


__all__ = ["BOARD_DIRECTOR_KINDS", "OUTSIDE_DIRECTOR_KINDS", "votingCommonShare"]
