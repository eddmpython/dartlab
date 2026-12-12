"""dartlab.gather.ecos.catalog mirror 슬롯 — smoke import (P-G7.2).

룰 7 (src↔tests 1:1 mirror) 만족용 placeholder. 본격 단위 테스트는 후속.
"""

from __future__ import annotations

import importlib

import pytest

pytestmark = pytest.mark.unit


def test_smoke_import() -> None:
    """``dartlab.gather.ecos.catalog`` 모듈 import 가능 — 모듈 구조 회귀 차단."""
    importlib.import_module("dartlab.gather.ecos.catalog")


def test_fxSeriesPointsEveryCurrencyAtAnIndicatorWithItsQuoteUnit() -> None:
    """외화 채무보증 환산이 읽을 대원화 환율 지표와 고시 단위.

    원/유로는 표 731Y001 항목 0000003 이다(731Y003 0000003 은 위안 값이라 2026-12-12 에 바로잡았다).
    """
    from dartlab.gather.ecos.catalog import _INDICATORS, fxSeries

    series = fxSeries()
    assert series["USD"] == ("USDKRW", 1)
    assert series["JPY"] == ("JPYKRW", 100)
    assert series["EUR"] == ("EURKRW", 1)
    assert (_INDICATORS["EURKRW"]["table"], _INDICATORS["EURKRW"]["item"]) == ("731Y001", "0000003")
    assert all(sid in _INDICATORS for sid, _ in series.values())
    assert all(per in (1, 100) for _, per in series.values())
