"""로컬 터미널의 DCF 조회가 다른 기준의 민감도나 외부 요청을 허용하지 않는지 확인한다."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from dartlab.analysis.financial import valuation
from dartlab.server.api import analysis

pytestmark = pytest.mark.unit


@pytest.fixture
def surface(monkeypatch):
    for name in ("SPACE_ID", "DARTLAB_CHANNEL", "DARTLAB_TUNNEL", "DARTLAB_MCP_HTTP", "DARTLAB_HOST"):
        monkeypatch.delenv(name, raising=False)
    app = FastAPI()
    app.include_router(analysis.router)
    company = object()
    receipt = {"period": "2025-Q1", "rceptNo": "20250512000001"}
    flow = {"operating_cashflow": {"value": 120, "operands": [receipt]}}
    basis = {
        "basePeriod": "2025-Q1",
        "flowPeriods": ["2025-Q1"],
        "flowEvidence": {"2025-Q1": flow},
        "sharesInput": {"value": 10, **receipt},
        "debtEvidence": {"cash": receipt},
        "netDebtBasis": "filing",
        "waccEvidence": {"marketCap": 8000, "beta": 1.1, "wacc": 10},
    }
    dcf = {"basis": basis, "status": "usable", "perShareValue": 890, "discountRate": 10, "terminalGrowth": 2}
    grid = {
        "basis": basis,
        "status": "usable",
        "baseValue": 890,
        "baseWacc": 10,
        "baseTerminalGrowth": 2,
        "grid": [{"row": 0, "col": 0, "wacc": 10, "terminalGrowth": 2, "status": "usable", "perShareValue": 890}],
    }
    monkeypatch.setattr(analysis, "getCompany", lambda code: company)
    monkeypatch.setattr(valuation, "calcDcf", lambda subject: dcf if subject is company else None)
    monkeypatch.setattr(valuation, "calcSensitivity", lambda subject: grid if subject is company else None)
    with TestClient(app) as client:
        yield client, dcf, grid


def testTerminalShowsExactBasis(surface):
    client, dcf, grid = surface
    response = client.get("/api/company/005930/dcf")
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["status"] == "usable" and data["stockCode"] == "005930"
    for key in ("flowEvidence", "sharesInput", "debtEvidence", "waccEvidence"):
        assert data["basis"][key] == dcf["basis"][key]
    assert data["perShareValue"] == grid["baseValue"]
    assert data["grid"] == grid["grid"]


@pytest.mark.parametrize("nciBasis, amount", [("bookValue", 100), ("equityDifference", 100), ("assumedZero", 0)])
def testTerminalPreservesCashFlowProxyAndEquityBridge(surface, nciBasis, amount):
    client, dcf, _ = surface
    dcf["basis"].update(
        flowBasis="operatingCashflowLessCapexProxy", projectionYears=5, nci=amount, nciBasis=nciBasis, netDebt=200
    )
    dcf.update(warnings=["현금흐름 대용치 적용"], enterpriseValue=9100 + amount, equityValue=8900)
    data = client.get("/api/company/005930/dcf").json()
    for key in ("flowBasis", "projectionYears", "nci", "nciBasis"):
        assert data["basis"][key] == dcf["basis"][key]
    assert data["warnings"] == dcf["warnings"]
    assert data["enterpriseValue"] - data["basis"]["netDebt"] - amount == data["equityValue"]
    assert data["equityValue"] / data["basis"]["sharesInput"]["value"] == data["perShareValue"]


def testBalanceFallbackDoesNotClaimFilingInputs(surface):
    client, dcf, _ = surface
    dcf["basis"]["netDebtBasis"] = "balanceSheet"
    assert client.get("/api/company/005930/dcf").json()["basis"]["debtEvidence"] is None


def testWrongCenterCellDoesNotDisplayAsVerifiedValue(surface):
    client, _, grid = surface
    grid["grid"][0]["perShareValue"] = 891
    assert client.get("/api/company/005930/dcf").json()["status"] == "blocked"


@pytest.mark.parametrize("field", ["baseValue", "baseWacc", "baseTerminalGrowth", "basis", "grid"])
def testTerminalRejectsDifferentSensitivity(surface, field):
    client, _, grid = surface
    grid[field] = None
    data = client.get("/api/company/005930/dcf").json()
    assert data["status"] == "blocked" and data["blockedReason"]
    assert data["perShareValue"] is None and data["grid"] == []


def testTerminalShowsReasonWithoutPublishingPartialPrice(surface):
    client, dcf, _ = surface
    dcf.update(status="partial", blockedReason="주식 수 미확인", enterpriseValue=9100, equityValue=8900)
    data = client.get("/api/company/005930/dcf").json()
    assert data["blockedReason"] == "주식 수 미확인"
    assert data["enterpriseValue"] is None and data["equityValue"] is None
    assert data["perShareValue"] is None and data["grid"] == []


def testDcfIsReadOnlyAndLocal(surface, monkeypatch):
    client, _, _ = surface
    assert client.post("/api/company/005930/dcf").status_code == 405
    assert client.get("/api/company/invalid/dcf").status_code == 422
    assert client.get("/api/company/005930/dcf", headers={"Host": "remote.invalid"}).status_code == 403
    monkeypatch.setenv("SPACE_ID", "public")
    assert client.get("/api/company/005930/dcf").status_code == 403
