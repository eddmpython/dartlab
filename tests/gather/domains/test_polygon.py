"""dartlab.gather.domains.polygon mirror — fetchGroupedDaily 단위 테스트 (P-G7).

룰 7 (src↔tests 1:1 mirror) 슬롯 + grouped-daily 파싱 계약 검증. 주입 fake httpx.Client 로
네트워크 없이: OK 파싱(SEC 기호·date 정규화·volume 반올림 int)·404 빈·오류 본문 전달·빈 apiKey raise.
"""

from __future__ import annotations

import importlib

import httpx
import polars as pl
import pytest

pytestmark = pytest.mark.unit


class _FakeClient:
    """주입용 동기 client. 정해 둔 상태 코드와 본문을 돌려주고 요청 주소와 헤더를 기록한다."""

    def __init__(self, payload: dict | None = None, status: int = 200) -> None:
        self.payload = payload or {}
        self.status = status
        self.requests: list[httpx.Request] = []

    def get(self, url: str, params: dict | None = None, headers: dict | None = None) -> httpx.Response:
        self.requests.append(httpx.Request("GET", url, params=params, headers=headers))
        return httpx.Response(self.status, json=self.payload, request=self.requests[-1])


def test_smoke_import() -> None:
    """``dartlab.gather.domains.polygon`` 모듈 import 가능 — 모듈 구조 회귀 차단."""
    importlib.import_module("dartlab.gather.domains.polygon")


def test_grouped_daily_parses_results() -> None:
    """OK 응답 → date(YYYYMMDD)·OHLCV·volume 반올림 int 로 정규화한다."""
    from dartlab.gather.domains import polygon

    client = _FakeClient(
        {
            "status": "OK",
            "results": [
                {"T": "AAPL", "o": 1, "h": 2.0, "l": 0.5, "c": 1.5, "v": 1000.4},
                {"T": "MSFT", "o": 3.0, "h": 4.0, "l": 2.5, "c": 3.5, "v": 2000.6},
                {"T": None, "c": 9.0},  # ticker 없음 → 스킵
                {"T": "SKIP", "c": None},  # close 없음 → 스킵
            ],
        }
    )

    df = polygon.fetchGroupedDaily("2026-06-22", apiKey="k", client=client)

    assert isinstance(df, pl.DataFrame)
    assert df.height == 2
    assert df.columns == ["ticker", "date", "open", "high", "low", "close", "volume"]
    assert df["ticker"].to_list() == ["AAPL", "MSFT"]
    assert df["date"].to_list() == ["20260622", "20260622"]
    assert df["volume"].to_list() == [1000, 2001]  # 반올림 int
    assert df.schema["open"] == pl.Float64  # 정수로 온 가격도 실수 열로 고정해 여러 날을 이어 붙일 수 있다
    # date 는 '-' 제거해 ISO 로 URL 구성. 키는 주소에 넣지 않는다(오류 메시지와 기록에 남는다).
    request = client.requests[0]
    assert request.url.path.endswith("/2026-06-22") and request.url.params["adjusted"] == "true"
    assert "apiKey" not in str(request.url) and request.headers["Authorization"] == "Bearer k"


def test_grouped_daily_class_share_normalized_to_sec_dash() -> None:
    """클래스주 점 구분자(BRK.B) → SEC 대시(BRK-B) 정규화. 유니버스(SEC)·runtime 키 일치 보장."""
    from dartlab.gather.domains import polygon

    client = _FakeClient(
        {
            "status": "OK",
            "results": [
                {"T": "BRK.B", "o": 400.0, "h": 410.0, "l": 399.0, "c": 405.0, "v": 100.0},
                {"T": "BF.A", "o": 30.0, "h": 31.0, "l": 29.0, "c": 30.5, "v": 50.0},
            ],
        }
    )
    df = polygon.fetchGroupedDaily("20260629", apiKey="k", client=client)
    assert df["ticker"].to_list() == ["BRK-B", "BF-A"]  # 점 → 대시(SEC convention)


def test_grouped_daily_preferred_share_does_not_take_common_ticker() -> None:
    """AT&T 우선주 TpC 를 TPC 로 바꾸면 튜터페리니 보통주와 섞인다. 발행 전 거래 기호는 버린다."""
    from dartlab.gather.domains import polygon

    rows = [{"T": t, "o": c, "h": c, "l": c, "c": c, "v": 1} for t, c in [("TPC", 104.04), ("TpC", 15.03), ("XYZw", 9)]]
    df = polygon.fetchGroupedDaily("20261230", apiKey="k", client=_FakeClient({"status": "OK", "results": rows}))
    assert dict(df.select("ticker", "close").iter_rows()) == {"TPC": 104.04, "T-PC": 15.03}


def test_grouped_daily_404_returns_empty() -> None:
    """404(미확정/휴장일) → 빈 DataFrame (raise 아님)."""
    from dartlab.gather.domains import polygon

    df = polygon.fetchGroupedDaily("20260101", apiKey="k", client=_FakeClient(status=404))
    assert df.is_empty()


def test_grouped_daily_error_is_not_a_holiday() -> None:
    """오류를 빈 표로 바꾸면 휴장일과 구분되지 않아 빠진 날로 남는다. 사유를 담아 올린다."""
    from dartlab.gather.domains import polygon

    client = _FakeClient({"status": "ERROR", "error": "quota exceeded"})
    with pytest.raises(RuntimeError, match="quota exceeded"):
        polygon.fetchGroupedDaily("20260622", apiKey="k", client=client)
    client = _FakeClient({"status": "NOT_AUTHORIZED", "message": "upgrade your plan"}, status=403)
    with pytest.raises(httpx.HTTPStatusError, match="upgrade your plan"):
        polygon.fetchGroupedDaily("20260622", apiKey="k", client=client)


def test_grouped_daily_empty_apikey_raises() -> None:
    """apiKey 빈 문자열 → ValueError (도메인은 env 미참조, 호출자 주입 강제)."""
    from dartlab.gather.domains import polygon

    with pytest.raises(ValueError, match="apiKey"):
        polygon.fetchGroupedDaily("20260622", apiKey="")
