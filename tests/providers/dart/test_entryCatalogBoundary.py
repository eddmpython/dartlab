"""DART Company routing과 L0 DataEntry metadata 경계 회귀."""

from __future__ import annotations

import sys
from types import ModuleType

import pytest

from dartlab.core.registry import DataEntry, registerEntry, resolveAlias, unregisterEntry
from dartlab.providers.dart.checks import _importAndCall
from dartlab.providers.dart.company import _getModuleEntries, _resolveTopic
from dartlab.providers.dart.topicStandard import resolveTopicAlias

pytestmark = [pytest.mark.unit]


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("board", "boardOfDirectors"),
        ("cashflow", "CF"),
        ("tangible", "tangibleAsset"),
        ("relatedParty", "relatedPartyTx"),
    ],
)
def testCompanyAliasesBelongToDartTopicOwner(alias: str, canonical: str) -> None:
    """Company alias는 DART owner에서 해소되고 L0 entry alias와 섞이지 않는다."""
    assert resolveTopicAlias(alias) == canonical
    assert _resolveTopic(alias) == canonical
    assert resolveAlias(alias) == alias


def testCompanyModuleProjectionFiltersGenericRegistry() -> None:
    """Company는 L0 registry 중 실행 가능한 report/disclosure 엔트리만 소비한다."""
    reportEntry = DataEntry(
        name="__company_report_plugin",
        label="report",
        category="report",
        dataType="custom",
        description="report plugin",
        modulePath="plugin.report",
        funcName="loadReport",
    )
    analysisEntry = DataEntry(
        name="__company_analysis_plugin",
        label="analysis",
        category="analysis",
        dataType="custom",
        description="analysis plugin",
        modulePath="plugin.analysis",
        funcName="analyze",
    )
    try:
        registerEntry(reportEntry, source="test:company-report")
        registerEntry(analysisEntry, source="test:company-analysis")
        projected = {entry.name for entry in _getModuleEntries()}

        assert reportEntry.name in projected
        assert analysisEntry.name not in projected
    finally:
        unregisterEntry(reportEntry.name)
        unregisterEntry(analysisEntry.name)


def testRegisteredPluginOwnsOnlyItsFunction(monkeypatch):
    module = ModuleType("testReportPlugin")
    module.load = lambda code, *, year: (code, year)
    monkeypatch.setitem(sys.modules, module.__name__, module)
    entry = DataEntry(
        name="__testReportPlugin",
        label="report",
        category="disclosure",
        dataType="custom",
        description="report plugin",
        modulePath=module.__name__,
        funcName="load",
    )
    registerEntry(entry, source="plugin:testReport")
    try:
        assert _importAndCall(module.__name__, "load", "005930", year=2025) == ("005930", 2025)
        with pytest.raises(ValueError):
            _importAndCall(module.__name__, "other", "005930")
    finally:
        unregisterEntry(entry.name)
    with pytest.raises(ValueError):
        _importAndCall(module.__name__, "load", "005930", year=2025)


@pytest.mark.parametrize(
    ("source", "category", "module"),
    [
        ("runtime", "report", "testReportPlugin"),
        ("plugin:testReport", "analysis", "testReportPlugin"),
        ("plugin:testReport", "report", "dartlab.scan"),
    ],
)
def testUnownedReportDenied(source, category, module):
    entry = DataEntry(
        name="__testReportRefusal",
        label="report",
        category=category,
        dataType="custom",
        description="report plugin",
        modulePath=module,
        funcName="load",
    )
    registerEntry(entry, source=source)
    try:
        with pytest.raises(ValueError):
            _importAndCall(module, "load", "005930")
    finally:
        unregisterEntry(entry.name)
