"""Company를 provider에서 직접 호출해도 같은 서비스가 시장별 계약을 지킨다."""

from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from dartlab.core.companyServices import CompanyServices, getCompanyServices, registerCompanyServices
from dartlab.providers.dart.company import Company as DartCompany
from dartlab.providers.edgar.company import Company as EdgarCompany

pytestmark = pytest.mark.unit


def testCompanyServiceContract() -> None:
    services = getCompanyServices()
    assert isinstance(services, CompanyServices)
    with pytest.raises(TypeError, match="CompanyServices"):
        registerCompanyServices(SimpleNamespace())
    assert getCompanyServices() is services


def testCompanyAccessResolvesAtCallTime(monkeypatch) -> None:
    """회사를 최초 조회한 후에도 현재 등록된 공개 진입점을 사용한다."""
    import dartlab
    from dartlab.core.companyAccess import listing, openCompany

    monkeypatch.setattr(dartlab, "Company", lambda code: ("KR", code))
    assert openCompany("005930") == ("KR", "005930")
    monkeypatch.setattr(dartlab, "Company", lambda code: ("US", code))
    assert openCompany("AAPL") == ("US", "AAPL")
    monkeypatch.setattr(dartlab, "listing", None)
    with pytest.raises(TypeError, match="listing"):
        listing()


@pytest.mark.parametrize(("provider", "code"), [(DartCompany, "005930"), (EdgarCompany, "AAPL")])
def testAskUsesCompanyCode(monkeypatch, provider, code) -> None:
    getCompanyServices()
    ask = Mock(return_value="답변")
    monkeypatch.setitem(sys.modules, "dartlab.ai.kernel", SimpleNamespace(ask=ask))
    company = SimpleNamespace(stockCode=code)
    assert provider.ask(company, "최근 매출은?", provider="local", reflect=True) == "답변"
    ask.assert_called_once_with(
        "최근 매출은?", stockCode=code, provider="local", model=None, stream=False, reflect=True
    )
    chunks = iter(("매출", " 증가"))
    ask.return_value = chunks
    assert provider.ask(company, "매출 증감은?", stream=True) is chunks
    assert ask.call_args.kwargs["stream"] is True


@pytest.mark.parametrize(("provider", "market"), [(DartCompany, "KR"), (EdgarCompany, "US")])
def testDirectProviderDispatch(monkeypatch, provider, market) -> None:
    import dartlab.analysis.financial as financial
    from dartlab.macro import Macro

    company = provider.__new__(provider)
    analysis = Mock(return_value="재무")
    monkeypatch.setattr(financial, "Analysis", lambda: analysis)
    assert company._analysisImpl() == "재무"
    analysis.assert_called_once_with()
    assert company._analysisImpl("financial", "수익성", basePeriod="2024") == "재무"
    analysis.assert_called_with("financial", "수익성", company=company, basePeriod="2024")

    macro = Mock(return_value="거시")
    monkeypatch.setattr(Macro, "__call__", macro)
    assert company.macro("rates", "base", overrides={"rate": 1}) == "거시"
    macro.assert_called_once_with("rates", "base", company=company, market=market, overrides={"rate": 1})


def testQuantOptionsRespectProviderContract(monkeypatch) -> None:
    from dartlab.quant import Quant
    from dartlab.synth import overrides

    calculate = Mock(return_value={"value": 10})
    monkeypatch.setattr(Quant, "__call__", calculate)
    assumptions = Mock(return_value={"window": 30})
    monkeypatch.setattr(overrides, "buildAssumptions", assumptions)
    custom = {"window": 20, "bogus": 0}
    result = DartCompany._quantImpl(SimpleNamespace(stockCode="005930"), metric="SMA", overrides=custom, window=30)
    calculate.assert_called_once_with("SMA", "005930", window=30)
    assert result["assumptions"] == {"window": 30}
    assumptions.assert_called_once_with({"value": 10, "window": 30}, engine="quant", overrides={"window": 20})

    calculate.return_value = {"value": 11}
    result = EdgarCompany._quantImpl(SimpleNamespace(stockCode="AAPL"), "SMA", overrides=custom)
    calculate.assert_called_with("SMA", "AAPL", overrides=custom)
    assert result == {"value": 11}
    assert custom == {"window": 20, "bogus": 0}


@pytest.mark.parametrize("provider", [DartCompany, EdgarCompany])
def testStoryValidationAndImpact(monkeypatch, provider) -> None:
    from dartlab.analysis.financial import storyValidation
    from dartlab.story import narrative

    company = provider.__new__(provider)
    monkeypatch.setattr(storyValidation, "calcStoryPrecedents", lambda company: [1])
    monkeypatch.setattr(storyValidation, "calcPlausibilityBand", lambda company: [2])
    monkeypatch.setattr(storyValidation, "calcValuationSins", lambda company: {"severity": "critical"})
    assert company.validateStory() == {
        "precedents": [1],
        "plausibility": [2],
        "rules": {"severity": "critical"},
        "overall": "critical",
    }
    monkeypatch.setattr(narrative, "buildCausalWeights", lambda company, options: [{"weight": 0.7}])
    monkeypatch.setattr(narrative, "buildValuationImpact", lambda chains: {"weight": chains[0]["weight"]})
    assert company.valuationImpact() == {"weight": 0.7}
