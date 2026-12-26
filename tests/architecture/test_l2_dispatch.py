"""L2의 등록 대상, 소유 패키지와 이전 계산 경로의 호환성을 검증한다."""

from __future__ import annotations

import importlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("source", "registry", "package"),
    [
        ("analysis.financial", "_REGISTERED_CALCS", "analysis"),
        ("analysis.financial.representative", "_REGISTERED_COMPONENTS", "analysis.financial"),
        ("analysis.valuation.analyst", "_REGISTERED_EXPORTS", "analysis"),
        ("macro", "_REGISTERED_AXES", "macro"),
        ("quant", "_REGISTERED_AXES", "quant"),
        ("industry.calcs.sectorTables", "_REGISTERED_SCANNERS", "scan"),
    ],
)
def test_registered_callables_belong_to_owner(source, registry, package):
    from dartlab.core.pluginDiscovery import validateOwnedModule

    targets = getattr(importlib.import_module(f"dartlab.{source}"), registry)
    assert isinstance(targets, frozenset) and targets
    for name, symbol in sorted(targets):
        module = importlib.import_module(validateOwnedModule(name, f"dartlab.{package}"))
        assert callable(getattr(module, symbol)), (name, symbol)


def test_unregistered_pair_is_rejected_before_import(monkeypatch):
    financial = importlib.import_module("dartlab.analysis.financial")
    representative = importlib.import_module("dartlab.analysis.financial.representative")
    analyst = importlib.import_module("dartlab.analysis.valuation.analyst")
    macro = importlib.import_module("dartlab.macro")
    quant = importlib.import_module("dartlab.quant")
    tables = importlib.import_module("dartlab.industry.calcs.sectorTables")

    def blocked(name):
        pytest.fail(f"미등록 모듈을 호출했습니다 {name}")

    for module in (financial, representative, macro, quant, tables):
        monkeypatch.setattr(module, "importlib", SimpleNamespace(import_module=blocked))
    axis = financial._AXIS_REGISTRY["수익구조"]
    calc = replace(axis.calcs[0], fn="unknown")
    result = financial.Analysis()._run(SimpleNamespace(), replace(axis, calcs=(calc,)))
    assert result["calculationErrors"] == {calc.blockKey: "ValueError"}
    assert representative._runComponent(
        object(), "dartlab.analysis.financial.profitability", "calcGrowthTrend", basePeriod=None
    ) == (None, "ValueError")
    assert tables._load("dartlab.scan.financial.profitability", "scanGrowth") is None

    for module, key in ((macro, "cycle"), (quant, "indicators")):
        original = module._AXIS_REGISTRY[key]
        monkeypatch.setitem(module._AXIS_REGISTRY, key, replace(original, fn="unknown"))
    for call in (
        lambda: macro.Macro()("cycle"),
        lambda: macro.Macro().cycle(),
        lambda: quant.Quant()._dispatch("indicators", "005930"),
    ):
        with pytest.raises(ValueError, match="등록되지 않은"):
            call()
    monkeypatch.setitem(analyst._LAZY_MAP, "dcfValuation", ("dartlab.analysis.valuation.dcf", "forecastAll"))
    with monkeypatch.context() as context:
        context.setattr(importlib, "import_module", blocked)
        with pytest.raises(ValueError, match="등록되지 않은"):
            _ = analyst.dcfValuation


def test_wrong_owner_is_blocked_even_for_registered_entry(monkeypatch):
    macro = importlib.import_module("dartlab.macro")
    target = replace(macro._AXIS_REGISTRY["cycle"], module="dartlab.macroFake.cycle")
    monkeypatch.setitem(macro._AXIS_REGISTRY, "cycle", target)
    monkeypatch.setattr(macro, "_REGISTERED_AXES", frozenset({(target.module, target.fn)}))
    with pytest.raises(ValueError, match="범위 밖"):
        macro.Macro()("cycle")


def test_shared_calculations_keep_old_paths_and_results():
    from dartlab.analysis.financial import accountSums
    from dartlab.credit.models import excessBondPremium
    from dartlab.credit.monitoring import creditCycle, crisisDetector
    from dartlab.credit.scoring import metrics
    from dartlab.macro.crisis import creditCycleDetect, detectors
    from dartlab.macro.crisis import excessBondPremium as macroPremium
    from dartlab.macro.cycles import macroCycle
    from dartlab.synth import borrowings, multipleBand

    assert accountSums.sumBorrowingsKorean is metrics.sumBorrowingsKorean is borrowings.sumBorrowingsKorean
    assert metrics.sumBorrowingsKorean(
        {"단기차입금": {"Q": 30}, "장기차입금": {"Q": 60}, "사채": {"Q": 10}, "차입금": {"Q": 99}}, "Q"
    ) == (30, 60, 100)
    assert metrics.sumBorrowingsKorean({"차입금": {"Q": 8}, "사채": {"Q": 2}}, "Q") == (8, 0, 10)
    assert macroCycle.MultipleBand is multipleBand.MultipleBand
    assert macroCycle.calcMultipleBand is multipleBand.calcMultipleBand
    assert macroCycle.calcMultipleBand([0, 1, 2, 3, 4, 200], 2) is None
    assert macroCycle.calcMultipleBand([1, 2, 3, 4, 5], 3).percentile == 50
    for legacy, modern in (
        (creditCycle, creditCycleDetect),
        (excessBondPremium, macroPremium),
        (crisisDetector, detectors),
    ):
        assert set(legacy.__all__) == set(modern.__all__)
        for name in modern.__all__:
            value = getattr(modern, name)
            assert value is getattr(legacy, name)
            assert value.__module__.startswith("dartlab.synth.distress.")
