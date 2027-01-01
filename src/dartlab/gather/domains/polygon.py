"""Polygon (Massive) grouped-daily — 하루치 전 US 종목 OHLCV 1콜 (by-day 벌크).

gov ``fetchGovBydd`` (하루치 전종목)의 US 대칭. per-ticker(``yahooChart``) 6437콜 대신 **by-day 1콜**로
그날 전 US 시장 OHLCV 를 받는다 — 일별 sync 의 증분 source. 운영자 cron 이 어제 date 1콜로 전종목 증분.

Polygon.io 가 2025-10-30 Massive 로 리브랜딩(같은 회사·API 무변, ``api.polygon.io`` 유지). 무료티어
5콜/분·2년 이력. ``adjusted=true`` 는 조회한 시점까지의 주식 분할만 반영한다(배당은 반영하지 않음). 같은 날짜도
분할 뒤에 다시 조회하면 값이 바뀌므로, 여러 날을 이어 붙이는 쪽이 겹치는 날로 기준을 맞춰야 한다.
"""

from __future__ import annotations

import re

import httpx
import polars as pl

_GROUPED_URL = "https://api.polygon.io/v2/aggs/grouped/locale/us/market/stocks/{date}"
_SCHEMA = {
    "ticker": pl.Utf8,
    "date": pl.Utf8,
    "open": pl.Float64,
    "high": pl.Float64,
    "low": pl.Float64,
    "close": pl.Float64,
    "volume": pl.Int64,
}


def fetchGroupedDaily(date, *, apiKey: str, client: httpx.Client | None = None, timeout: float = 30.0) -> pl.DataFrame:
    """하루치 전 US 종목 OHLCV raw fetch (Polygon grouped-daily 1콜).

    Capabilities: 그날 전 US 시장(~12000종목) OHLCV raw — 일별 sync 증분 source (by-day 벌크 1콜).
    AIContext: edgarPrices daily 가 어제 date 1콜로 전종목 증분 수집 (per-ticker 6437콜 회피).
    Guide: 운영자 cron(edgarPrices daily)만 호출 → edgar/prices/daily 갱신.
    When: 매일 장마감 후 어제 date 1콜.
    How: grouped-daily GET → results[T,o,h,l,c,v] → ticker/date/OHLCV DataFrame.
    Requires: 인터넷 + Polygon(Massive) API 키.
    SeeAlso: gov.govApi.fetchGovBydd (KR 대칭) · domains.yahooChart.fetchHistory (per-ticker 백필).

    Args:
        date: 기준일 'YYYYMMDD' 또는 'YYYY-MM-DD'.
        apiKey: Polygon/Massive API 키 (명시 필수 — 도메인은 env 미참조, 호출자가 주입).
        client: 재사용 ``httpx.Client`` (선택, 다일 루프 시 1개 공유).
        timeout: 요청 타임아웃(초).

    Returns:
        pl.DataFrame: ticker(SEC 대시 convention)·date(YYYYMMDD)·open·high·low·close·volume.
        기호는 SEC 표기로 바꾼다(클래스주 BRK.B → BRK-B, 우선주 TpC → T-PC). 휴장일은 빈 DataFrame.

    Raises:
        ValueError: apiKey 빈 문자열.
        httpx.HTTPStatusError: Polygon 4xx/5xx. 응답 본문을 메시지에 담는다 (단 404 = 빈 DataFrame).
        RuntimeError: 200 이지만 status 가 정상이 아닌 응답. 휴장일로 처리하지 않는다.

    Example:
        >>> df = fetchGroupedDaily("20260622", apiKey=key)  # ~12000행
    """
    if not apiKey:
        raise ValueError("apiKey 필수 — Polygon(Massive) 키")
    ymd = str(date).replace("-", "").strip()
    iso = f"{ymd[:4]}-{ymd[4:6]}-{ymd[6:8]}"
    url = _GROUPED_URL.format(date=iso)
    own = client is None
    cli = client or httpx.Client(timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
    try:
        # 키는 주소가 아니라 헤더로 보낸다. 주소에 넣으면 요청 오류 메시지와 기록에 남는다.
        resp = cli.get(url, params={"adjusted": "true"}, headers={"Authorization": f"Bearer {apiKey}"})
        if resp.status_code == 404:
            return pl.DataFrame(schema=_SCHEMA)
        if resp.is_error:
            message = f"Polygon {ymd} 오류 {resp.status_code}: {' '.join(resp.text.split())[:300]}"
            raise httpx.HTTPStatusError(message, request=resp.request, response=resp)
        data = resp.json()
    finally:
        if own:
            cli.close()
    if data.get("status") not in ("OK", "DELAYED"):
        raise RuntimeError(f"Polygon {ymd} 응답 상태 {data.get('status')}: {str(data.get('error'))[:300]}")
    out: list[dict] = []
    for x in data.get("results") or []:
        # Polygon 은 우선주를 소문자 p 로 적는다. 그대로 대문자로 바꾸면 다른 회사의 보통주와 같아진다(AT&T 우선주
        # TpC 와 튜터페리니 TPC. 2026-12 발행본에는 15달러와 104달러가 번갈아 저장됐다). 바꾼 뒤에도 소문자가 남는
        # 기호는 발행 전 거래(w)나 신주인수권(r)이라 회사 자료가 없다.
        ticker = re.sub(r"p([A-Z]?)$", r"-P\1", x.get("T") or "").replace(".", "-")
        close = x.get("c")
        if not ticker.isupper() or close is None:
            continue
        out.append(
            {
                "ticker": ticker,
                "date": ymd,
                "open": x.get("o"),
                "high": x.get("h"),
                "low": x.get("l"),
                "close": close,
                "volume": int(round(float(x.get("v") or 0))),
            }
        )
    return pl.DataFrame(out, schema=_SCHEMA)
