"""공시정보 조회 — OpenDART 공시검색 + 기업개황.

핵심 기능:
- listFilings(): 기업별/날짜별 공시 목록 (자동 페이지네이션)
- companyInfo(): 기업 개황 (대표자, 업종, 주소 등)
"""

from __future__ import annotations

from typing import Literal

import polars as pl

from dartlab.gather.dart.client import DartClient
from dartlab.gather.dart.corpCode import findCorpCode
from dartlab.gather.dart.remote import RemoteDartClient

# 공시유형 코드
FILING_TYPES = {
    "A": "정기공시",
    "B": "주요사항보고",
    "C": "발행공시",
    "D": "지분공시",
    "E": "기타공시",
    "F": "외부감사관련",
    "G": "펀드공시",
    "H": "자산유동화",
    "I": "거래소공시",
    "J": "공정위공시",
}

# 법인구분 코드
CORP_CLASS = {
    "Y": "유가증권",
    "K": "코스닥",
    "N": "코넥스",
    "E": "기타",
}


def _resolveCorpCode(client: DartClient | RemoteDartClient, corp: str) -> str:
    """corp_code / 종목코드 / 회사명 → 8자리 corp_code 변환."""
    if len(corp) == 8 and corp.isdigit():
        return corp

    code = findCorpCode(client, corp)
    if code is None:
        raise ValueError(f"'{corp}'에 해당하는 기업을 찾을 수 없습니다.")
    return code


def _wholeList(client: DartClient | RemoteDartClient, params: dict[str, str]) -> pl.DataFrame:
    """조건에 맞는 공시를 빠짐없이 모은다.

    접수일이 같은 공시는 쪽마다 순서가 달라 일부가 겹치고 그만큼 다른 공시가 빠진다(케이티, 현대모비스의
    2026년 3분기 보고서). 겹친 행이 있으면 정렬 기준을 바꾸어 다시 조회한다.

    Args:
        client: DartClient 인스턴스.
        params: ``list.json`` 조회 조건.

    Returns:
        (corp_code, rcept_no) 마다 한 행인 공시 목록.

    Raises:
        없음.

    Example:
        >>> _wholeList(client, {"bgn_de": "20261116", "end_de": "20261116", "sort": "date"})  # doctest: +SKIP
    """
    key = ["corp_code", "rcept_no"]
    df = client.getDfAll("list.json", params)
    if not set(key) <= set(df.columns):
        return df
    total = df.height
    df = df.unique(key, keep="first", maintain_order=True)
    for order in ("crp", "rpt"):
        if df.height >= total:
            break
        again = client.getDfAll("list.json", params | {"sort": order})
        df = pl.concat([df, again], how="diagonal_relaxed").unique(key, keep="first", maintain_order=True)
    return df


