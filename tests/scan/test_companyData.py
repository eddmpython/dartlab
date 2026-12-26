"""회사별 횡단 조회, 동적 축 등록표와 원시 데이터 계약 회귀."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import Mock

import polars as pl
import pytest

from dartlab.core.scanAccess import COMPANY_AXES, getScanAccess
from dartlab.providers.dart.builder.scanAggregator import _scanMarketSummary
from dartlab.scan.builders.kr.report.fieldCatalog import _COMPOSITE_AXIS_FIELDS
from dartlab.scan.builders.kr.report.fields import _loadCompositeAxis
from dartlab.scan.io import parquet
from dartlab.scan.router import _AXIS_REGISTRY
from dartlab.scan.scanClass import Scan

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("axis", sorted(COMPANY_AXES))
def testCompanyUsesNativeColumns(axis, monkeypatch):
    entry = _AXIS_REGISTRY[axis]
    frame = pl.DataFrame({"stockCode": ["005930"]})
    scanner = Mock(return_value=frame)
    monkeypatch.setattr(f"{entry.module}.{entry.fn}", scanner)
    assert getScanAccess().axis(axis) is frame
    scanner.assert_called_once_with(verbose=False)


def testUnknownCompanyAxisRefused():
    with pytest.raises(KeyError):
        getScanAccess().axis("screen")


def testMarketGroupingUsesScanListing(monkeypatch):
    meta = {"005930": {"market": "KOSPI"}, "000660": {"market": "KOSPI"}}
    monkeypatch.setattr(parquet, "loadListing", lambda: ({}, {}, set(), meta))
    frame = pl.DataFrame({"stockCode": ["005930", "000660", "missing"], "value": [1, 3, 5]})
    result = _scanMarketSummary(frame)
    assert dict(result.select("시장", "value_평균").iter_rows()) == {"KOSPI": 2.0, "미분류": 5.0}


@pytest.mark.parametrize(("browser", "name"), [(False, "finance.parquet"), (True, "finance-lite.parquet")])
def testFinanceFileSelection(browser, name, monkeypatch, tmp_path):
    from dartlab.core import dataLoader

    monkeypatch.setattr(dataLoader, "_IS_PYODIDE", browser)
    monkeypatch.setattr(parquet, "_ensureScanData", lambda: tmp_path)
    assert getScanAccess().financePath() == tmp_path / name


def testRawFinancePushdown(monkeypatch, tmp_path):
    result = pl.LazyFrame({"stockCode": ["005930"]})
    raw = Mock(return_value=result)
    monkeypatch.setattr(parquet, "_loadRawFinanceViaDuckDb", raw)
    keys = {"ifrs-full_Revenue", "매출액"}
    assert getScanAccess().rawFinance(tmp_path, ["IS", "CIS"], 2021, keys) is result
    raw.assert_called_once_with(tmp_path, sjDivs=["IS", "CIS"], sinceYear=2021, accountIds=keys, accountNms=keys)


def testScanRejectsUnownedModule(monkeypatch):
    monkeypatch.setitem(_AXIS_REGISTRY, "debt", replace(_AXIS_REGISTRY["debt"], module="dartlab.scanExtra"))
    monkeypatch.setitem(_AXIS_REGISTRY, "account", replace(_AXIS_REGISTRY["account"], listModule="dartlab.viz"))
    with pytest.raises(ValueError):
        Scan()("debt")
    with pytest.raises(ValueError):
        Scan()("account")


def testCompositeAxisRejectsUnownedModule(monkeypatch):
    monkeypatch.setitem(_COMPOSITE_AXIS_FIELDS["axis.debt.icr"], "module", "dartlab.quant")
    with pytest.raises(ValueError):
        _loadCompositeAxis("axis.debt.icr", {})
