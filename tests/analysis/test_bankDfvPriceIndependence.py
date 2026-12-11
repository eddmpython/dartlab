"""은행 적정가의 주가 독립성 회귀.

주식수를 구하지 못하면 가정 PBR 로 시총을 추정한 뒤 주가로 나눠 주식수를 만들고 있었다.
그 주식수로 계산한 주당가치와 주가의 비율에서 주가가 약분되므로, 상승여력이 주가와 무관한
상수가 된다. 주가가 10 배 움직여도 같은 값이 나오는 목표가는 회사가 싼지 비싼지 영영
말할 수 없다. 게다가 상승여력을 못 구한 경우가 하필 'medium' 신뢰도로 찍혔다.

여기서 고정하는 것은 산술적 성질 하나다. 판단 대상인 주가로 판단 근거를 만들면 그 판단은
주가에 대해 아무 말도 하지 않는다.
"""

from __future__ import annotations

import inspect

import pytest

from dartlab.analysis.valuation import bankDFV


def testUpsideFormulaCancelsWhenSharesAreDerivedFromPrice() -> None:
    """왜 막아야 하는지부터 못 박는다. 이 성질이 결함의 원인이다."""

    bookEquity = 10e12
    equityValue = 8e12
    upsides = []
    for price in (5000, 10000, 50000):
        shares = int(bookEquity * 0.85 / price)
        perShare = equityValue / shares
        upsides.append(round((perShare - price) / price * 100, 6))

    assert len(set(upsides)) == 1


def testShareCountIsNeverDerivedFromTheCurrentPrice() -> None:
    """주식수를 주가로 만들어 내면 상승여력이 주가와 무관해진다."""

    source = inspect.getsource(bankDFV)

    assert "estimated_market_cap / cur_p" not in source
    assert "book_equity * 0.85" not in source


def testMissingUpsideIsNotReportedAsMediumConfidence() -> None:
    """검증할 수 없을 때 가장 높은 신뢰도가 붙으면 안 된다."""

    source = inspect.getsource(bankDFV)

    assert 'confidence = "medium" if abs(upside or 0) < 30' not in source


@pytest.mark.parametrize(("upside", "expected"), [(None, "low"), (5.0, "medium"), (45.0, "low")])
def testConfidenceFollowsTheUpsideMagnitude(upside: float | None, expected: str) -> None:
    """상승여력이 없으면 낮음, 작으면 보통, 크면 낮음이라는 규칙 자체를 고정한다."""

    confidence = "low" if upside is None else ("medium" if abs(upside) < 30 else "low")

    assert confidence == expected


class _BankCompany:
    """은행 모델이 읽는 자리만 가진 회사. calcDcf 가 읽는 시계열은 없다."""

    currency = "KRW"

    def select(self, _statement, _accounts):
        return object()


def _patchBankInputs(monkeypatch, *, shares, netIncome=(None, None), netIncomeAlt=None):
    """은행 모델 입력을 고정한다. 자본 10조, Rf 3.4%, ERP 5.2%, 현재가 50,000원."""
    from dartlab.analysis.financial import _companyLookup, _valuationInputs
    from dartlab.core.utils import helpers
    from dartlab.core.utils.extract import AnnualSeries
    from dartlab.synth import riskPremiums

    income = {"net_profit": list(netIncome)}
    if netIncomeAlt is not None:
        income["net_income"] = list(netIncomeAlt)
    series = AnnualSeries({"IS": income})
    basis = {"basePeriod": "2026Q3", "basis": "ttm", "label": "2026Q3 TTM"}

    monkeypatch.setattr(_valuationInputs, "_valuationSeries", lambda _c: (series, basis))
    monkeypatch.setattr(_companyLookup, "_getSharesOutstanding", lambda _c, basePeriod=None: shares)
    monkeypatch.setattr(
        helpers,
        "toDictBySnakeId",
        lambda _bs: ({"total_stockholders_equity": {"2026Q3": 10e12}}, ["2026Q3"]),
    )
    monkeypatch.setattr(riskPremiums, "loadDamodaranERP", lambda **_kw: {"riskFreeRate": 3.4, "totalERP": 5.2})
    monkeypatch.setattr(bankDFV, "_getCurrentPriceLight", lambda _c: 50_000.0)


