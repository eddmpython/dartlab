"""WACC 산출의 베타 출처와 자본잠식 처리 회귀.

`computeCompanyWacc` 는 이 라이브러리의 거의 모든 가치평가가 쓰는 할인율이다. 두 결함이
겹쳐 있었다.

첫째, 더 정교한 방법을 켜면 오히려 베타가 낮아졌다. 섹터 이름을 `name` 속성에서 읽는데
그런 속성이 없어(`label` 이다) 언제나 "Unknown" 으로 떨어졌고, 그러면 베타 조회가 반드시
실패해 대체값 1.0 이 나온다. 그런데 호출부가 `method` 를 보지 않고 값만 받아서, 섹터
베타 1.2 대신 1.0 이 들어갔다. 할인율이 낮아지면 가치평가는 부풀어 오른다.

둘째, 자본잠식 기업의 음수 자기자본이 그대로 가중치 계산에 들어갔다. 가중치가 -200% 와
300% 처럼 뒤집히고, 그 조합이 하필 WACC 하한에 걸려 가장 위험한 회사가 가장 싼 할인율을
받았다. 자본 크기에 대해 단조롭지도 않아 -200 억과 -400 억이 전혀 다른 값을 냈다.
"""

from __future__ import annotations

import pytest

from dartlab.analysis.financial._proformaCore import computeCompanyWacc
from dartlab.core.sector import getSectorParamsByName
from dartlab.core.utils.extract import AnnualSeries


def _series(equity: float | None) -> dict:
    """WACC 계산에 필요한 최소 계열."""

    return {
        "BS": {
            "total_stockholders_equity": [equity],
            "shortterm_borrowings": [100e9],
            "longterm_borrowings": [200e9],
            "debentures": [0],
        },
        "IS": {"profit_before_tax": [50e9], "income_tax_expense": [10e9], "finance_costs": [15e9]},
        "periods": ["2024"],
    }


def testBottomUpOptionNeverDegradesBelowTheSectorBeta() -> None:
    """더 정교한 방법을 켰는데 할인율이 낮아지면 방향이 반대다."""

    sectorParams = getSectorParamsByName("IT")

    plain, plainDetails = computeCompanyWacc(_series(500e9), sectorParams=sectorParams)
    bottomUp, bottomUpDetails = computeCompanyWacc(_series(500e9), sectorParams=sectorParams, bottomUpBeta=True)

    assert bottomUpDetails["beta"] >= plainDetails["beta"]
    assert bottomUp >= plain


def testBetaProvenanceIsReported() -> None:
    """대체값과 계산값이 같은 모양으로 나가면 소비자가 신뢰 판단을 못 한다."""

    _wacc, details = computeCompanyWacc(_series(500e9), sectorParams=getSectorParamsByName("IT"))

    assert details["betaSource"] == "sectorParams"


def testBetaOverrideIsLabeledAsSuch() -> None:
    """외부 주입 베타도 출처가 남아야 한다."""

    _wacc, details = computeCompanyWacc(_series(500e9), betaOverride=1.8)

    assert details["beta"] == 1.8
    assert details["betaSource"] == "override"


def testCapitalWeightsStayWithinBounds() -> None:
    """가중치가 구간을 벗어나면 그 뒤 계산 전체가 의미를 잃는다."""

    for equity in (500e9, -200e9, -400e9, 0.0):
        _wacc, details = computeCompanyWacc(_series(equity), sectorParams=getSectorParamsByName("IT"))
        assert 0.0 <= details["equity_weight"] <= 100.0, equity
        assert 0.0 <= details["debt_weight"] <= 100.0, equity


def testInsolventCompanyDoesNotGetTheCheapestDiscountRate() -> None:
    """자본잠식 기업이 하한 할인율을 받으면 가장 위험한 회사가 가장 싸게 평가된다."""

    healthy, _ = computeCompanyWacc(_series(500e9), sectorParams=getSectorParamsByName("IT"))
    insolvent, _ = computeCompanyWacc(_series(-200e9), sectorParams=getSectorParamsByName("IT"))

    assert insolvent > healthy


