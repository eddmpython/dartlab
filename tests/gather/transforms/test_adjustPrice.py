"""시세에서 감지한 분할과 명시적 이벤트의 조정 기준을 검증한다."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.gather.transforms.adjustPrice import applyAdjustment, detectEventsFromPrices

pytestmark = pytest.mark.unit


def test_detectEventsFromPrices_and_applyAdjustment() -> None:
    raw = pl.DataFrame(
        {
            "ISU_CD": ["A", "B", "A", "A"],
            "BAS_DD": ["20240401", "20240101", "20240101", "20240201"],
            "TDD_CLSPRC": [10.0, 24.0, 60.0, 30.0],
            "FLUC_RT": [0.0, 0.0, 0.0, 0.0],
        }
    )
    events = detectEventsFromPrices(raw)
    assert events["ratio"].to_list() == pytest.approx([2.0, 3.0])
    result = applyAdjustment(raw, events)
    assert result["TDD_CLSPRC"].to_list() == pytest.approx([10.0, 10.0, 10.0, 24.0])
    assert result["splitFactor"].to_list() == pytest.approx([1 / 6, 1 / 3, 1.0, 1.0])


def test_applyAdjustment_dividend_and_split_on_same_day() -> None:
    prices = pl.DataFrame({"ISU_CD": ["A", "A"], "BAS_DD": ["20240101", "20240201"], "TDD_CLSPRC": [100, 45]})
    events = pl.DataFrame(
        {
            "ISU_CD": ["A", "A"],
            "BAS_DD": ["20240201", "20240201"],
            "type": ["split", "dividend"],
            "ratio": [2.0, None],
            "divPerShare": [None, 5.0],
        }
    )
    result = applyAdjustment(prices, events, mode="tr")
    assert result["divFactor"].to_list() == pytest.approx([0.9, 1.0])
    assert result["TDD_CLSPRC"].to_list() == pytest.approx([45, 45])
    assert prices["TDD_CLSPRC"].to_list() == [100, 45]