def listFilings(
    client: DartClient | RemoteDartClient,
    corp: str | None = None,
    start: str | None = None,
    end: str | None = None,
    *,
    filingType: str | None = None,
    finalOnly: bool = False,
    corpClass: Literal["Y", "K", "N", "E"] | None = None,
    sort: Literal["date", "crp", "rpt"] = "date",
    ascending: bool = False,
    fetchAll: bool = True,
    limit: int | None = None,
) -> pl.DataFrame:
    """공시 목록 조회.

    Parameters
    ----------
    client : DartClient
        인증된 클라이언트.
    corp : str | None
        기업 식별자 (종목코드 "005930" / 회사명 "삼성전자" / corp_code).
        None이면 전체 (start 필수).
    start : str | None
        시작일 (YYYYMMDD). corp 없으면 필수.
    end : str | None
        종료일 (YYYYMMDD). 기본값은 오늘.
    filingType : str | None
        공시유형 코드 (A=정기, B=주요사항, C=발행, D=지분, E=기타 등).
    finalOnly : bool
        True면 최종보고서만 (정정 이전 제외).
    corpClass : str | None
        법인구분 (Y=유가증권, K=코스닥, N=코넥스, E=기타).
    sort : str
        정렬 기준 (date=접수일, crp=회사명, rpt=보고서명).
    ascending : bool
        오름차순 정렬 (기본 내림차순).
    fetchAll : bool
        True면 자동 페이지네이션으로 전체 수집.

    Returns
    -------
    pl.DataFrame
        공시 목록. columns: corp_cls, corp_name, corp_code, stock_code,
        report_nm, rcept_no, flr_nm, rcept_dt, rm

    Examples
    --------
    >>> client = DartClient(apiKey="...")
    >>> df = listFilings(client, "005930", "20240101", "20241231")
    >>> df = listFilings(client, "삼성전자", filingType="A")
    >>> df = listFilings(client, start="20240315", end="20240315")

    Raises:
        없음.

    Args:
        client: DartClient 인스턴스.
        corp: 기업 식별자 (종목코드/회사명/corp_code). None 이면 전체 (start 필수).
        start: 시작일 YYYYMMDD. corp 없으면 필수.
        end: 종료일 YYYYMMDD. None 이면 오늘.
        filingType: 공시유형 코드 (A=정기/B=주요사항/...).
        finalOnly: True 면 최종보고서만.
        corpClass: 법인구분 (Y=유가/K=코스닥/N=코넥스/E=기타).
        sort: 정렬 기준 (date/crp/rpt).
        ascending: True 면 오름차순.
        fetchAll: True 면 페이지 모두 fetch.
        limit: 최대 행 수. None 이면 무제한.

    Returns:
        pl.DataFrame — DART OpenAPI 응답.

    SeeAlso:
        - ``listFilings`` / ``companyInfo`` — 본 모듈 함수.
        - ``DartClient`` — backend.

    Requires:
        - dartlab
        - polars

    Capabilities:
        - DART 공시 검색 + 기업 개황 endpoint 위임 + 응답 정규화.

    Guide:
        - "DART 공시 검색" → ``listFilings``. 사용자 facade 는 ``Dart()``.

    AIContext:
        internal disclosure search — AI 직접 호출 X.

    LLM Specifications:
        AntiPatterns:
            - corp 와 start 둘 다 None → ValueError. 둘 중 하나 필수.
            - corpClass + corp 동시 → corpClass 무시 (corp 우선).
            - fetchAll=True 큰 기간 → DART API 페이지 폭증. limit 또는 기간 분할 의무.
        OutputSchema:
            - pl.DataFrame [corp_code, corp_name, rcept_no, report_nm, rcept_dt, ...].
        Prerequisites:
            - 인터넷 + DART_API_KEY + (corp 또는 start).
        Freshness:
            - DART OpenAPI 실시간 (분 단위).
        Dataflow:
            - 인자 → DartClient → DART API → pagination 통합 → 본 함수.
        TargetMarkets:
            - KR (DART) 공시 검색.
    """
    params: dict[str, str] = {}

    if corp is not None:
        params["corp_code"] = _resolveCorpCode(client, corp)

    if start:
        params["bgn_de"] = start.replace("-", "")
    if end:
        params["end_de"] = end.replace("-", "")

    if filingType:
        params["pblntf_ty"] = filingType
    if finalOnly:
        params["last_reprt_at"] = "Y"
    if corpClass:
        params["corp_cls"] = corpClass

    params["sort"] = sort
    params["sort_mth"] = "asc" if ascending else "desc"

    if fetchAll:
        df = _wholeList(client, params)
    else:
        df = client.getDf("list.json", params)
    if df is not None and limit is not None:
        df = df.head(limit)
    return df


