"""동일한 입력을 보고서, 등록 도구와 MCP의 공개 진입점으로 조회한다."""

from importlib import import_module
from types import SimpleNamespace

import polars as pl
import pytest

from dartlab.ai.tools.registry import executeTool
from dartlab.analysis.financial import companyWacc
from dartlab.analysis.financial.valuation import calcDcf, calcSensitivity
from dartlab.core.utils.extract import AnnualSeries
from dartlab.mcp.protocol import executeAskWorkbenchTool
from dartlab.providers.dart.finance.frameTimeseries import buildTimeseriesFromFrame
from dartlab.story.registry import buildBlocks

pytestmark = pytest.mark.unit


class Sample:
    stockCode = "005930"
    corpName = "가상 기업"
    currency = "KRW"
    sectorParams = None

    def __init__(self):
        self._cache = {"_priceContext": None}
        self._report = SimpleNamespace(extract=self.extract)
        self.flows = {
            "operating_cashflow": [2000.0] * 4,
            "purchase_of_property_plant_and_equipment": [-1000.0] * 4,
        }

    def extract(self, key):
        if key == "stockTotal":
            return pl.DataFrame(
                {"se": ["보통주"], "stlm_dt": ["2025-12-31"], "distb_stock_co": ["10"], "rcept_no": ["20260310000001"]}
            )
        return None

    def _buildFinanceSeries(self, *, freq):
        if freq != "Y":
            return None
        data = AnnualSeries(
            {
                "IS": {"sales": [40000.0] * 4},
                "CF": self.flows,
                "BS": {
                    "shortterm_borrowings": [0.0] * 4,
                    "cash_and_cash_equivalents": [0.0] * 4,
                    "noncontrolling_interests_equity": [0.0] * 4,
                },
            }
        )
        if hasattr(self, "evidence"):
            data.flowEvidence = self.evidence
        return data, ["2022", "2023", "2024", "2025"]

    def _getFinanceBuild(self, *args, **kwargs):
        raise AssertionError("도구에서 독립적으로 분기 입력을 선택했습니다.")


@pytest.fixture
def company(monkeypatch):
    sample = Sample()
    monkeypatch.setattr(companyWacc, "resolveCompanyWacc", lambda _: {"wacc": 10.0})
    for name in ("dcfValuationTool", "sensitivityAnalysis"):
        module = import_module("dartlab.ai.tools." + name)
        monkeypatch.setattr(module, "resolveCompanyOrNone", lambda code: sample)
    return sample


def testReportAndTools(company):
    report = buildBlocks(company, keys={"dcfValuation", "sensitivity"})
    base = calcDcf(company)
    grid = calcSensitivity(company)
    assert base["perShareValue"] is not None, base
    assert grid["baseValue"] == base["perShareValue"]
    for key in ("dcfValuation", "sensitivity"):
        assert f"{base['perShareValue']:,.0f}" in repr(report[key])
    for execute in (executeTool, executeAskWorkbenchTool):
        response = execute("DCFValuation", {"stockCode": company.stockCode, "scenarios": ["base"]})
        assert response["ok"], response
        value = response["data"]
        assert value["scenarios"]["base"]["perShareValue"] == base["perShareValue"]
        assert value["basis"] == base["basis"]
        assert value["period"] == "2025"
        assert value["unit"] == "KRW"
        assert value["basis"]["sharesInput"]["rceptNo"] == "20260310000001"