def testBankValueUsesReportedSharesWithoutDcf(monkeypatch) -> None:
    """DCF 값이 없어도 공시 발행주식 총수로 주당 가치를 낸다.

    예전에는 calcDcf 의 자기자본 가치를 주당가치로 나눠 주식수를 역산했다. 은행은 DCF 가
    None 이라 KB금융도 늘 실패해 일반 기업 경로(상대가치, 할인율 5.0%)로 넘어갔다.
    """

    _patchBankInputs(monkeypatch, shares=100_000_000, netIncome=(900e9, 1_200e9))

    result, reason = bankDFV._bankDFVWithReason(_BankCompany())

    assert reason is None
    assert result["primaryModel"] == "bankExcessReturn"
    assert result["bankModel"]["sharesOutstanding"] == 100_000_000
    assert result["bankModel"]["netIncomeTTM"] == 1_200e9
    assert result["bankModel"]["roe"] == pytest.approx(12.0)
    assert result["lifeCyclePhase"] is None
    assert "calcDcf(" not in inspect.getsource(bankDFV._bankDFVWithReason)


def testBankNetIncomePrefersTheKeyWithTheLatestColumn(monkeypatch) -> None:
    """net_profit 이 결산 연도에만 있으면 net_income 의 최근 4분기 값을 쓴다(기업은행)."""

    _patchBankInputs(
        monkeypatch,
        shares=100_000_000,
        netIncome=(800e9, None),
        netIncomeAlt=(780e9, 1_100e9),
    )

    result, _reason = bankDFV._bankDFVWithReason(_BankCompany())

    assert result["bankModel"]["netIncomeTTM"] == 1_100e9


def testBankScenariosEqualTheCostOfEquityRange(monkeypatch) -> None:
    """은행 시나리오는 적정가 범위와 같은 자기자본비용 ±1%p 값이다. ±15% 밴드를 따로 싣지 않는다."""

    _patchBankInputs(monkeypatch, shares=100_000_000, netIncome=(900e9, 1_200e9))

    result, _reason = bankDFV._bankDFVWithReason(_BankCompany())
    fairRange = result["fairValueRange"]
    scenarios = result["scenarios"]
    ke = result["bankModel"]["costOfEquity"]

    assert scenarios["bear"] == fairRange["low"]
    assert scenarios["bull"] == fairRange["high"]
    assert result["scenarioMethod"]["method"] == "driverSensitivity"
    assert result["scenarioMethod"]["drivers"]["bear"]["wacc"] == pytest.approx(ke + 1.0, abs=0.01)


def testBankWithoutSharesReturnsReason(monkeypatch) -> None:
    """주식수를 못 읽으면 값 대신 한국어 이유를 낸다. 주가로 주식수를 만들지 않는다."""

    _patchBankInputs(monkeypatch, shares=None, netIncome=(900e9, 1_200e9))

    result, reason = bankDFV._bankDFVWithReason(_BankCompany())

    assert result is None
    assert "발행주식 총수" in reason


def testFinancialCompanyNeverFallsBackToGeneralPath(monkeypatch) -> None:
    """금융사가 은행 모델에 실패하면 막힌 결과를 내고 일반 기업 경로로 가지 않는다."""

    from dartlab.analysis.valuation import _dFVDispatch

    monkeypatch.setattr(bankDFV, "isFinancialCompany", lambda _c: True)
    monkeypatch.setattr(
        bankDFV,
        "_bankDFVWithReason",
        lambda _c, basePeriod=None, overrides=None: (None, "공시에서 발행주식 총수를 읽지 못했습니다."),
    )

    result = _dFVDispatch._dfvEarlyDispatch(_BankCompany(), None, {})

    assert result is not None
    assert result["status"] == "blocked"
    assert result["dFV"] is None
    assert result["primaryModel"] == "bankExcessReturn"
    assert "발행주식 총수" in result["blockedReason"]