def testInsolventCasesAgreeWithEachOther() -> None:
    """자본 크기에 따라 값이 튀면 어느 쪽도 믿을 수 없다."""

    first, _ = computeCompanyWacc(_series(-200e9), sectorParams=getSectorParamsByName("IT"))
    second, _ = computeCompanyWacc(_series(-400e9), sectorParams=getSectorParamsByName("IT"))

    assert first == pytest.approx(second)


def testUnknownEquityValueIsFlagged() -> None:
    """자기자본 가치를 세우지 못했으면 그 사실이 결과에 남아야 한다."""

    _wacc, details = computeCompanyWacc(_series(-200e9), sectorParams=getSectorParamsByName("IT"))

    assert details["equityValueUnknown"] is True


def testHealthyCompanyIsNotFlagged() -> None:
    """정상 기업에 미상 표시가 붙으면 경고가 무의미해진다."""

    _wacc, details = computeCompanyWacc(_series(500e9), sectorParams=getSectorParamsByName("IT"))

    assert details["equityValueUnknown"] is False


def _company(series: dict | None = None):
    """시장 데이터 없이 할인율 정본을 계산하는 최소 회사."""

    class _Company:
        stockCode = "999995"
        currency = "KRW"
        sectorParams = getSectorParamsByName("IT")

        def __init__(self) -> None:
            self._cache: dict[str, object] = {}

        def _buildFinanceSeries(self, *, freq: str):
            return (series or _series(500e9)), ["2024"]

    return _Company()


def _betaStats(*, beta: float = 0.8, r2: float = 0.5, clipped: bool = False) -> dict:
    """회귀 베타 통계 모양."""

    return {"beta": beta, "rawBeta": beta, "r2": r2, "n": 240, "clipped": clipped}


@pytest.fixture
def offlineMarket(monkeypatch: pytest.MonkeyPatch):
    """주가 조회를 끊고 회귀 베타 통계를 시험값으로 바꾼다."""
    from dartlab.analysis.financial import _valuationInputs, companyWacc, proforma

    # 공시 주식 수가 없는 가상 회사는 주식 수를 추정할 때도 시세를 조회한다.
    monkeypatch.setattr(_valuationInputs, "_fetchPriceContext", lambda _company: None)
    monkeypatch.setattr(companyWacc, "_fetchPriceContext", lambda _company: None)

    def _set(stats):
        monkeypatch.setattr(proforma, "_fetchBetaStats", lambda *_args, **_kwargs: stats)

    return _set


def testOptionalMarketExceptionGroupDoesNotBreakLocalWacc(monkeypatch: pytest.MonkeyPatch) -> None:
    """AnyIO가 묶은 offline 오류도 선택적 시장 입력 실패로 강등한다."""
    from dartlab.analysis.financial import _investmentAnalysisRoic as roic
    from dartlab.analysis.financial import _valuationInputs, companyWacc, proforma
    from dartlab.core.offlineGuard import OfflineViolation

    def _offlineBeta(*_args, **_kwargs):
        raise ExceptionGroup("optional market lookup failed", [OfflineViolation("network blocked")])

    monkeypatch.setattr(proforma, "_fetchBetaStats", _offlineBeta)
    monkeypatch.setattr(_valuationInputs, "_fetchPriceContext", lambda _company: None)
    monkeypatch.setattr(companyWacc, "_fetchPriceContext", lambda _company: None)
    monkeypatch.setattr(proforma, "computeCompanyWacc", lambda *_args, **_kwargs: (8.5, {}))

    assert roic._estimateWacc(_company()) == 8.5


def testReliableRegressionBetaIsUsed(offlineMarket) -> None:
    """결정계수가 충분하고 흑자인 회사는 회귀 베타를 그대로 쓴다."""
    from dartlab.analysis.financial.companyWacc import resolveCompanyWacc

    offlineMarket(_betaStats(beta=0.8, r2=0.5))
    resolved = resolveCompanyWacc(_company())

    assert resolved["betaSource"] == "regression"
    assert resolved["beta"] == pytest.approx(0.8)
    assert resolved["regressionBetaRejected"] is None