def testTerminalAndMcpFromFilingRows(company, monkeypatch):
    """외부 공시 행을 입력해 원문에서 로컬 API 응답까지 같은 금액과 근거를 확인한다."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from dartlab.server.api import analysis

    for variable in ("SPACE_ID", "DARTLAB_CHANNEL", "DARTLAB_TUNNEL", "DARTLAB_MCP_HTTP", "DARTLAB_HOST"):
        monkeypatch.delenv(variable, raising=False)
    rows = []
    receipts = ["20250515000001", "20250814000001", "20251114000001", "20260310000001"]
    for quarter, receipt in enumerate(receipts, 1):
        for account, label, amount in (
            ("ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", 500),
            ("ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "유형자산의 취득", -250),
        ):
            rows.append(
                {
                    "bsns_year": "2025",
                    "reprt_nm": f"{quarter}분기",
                    "rcept_no": receipt,
                    "fs_div": "CFS",
                    "currency": "KRW",
                    "sj_div": "CF",
                    "account_id": account,
                    "account_nm": label,
                    "account_detail": "-",
                    "thstrm_amount": str(amount * quarter),
                    "thstrm_add_amount": None,
                }
            )
    series, periods = buildTimeseriesFromFrame(pl.DataFrame(rows), stockCode=company.stockCode)
    assert periods == [f"2025-Q{quarter}" for quarter in range(1, 5)]
    company.evidence = series.flowEvidence
    for key in company.flows:
        company.flows[key][-1] = sum(series["CF"][key])
    monkeypatch.setattr(analysis, "getCompany", lambda code: company)
    app = FastAPI()
    app.include_router(analysis.router)
    with TestClient(app) as client:
        response = client.get(f"/api/company/{company.stockCode}/dcf")
        assert response.status_code == 200, response.text
        terminal = response.json()
    assert terminal["status"] == "usable", terminal
    viaMcp = executeAskWorkbenchTool("DCFValuation", {"stockCode": company.stockCode, "scenarios": ["base"]})["data"]
    assert terminal["perShareValue"] == viaMcp["scenarios"]["base"]["perShareValue"]
    assert terminal["basis"]["flowEvidence"] == viaMcp["basis"]["flowEvidence"]
    assert terminal["grid"] == calcSensitivity(company)["grid"]
    operands = terminal["basis"]["flowEvidence"]["2025-Q4"]["operating_cashflow"]["operands"]
    assert [item["rceptNo"] for item in operands] == receipts[3:1:-1]
    assert f"{terminal['perShareValue']:,.0f}" in repr(buildBlocks(company, keys={"dcfValuation"})["dcfValuation"])


@pytest.mark.parametrize("years", [5, 7])
def testGridCoordinates(company, years):
    args = {"stockCode": company.stockCode, "projectionYears": years}
    request = {**args, "waccRange": [9, 11, 3], "growthRange": [1, 5, 5]}
    response = executeAskWorkbenchTool("SensitivityAnalysis", request)
    assert response["ok"], response
    data = response["data"]
    assert data["matrix"] == executeTool("SensitivityAnalysis", request)["data"]["matrix"]
    assert data["waccValues"] == [9, 10, 11]
    assert data["growthValues"] == [1, 2, 3, 4, 5]
    assert data["baseAssumption"]["projectionYears"] == years
    assert data["excluded"] == []
    for i, rate in enumerate(data["waccValues"]):
        for j, growth in enumerate(data["growthValues"]):
            value = calcDcf(company, overrides={"wacc": rate, "terminalGrowth": growth}, projectionYears=years)
            assert data["matrix"][i][j] == value["perShareValue"]
    for growth in (1, 3):
        request = {**args, "wacc": 10, "terminalGrowthRate": growth, "scenarios": ["base"]}
        direct = executeAskWorkbenchTool("DCFValuation", request)
        assert direct["ok"], direct
        assert direct["data"]["scenarios"]["base"]["perShareValue"] == data["matrix"][1][growth - 1]
    if years == 5:
        assert data["matrix"][1][2] == pytest.approx(1373.27643689, abs=1e-6)
        assert data["matrix"][1][0] == pytest.approx(1096.82984285, abs=1e-6)


def testInvalidCellsAndInputs(company):
    args = {"stockCode": company.stockCode, "waccRange": [5, 6, 2], "growthRange": [4, 5, 2]}
    result = executeAskWorkbenchTool("SensitivityAnalysis", args)
    assert result["ok"], result
    assert result["data"]["matrix"][0][1] is None
    assert result["data"]["excluded"][0]["reason"]
    assert not executeTool("SensitivityAnalysis", args | {"growthRange": [6, 7, 2]})["ok"]
    assert not executeTool("DCFValuation", {"stockCode": company.stockCode, "projectionYears": 0})["ok"]
    assert not executeTool("DCFValuation", {"stockCode": company.stockCode, "wacc": 4, "terminalGrowthRate": 4})["ok"]


def testLowRateScenarioBounds(company):
    request = {"stockCode": company.stockCode, "wacc": 4.0, "terminalGrowthRate": 0.0}
    response = executeTool("DCFValuation", request)
    assert response["ok"], response
    scenarios = response["data"]["scenarios"]
    assert {name: (row["discountRate"], row["terminalGrowth"]) for name, row in scenarios.items()} == {
        "bear": (5, -0.5),
        "base": (4, 0),
        "bull": (3, 0.5),
    }
    low, base, high = [scenarios[name]["perShareValue"] for name in ("bear", "base", "bull")]
    assert low < base < high
    assert f"range={low:,.0f}~{high:,.0f}" in response["summary"]

    limited = executeTool("DCFValuation", request | {"wacc": 1.0})
    assert limited["ok"], limited
    assert set(limited["data"]["scenarios"]) == {"bear", "base"}
    assert any("[bull]" in msg for msg in limited["data"]["warnings"])


@pytest.mark.parametrize(
    ("name", "prefix", "options"),
    [
        ("DCFValuation", "dcf", [{"wacc": 8}, {"wacc": 9}, {"wacc": 9, "terminalGrowthRate": 1}]),
        (
            "SensitivityAnalysis",
            "sensitivity",
            [{"waccRange": [8, 10, 3]}, {"waccRange": [9, 11, 3]}, {"growthRange": [1, 3, 3]}],
        ),
    ],
)
def testDifferentAssumptionsKeepSeparateCitations(company, name, prefix, options):
    from dartlab.ai.agent import _appendRuntimeEvidenceRefs

    evidence = []
    for params in [{}, *options, options[0] | {"projectionYears": 7}]:
        request = {"stockCode": company.stockCode, **params}
        response = executeTool(name, request)
        assert response["ok"], response
        refs = response["refs"]
        table = next(ref["id"] for ref in refs if ref["kind"] == "tableRef")
        if not params:
            assert table == f"{prefix}:{company.stockCode}:matrix"
        assert next(ref["source"] for ref in refs if ref["kind"] == "dateRef") == table
        if prefix == "sensitivity":
            assert all(ref["source"] == table for ref in refs if ref["kind"] == "valueRef")
        expected = len(evidence) + len(refs)
        _appendRuntimeEvidenceRefs(evidence, refs)
        assert len(evidence) == expected
        _appendRuntimeEvidenceRefs(evidence, executeAskWorkbenchTool(name, request)["refs"])
        assert len(evidence) == expected


@pytest.mark.parametrize("name", ["DCFValuation", "SensitivityAnalysis"])
def testHistoricalRequestMustNotReturnTodaysPrice(company, name):
    result = executeAskWorkbenchTool(name, {"stockCode": company.stockCode, "basePeriod": "2024"})
    assert not result["ok"]
    assert result["data"]["status"] == "blocked"
    assert result["data"]["blockedReason"]


def testPriceAndShareBasis(company):
    company._cache["_priceContext"] = {"currentPrice": 220.0, "marketCap": 2200.0}
    company._report = None
    result = executeTool("DCFValuation", {"stockCode": company.stockCode, "scenarios": []})
    assert result["ok"], result
    assert result["data"]["currentPrice"] == 220.0
    assert set(result["data"]["scenarios"]) == {"base"}
    assert result["data"]["scenarios"]["base"]["perShareValue"] is None
    assert result["data"]["status"] == "partial"


def testFreshPriceSurvivesCompanyEviction(monkeypatch):
    """다른 회사 조회 후에도 유효한 시세만 재사용하고 만료 시 출처 변경을 기록한다."""
    from dartlab.gather.infra.cache import GatherCache, buildCacheSlot
    from dartlab.gather.sources import price
    from dartlab.gather.types import PriceSnapshot

    cache = GatherCache()
    monkeypatch.setattr(price, "_staleCache", cache)
    monkeypatch.setattr(companyWacc, "_regressionBetaStats", lambda *_: None)
    source = PriceSnapshot(current=220, marketCap=2200, source="fixture", fetched_at="2026-12-01")
    slot = buildCacheSlot("price", market="KR")
    cache.putTyped(Sample.stockCode, slot, source)
    assert price._freshMarketQuote(Sample.stockCode, "US") is None

    async def offline(*args, **kwargs):
        return None

    monkeypatch.setattr(price, "fetch", offline)

    def evidence():
        sample = Sample()
        sample._cache.clear()
        result = calcDcf(sample)
        assert result["basis"]["waccEvidence"] == calcSensitivity(sample)["basis"]["waccEvidence"]
        return result["basis"]["waccEvidence"]

    original = evidence()
    assert original["priceSource"] == "fixture" and original["marketCap"] == 2200
    assert original == evidence()
    cache.put(f"{Sample.stockCode}:{slot}", source, ttl=-1)
    assert price._freshMarketQuote(Sample.stockCode, "KR") is None
    assert evidence()["marketCap"] is None
