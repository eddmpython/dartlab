"""Piotroski F7와 9점 coverage 계약 회귀."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.quant.alphas import piotroski as owner
from dartlab.quant.alphas.piotroski import _scoreOne, calcPiotroskiSeries

pytestmark = pytest.mark.unit


def _period(*, improving: bool) -> tuple[pl.DataFrame, pl.DataFrame]:
    cur = pl.DataFrame(
        {
            "fy": [2025],
            "total_assets": [100.0],
            "net_profit": [12.0],
            "operating_cf": [20.0],
            "total_liabilities": [35.0],
            "current_assets": [50.0],
            "current_liabilities": [20.0],
            "gross_profit": [45.0],
            "sales": [120.0],
        }
    )
    prev = pl.DataFrame(
        {
            "fy": [2024],
            "total_assets": [100.0],
            "net_profit": [8.0 if improving else 15.0],
            "operating_cf": [10.0],
            "total_liabilities": [45.0],
            "current_assets": [40.0],
            "current_liabilities": [20.0],
            "gross_profit": [30.0],
            "sales": [100.0],
        }
    )
    return cur, prev


def test_missing_share_ledger_does_not_award_f7_or_total() -> None:
    cur, prev = _period(improving=True)

    result = _scoreOne(cur, prev)

    assert result is not None
    assert result["components"]["noNewShares"] is None
    assert result["total"] is None
    assert result["coverage"] == {"observed": 8, "expected": 9, "scoreEligible": False}


def test_share_increase_fails_f7() -> None:
    cur, prev = _period(improving=True)

    result = _scoreOne(cur, prev, sharesCur=110.0, sharesPrev=100.0)

    assert result is not None
    assert result["components"]["noNewShares"] is False
    assert result["coverage"]["scoreEligible"] is True
    assert result["total"] == result["partialTotal"]


def test_flat_share_count_completes_canonical_nine_signals() -> None:
    cur, prev = _period(improving=True)

    result = _scoreOne(cur, prev, sharesCur=100.0, sharesPrev=100.0)

    assert result is not None
    assert result["components"]["noNewShares"] is True
    assert result["coverage"]["observed"] == 9
    assert result["total"] == 9


def test_series_scores_each_year_against_prior_year_without_collecting_full_scan(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cur, prev = _period(improving=True)
    scan = pl.concat([cur, prev]).with_columns(pl.lit("AAA").alias("stockCode"))
    seen: list[type] = []

    def fakeExtract(frame):
        seen.append(type(frame))
        return frame

    monkeypatch.setattr(owner, "loadScanParquet", lambda *_args, **_kwargs: scan.lazy())
    monkeypatch.setattr(owner, "extractAnnualConsolidated", fakeExtract)
    monkeypatch.setattr(owner, "_sharesByYear", lambda _market: {("AAA", "2025"): 100.0, ("AAA", "2024"): 100.0})

    out = calcPiotroskiSeries(market="US")

    # 연간 연결 행 선택은 전 종목 표를 메모리에 올리기 전에 적용한다.
    assert seen == [pl.LazyFrame]
    assert out is not None
    row = out.filter(pl.col("bsns_year") == "2025").row(0, named=True)
    assert row == {"stockCode": "AAA", "bsns_year": "2025", "piotroski": 9}


def test_series_returns_none_when_scan_is_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(owner, "loadScanParquet", lambda *_args, **_kwargs: None)
    assert calcPiotroskiSeries(market="KR") is None