@pytest.mark.parametrize(
    ("stats", "series", "reason"),
    [
        (_betaStats(r2=0.05), None, "결정계수"),
        (_betaStats(beta=0.3, clipped=True), None, "범위"),
        (_betaStats(r2=0.5), {**_series(500e9), "IS": {**_series(500e9)["IS"], "net_profit": [-10e9]}}, "적자"),
        (None, None, "계산하지 못했습니다"),
    ],
)
def testUnreliableRegressionBetaFallsBackToSectorBeta(offlineMarket, stats, series, reason) -> None:
    """결정계수가 낮거나 잘렸거나 적자이면 회귀 베타 대신 업종 베타를 쓰고 이유를 남긴다."""
    from dartlab.analysis.financial.companyWacc import resolveCompanyWacc

    offlineMarket(stats)
    resolved = resolveCompanyWacc(_company(series))

    assert resolved["betaSource"] != "regression"
    assert reason in resolved["regressionBetaRejected"]


def testCostOfEquityHasAFloor() -> None:
    """베타가 아주 낮아도 자기자본비용이 국채 금리에 붙지 않는다."""

    _wacc, details = computeCompanyWacc(_series(500e9), betaOverride=0.1, keFloorBeta=0.5)

    assert details["keFloorApplied"] is True
    assert details["ke"] == pytest.approx(details["rf"] + 0.5 * details["erp"])


def testCostOfEquityFloorIsOffByDefault() -> None:
    """하한을 요청하지 않은 호출은 예전 값을 그대로 낸다."""

    _wacc, details = computeCompanyWacc(_series(500e9), betaOverride=0.1)

    assert details["keFloorApplied"] is False
    assert details["ke"] == pytest.approx(details["rf"] + 0.1 * details["erp"])


def _annual(series: dict) -> AnnualSeries:
    """연간 시계열 표식. 값 하나짜리 손익을 한 해 값으로 읽게 한다."""

    return AnnualSeries(series)


def testFinanceCostsWithinRangeAreUsed() -> None:
    """이자비용이 없고 금융비용이 상한 안이면 금융비용으로 부채 비용을 역산한다."""

    _wacc, details = computeCompanyWacc(_annual(_series(500e9)), betaOverride=1.0)

    assert details["kdSource"] == "financeCosts"
    assert details["kd"] == pytest.approx(15e9 / 300e9 * 100)


def testCostOfDebtAboveUpperUsesRiskFreeSpread() -> None:
    """금융비용이 차입금의 15% 를 넘으면 이자 외 항목이 섞인 값이라 Rf + 1%p 를 쓴다."""

    series = _series(500e9)
    series["IS"] = {**series["IS"], "finance_costs": [100e9]}
    _wacc, details = computeCompanyWacc(_annual(series), betaOverride=1.0)

    assert details["kdSource"] == "rfSpread"
    assert details["kd"] == pytest.approx(details["rf"] + 1.0)


def testInterestExpenseIsPreferredOverFinanceCosts() -> None:
    """이자비용이 있으면 외환차손이 섞인 금융비용보다 먼저 쓴다."""

    series = _series(500e9)
    series["IS"] = {**series["IS"], "interest_expense": [12e9]}
    _wacc, details = computeCompanyWacc(_annual(series), betaOverride=1.0)

    assert details["kdSource"] == "interestExpense"
    assert details["kd"] == pytest.approx(12e9 / 300e9 * 100)


def testValuationModelsShareOneDiscountRate(offlineMarket) -> None:
    """ROIC 와 dFV 가 같은 회사에 서로 다른 할인율을 쓰면 같은 회사를 두 번 다르게 평가한다."""
    from dartlab.analysis.financial._investmentAnalysisRoic import _estimateWacc
    from dartlab.analysis.financial.companyWacc import resolveCompanyWacc
    from dartlab.analysis.valuation._dFVTsd import _tsdResolveWacc

    offlineMarket(_betaStats(beta=0.9, r2=0.4))
    company = _company()
    canonical = resolveCompanyWacc(company)["wacc"]

    assert _estimateWacc(company) == canonical
    assert _tsdResolveWacc(company, {}) == canonical


