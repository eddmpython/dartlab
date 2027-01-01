"""시장 내 위치는 재무 스캔의 값을 사용한다.

사업보고서 행의 최신 연도를 시장 전체에서 하나로 정하면 결산월이 다른 7개 회사만 남아 거의 모든 회사가 비교 대상
없음으로 표시됐다(2026-12 공개 자료).
"""

from __future__ import annotations

from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.scan.builders.kr.extended import calcPeerPosition
from dartlab.scan.io.parquet import ScanDataError
from dartlab.viz.generators.core import specPeerRadar

pytestmark = pytest.mark.unit


def _patchScans(monkeypatch, count: int = 100) -> None:
    codes = [f"{i:06d}" for i in range(count)]
    values = [float(i) for i in range(count)]
    monkeypatch.setattr(
        "dartlab.scan.financial.profitability.scanProfitability",
        lambda **_k: pl.DataFrame({"stockCode": codes, "opMargin": values, "roe": values}),
    )
    monkeypatch.setattr(
        "dartlab.scan.financial.growth.scanGrowth",
        lambda **_k: pl.DataFrame({"stockCode": codes, "revenueCagr": [None, *values[1:]]}),
    )
    monkeypatch.setattr(
        "dartlab.scan.financial.quality.scanQuality",
        lambda **_k: pl.DataFrame({"stockCode": codes, "accrualRatio": values}),
    )
    monkeypatch.setattr(
        "dartlab.scan.debt.scanner.scanDebtMix",
        lambda: {code: {"총부채": 1.0, "부채비율": value} for code, value in zip(codes, values, strict=True)},
    )


def testPercentilesComeFromTheScans(monkeypatch) -> None:
    _patchScans(monkeypatch)

    position = calcPeerPosition(SimpleNamespace(stockCode="000090"))

    assert position["total_stocks"] == 100
    assert position["profitability_pct"] == 90.0
    assert position["growth_pct"] == 89.9
    assert position["quality_pct"] == 9.0  # 발생액비율은 낮을수록 좋다
    assert position["debt_pct"] == 90.0
    assert (position["op_margin"], position["roe"], position["debt_ratio"]) == (90.0, 90.0, 90.0)


def testMissingValueStaysMissing(monkeypatch) -> None:
    _patchScans(monkeypatch)

    position = calcPeerPosition(SimpleNamespace(stockCode="000000"))

    assert position["growth_pct"] is None
    assert specPeerRadar(position)["categories"] == ["수익성", "이익품질", "안정성"]
    assert specPeerRadar({"profitability_pct": 90, "debt_pct": 10}) is None


def testUnknownCompanyAndUnreadableDataReturnNone(monkeypatch) -> None:
    _patchScans(monkeypatch)
    assert calcPeerPosition(SimpleNamespace(stockCode="999999")) is None

    def fail(**_kwargs):
        raise ScanDataError("finance_prebuild_read", "손상")

    monkeypatch.setattr("dartlab.scan.financial.profitability.scanProfitability", fail)
    assert calcPeerPosition(SimpleNamespace(stockCode="000090")) is None