def iterFilings(
    client: DartClient | RemoteDartClient,
    corp: str | None = None,
    start: str | None = None,
    end: str | None = None,
    *,
    filingType: str | None = None,
    finalOnly: bool = False,
    corpClass: Literal["Y", "K", "N", "E"] | None = None,
    sort: Literal["date", "crp", "rpt"] = "date",
    ascending: bool = False,
    fetchAll: bool = True,
    limit: int | None = None,
):
    """``listFilings`` 의 iterator pair (룰 10).

    Args:
        client: DartClient.
        corp: 기업 식별자.
        start: 시작일 (YYYYMMDD).
        end: 종료일.
        filingType: 공시 유형 코드.
        finalOnly: 최종보고서만.
        corpClass: 법인구분.
        sort: 정렬 기준.
        ascending: 오름차순.
        fetchAll: 자동 페이지네이션.
        limit: 최대 행 수.

    Yields:
        공시 row dict.

    Raises:
        ValueError: ``corp`` 가 corp_code 변환 실패.

    Example:
        >>> for row in iterFilings(client, "005930", limit=10):
        ...     print(row["report_nm"])

    SeeAlso:
        - ``listFilings`` / ``companyInfo`` — 본 모듈 함수.
        - ``DartClient`` — backend.

    Requires:
        - dartlab
        - polars

    Capabilities:
        - DART 공시 검색 + 기업 개황 endpoint 위임 + 응답 정규화.

    Guide:
        - "DART 공시 검색" → ``listFilings``. 사용자 facade 는 ``Dart()``.

    AIContext:
        internal disclosure search — AI 직접 호출 X.

    LLM Specifications:
        AntiPatterns:
            - corp 와 start 둘 다 None → ValueError. 둘 중 하나 필수.
            - corpClass + corp 동시 → corpClass 무시 (corp 우선).
            - fetchAll=True 큰 기간 → DART API 페이지 폭증. limit 또는 기간 분할 의무.
        OutputSchema:
            - pl.DataFrame [corp_code, corp_name, rcept_no, report_nm, rcept_dt, ...].
        Prerequisites:
            - 인터넷 + DART_API_KEY + (corp 또는 start).
        Freshness:
            - DART OpenAPI 실시간 (분 단위).
        Dataflow:
            - 인자 → DartClient → DART API → pagination 통합 → 본 함수.
        TargetMarkets:
            - KR (DART) 공시 검색.
    """
    df = listFilings(
        client,
        corp,
        start,
        end,
        filingType=filingType,
        finalOnly=finalOnly,
        corpClass=corpClass,
        sort=sort,
        ascending=ascending,
        fetchAll=fetchAll,
        limit=limit,
    )
    if df is None:
        return
    yield from df.iter_rows(named=True)


def companyInfo(
    client: DartClient | RemoteDartClient,
    corp: str,
) -> dict[str, str]:
    """기업 개황 조회.

    Parameters
    ----------
    corp : str
        기업 식별자 (종목코드 / 회사명 / corp_code).

    Returns
    -------
    dict
        기업 개황 정보. 주요 키:
        - corp_name: 정식 회사명
        - corp_name_eng: 영문명
        - ceo_nm: 대표자명
        - corp_cls: 법인구분 (Y/K/N/E)
        - induty_code: 업종코드
        - est_dt: 설립일
        - acc_mt: 결산월
        - stock_name: 종목명
        - adres: 주소

    Examples
    --------
    >>> client = DartClient(apiKey="...")
    >>> info = companyInfo(client, "005930")
    >>> info["ceo_nm"]
    '한종희'

    Raises:
        없음.

    Args:
        client: DartClient 인스턴스.
        corp: 회사명 / 종목코드 / corp_code.

    Returns:
        dict[str, str] — 기업 개황 응답.

    SeeAlso:
        - ``listFilings`` / ``companyInfo`` — 본 모듈 함수.
        - ``DartClient`` — backend.

    Requires:
        - dartlab
        - polars

    Capabilities:
        - DART 공시 검색 + 기업 개황 endpoint 위임 + 응답 정규화.

    Guide:
        - "DART 공시 검색" → ``listFilings``. 사용자 facade 는 ``Dart()``.

    AIContext:
        internal disclosure search — AI 직접 호출 X.

    LLM Specifications:
        AntiPatterns:
            - corp 와 start 둘 다 None → ValueError. 둘 중 하나 필수.
            - corpClass + corp 동시 → corpClass 무시 (corp 우선).
            - fetchAll=True 큰 기간 → DART API 페이지 폭증. limit 또는 기간 분할 의무.
        OutputSchema:
            - pl.DataFrame [corp_code, corp_name, rcept_no, report_nm, rcept_dt, ...].
        Prerequisites:
            - 인터넷 + DART_API_KEY + (corp 또는 start).
        Freshness:
            - DART OpenAPI 실시간 (분 단위).
        Dataflow:
            - 인자 → DartClient → DART API → pagination 통합 → 본 함수.
        TargetMarkets:
            - KR (DART) 공시 검색.
    """
    corpCode = _resolveCorpCode(client, corp)
    data = client.getJson("company.json", {"corp_code": corpCode})

    exclude = {"status", "message"}
    return {k: v for k, v in data.items() if k not in exclude}