def testSensitivityAndReverseImpliedUseCompanyDiscountRate(monkeypatch: pytest.MonkeyPatch) -> None:
    """보고서의 민감도 표와 역내재성장률이 업종 기본 할인율(10~13%)로 계산되면 DCF 블록과 할인율이 다르다."""
    from types import SimpleNamespace

    from dartlab.analysis.financial import _valuationDcf, _valuationOther, companyWacc
    from dartlab.analysis.valuation import dcf, priceImplied

    seen: dict[str, object] = {}
    series = _series(500e9)
    monkeypatch.setattr(companyWacc, "resolveCompanyWacc", lambda _company: {"wacc": 8.7})
    for module in (_valuationDcf, _valuationOther):
        monkeypatch.setattr(module, "_getSeriesAndShares", lambda _company: (series, 1_000_000, "KRW"))
        monkeypatch.setattr(module, "_fetchPriceContext", lambda _company: {"currentPrice": 1000.0, "marketCap": 1e12})
    monkeypatch.setattr(_valuationDcf, "_getSectorParams", lambda _company: getSectorParamsByName("IT"))
    monkeypatch.setattr(_valuationDcf, "_proformaFcf", lambda _company, _basePeriod: [1.0, 2.0])

    def _fakeSensitivity(_series, **kwargs):
        seen["sensitivity"] = kwargs
        return SimpleNamespace(grid=[], baseWacc=kwargs["discountRate"], baseTerminalGrowth=3.0, baseValue=1.0)

    def _fakeReverse(_series, *, marketCap, **kwargs):
        seen["reverse"] = kwargs
        return SimpleNamespace(
            impliedGrowthRate=1.0,
            impliedRevenue=1.0,
            marketCap=marketCap,
            latestRevenue=1.0,
            assumedMargin=1.0,
            assumedWacc=kwargs.get("wacc", 10.0),
            signal="fair",
            warnings=[],
        )

    monkeypatch.setattr(dcf, "sensitivityAnalysis", _fakeSensitivity)
    monkeypatch.setattr(priceImplied, "reverseImpliedGrowth", _fakeReverse)

    sensitivity = _valuationDcf.calcSensitivity(_company())
    reverse = _valuationOther.calcReverseImplied(_company())

    assert seen["sensitivity"]["discountRate"] == 8.7
    assert seen["sensitivity"]["proformaFCF"] == [1.0, 2.0]
    assert sensitivity["baseWacc"] == 8.7
    assert seen["reverse"]["wacc"] == 8.7
    assert reverse["assumedWacc"] == 8.7


def testSensitivityGridPassesDiscountRateAndProformaFcf(monkeypatch: pytest.MonkeyPatch) -> None:
    """민감도 그리드의 기준 셀은 받은 할인율로, 모든 셀은 같은 추정 FCF 로 계산한다."""
    from types import SimpleNamespace

    from dartlab.analysis.valuation import _dcfRelative, dcf

    calls: list[dict] = []

    def _fakeDcf(_series, **kwargs):
        calls.append(kwargs)
        rate = kwargs.get("discountRate") or 13.0
        return SimpleNamespace(discountRate=rate, terminalGrowth=3.0, perShareValue=1.0, enterpriseValue=1.0)

    monkeypatch.setattr(dcf, "dcfValuation", _fakeDcf)
    result = _dcfRelative.sensitivityAnalysis({}, shares=1, discountRate=8.7, proformaFCF=[1.0])

    assert result.baseWacc == 8.7
    assert {round(cell["wacc"], 1) for cell in result.grid} == {6.7, 7.7, 8.7, 9.7, 10.7}
    assert all(call["proformaFCF"] == [1.0] for call in calls)


def testBetaFetchDegradesOfflineExceptionGroup(monkeypatch: pytest.MonkeyPatch) -> None:
    """직접 beta 조회도 Linux AnyIO의 offline 그룹을 None으로 정규화한다."""
    from dartlab.analysis.financial import _proformaCore as proformaCore
    from dartlab.core.offlineGuard import OfflineViolation
    from dartlab.gather.domains import naver

    async def _offlineHistory(*_args, **_kwargs):
        raise ExceptionGroup("network candidates failed", [OfflineViolation("network blocked")])

    proformaCore._fetchBeta.cache_clear()
    monkeypatch.setattr(naver, "fetchHistory", _offlineHistory)

    assert proformaCore._fetchBeta("999995", "KRW") is None
