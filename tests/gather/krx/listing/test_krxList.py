"""dartlab.gather.krx.listing.krxList mirror 슬롯 — smoke import (P-G7.2).

룰 7 (src↔tests 1:1 mirror) 만족용 placeholder. 본격 단위 테스트는 후속.
"""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit


def test_smoke_import() -> None:
    """``dartlab.gather.krx.listing.krxList`` 모듈 import 가능 — 모듈 구조 회귀 차단."""
    importlib.import_module("dartlab.gather.krx.listing.krxList")


def test_krx_endpoints_use_https() -> None:
    """KRX 정보데이터시스템은 http 요청을 301로 넘겨 POST 본문이 사라진다. 요청 주소와 Referer는 https여야 한다."""
    mod = importlib.import_module("dartlab.gather.krx.listing.krxList")
    assert mod._KRX_URL.startswith("https://data.krx.co.kr/")
    assert mod._KRX_HEADERS["Referer"].startswith("https://data.krx.co.kr/")
