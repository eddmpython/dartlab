"""구성 루트가 등록한 지연 공급자의 초기화와 소유권을 실제 공개 경로로 검증한다."""

from __future__ import annotations

import logging
import math
from types import SimpleNamespace

import polars as pl
import pytest

import dartlab
from dartlab import composition
from dartlab.core import companyServices, dartClient, di, listingResolver, narrativeAccess, pluginDiscovery, scanAccess

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def isolatedRegistry(monkeypatch):
    """기존 세션의 callback과 초기화 상태를 지우거나 새 등록을 남기지 않는다."""
    monkeypatch.setattr(pluginDiscovery, "_BOOTSTRAPS", {})
    monkeypatch.setattr(pluginDiscovery, "_COMPLETED", set())
    monkeypatch.setattr(pluginDiscovery, "_IN_PROGRESS", {})
    monkeypatch.setattr(pluginDiscovery, "_exports", {})
    monkeypatch.setattr(composition, "_CONFIGURED", False)


def test_builtins_resolve_company_once_and_reject_incomplete_replacement(monkeypatch):
    monkeypatch.setattr(companyServices, "_services", None)
    with pytest.raises(RuntimeError, match="CompanyServices"):
        companyServices.getCompanyServices()

    composition.configureBuiltins()
    assert companyServices._services is None
    services = companyServices.getCompanyServices()
    composition.configureBuiltins()
    assert companyServices.getCompanyServices() is services

    frame = pl.DataFrame({"2024": [150]})
    result = services.selectResult(frame, "매출", {"currency": "KRW"})
    assert result.df.equals(frame)
    assert (result.topic, result.meta) == ("매출", {"currency": "KRW"})
    with pytest.raises(TypeError, match="CompanyServices"):
        companyServices.registerCompanyServices(object())
    assert companyServices.getCompanyServices() is services


def test_public_entries_filter_empty_slots_and_verify_owner(monkeypatch):
    from dartlab.reference.capability import sources

    monkeypatch.setattr(sources, "_sources", None)
    composition.configureBuiltins()
    source = sources.getSources()
    monkeypatch.setattr(dartlab, "__all__", ["testMissingSlot", "testEmptySlot", "testEntry"])
    monkeypatch.setattr(dartlab, "testEmptySlot", None, raising=False)
    monkeypatch.setattr(dartlab, "testEntry", math.sqrt, raising=False)
    assert list(source.publicEntries()) == [("testEntry", math.sqrt)]
    assert source.ownerModule("core", "dartlab.core.di") is di
    with pytest.raises(ValueError):
        source.ownerModule("story", "dartlab.core.di")
    with pytest.raises(ValueError):
        source.ownerModule("core", "external.core.di")


@pytest.mark.parametrize("success", [True, False])
def test_story_charts_delegate_svg_output_and_propagate_status(monkeypatch, success):
    from dartlab.story import charts
    from dartlab.viz.spec import VizSpec

    monkeypatch.setattr(charts, "_charts", None)
    composition.configureBuiltins()
    received = []

    def fromDict(spec):
        received.append(spec)
        return SimpleNamespace(toImage=lambda path: received.append(path) or success)

    monkeypatch.setattr(VizSpec, "fromDict", staticmethod(fromDict))
    spec = {"title": "성장률"}
    assert charts.getStoryCharts().saveSvg(spec, "growth.svg") is success
    assert received == [spec, "growth.svg"]


def test_exports_preserve_ownership_on_reset_and_replacement():
    loads = []

    def load():
        loads.append("legacy")
        return {"read": len(loads), "private": object()}

    pluginDiscovery.registerExports("old", load)
    pluginDiscovery.registerExports("other", lambda: {"read": "other"})
    with pytest.raises(AttributeError):
        pluginDiscovery.compatibilityAttribute("old", "private", ["read"])
    assert loads == []
    assert pluginDiscovery.compatibilityAttribute("old", "read", ["read"]) == 1
    assert pluginDiscovery.compatibilityAttribute("old", "read", ["read"]) == 1
    assert pluginDiscovery.compatibilityAttribute("other", "read", ["read"]) == "other"
    pluginDiscovery.resetBootstrapState("old")
    assert pluginDiscovery.compatibilityAttribute("old", "read", ["read"]) == 2
    pluginDiscovery.registerExports("old", lambda: {"read": "replacement"})
    assert pluginDiscovery.compatibilityAttribute("old", "read", ["read"]) == "replacement"
    assert pluginDiscovery.compatibilityAttribute("other", "read", ["read"]) == "other"


def test_active_owner_cannot_be_reset_or_replaced():
    calls = []

    def boot():
        calls.append("active")
        assert not pluginDiscovery.bootstrap("active")
        with pytest.raises(RuntimeError):
            pluginDiscovery.resetBootstrapState("active")
        with pytest.raises(RuntimeError):
            pluginDiscovery.resetBootstrapState()
        with pytest.raises(RuntimeError):
            pluginDiscovery.registerBootstrap("active", lambda: None)

    pluginDiscovery.registerBootstrap("active", boot)
    assert pluginDiscovery.bootstrap("active")
    assert pluginDiscovery.bootstrap("active")
    pluginDiscovery.resetBootstrapState()
    assert pluginDiscovery.bootstrap("active")
    assert calls == ["active", "active"]


def test_caller_owned_import_preserves_identity_and_excludes_internal_modules():
    loader = pluginDiscovery.importCallerModule
    assert pluginDiscovery.callerOwnedDynamicImport(loader) is loader
    assert loader("math") is math
    for path in ("dartlab", "dartlab.core.di", ".math", "os..path"):
        with pytest.raises(ValueError):
            loader(path)


def test_collection_routes_preserve_arguments_and_provider_replacement(monkeypatch):
    monkeypatch.setattr(dartClient, "_PROVIDER", None)
    with pytest.raises(RuntimeError, match="DartFetchProvider"):
        dartClient.collectorStats()
    calls = []

    def call(module, function, *args, **kwargs):
        calls.append((module, function, args, kwargs))
        return len(calls)

    dartClient.registerDartFetchProvider(SimpleNamespace(call=call))
    assert dartClient.dartCollector("a", timeout=2) == 1
    assert dartClient.allFilingsMetaSuffix() == 2
    assert dartClient.collectorStats(year=2024) == 3
    assert calls == [
        ("dart", "Dart", ("a",), {"timeout": 2}),
        ("allFilingsCollector", "metaSuffix", (), {}),
        ("allFilingsCollector", "stats", (), {"year": 2024}),
    ]
    dartClient.registerDartFetchProvider(SimpleNamespace(call=lambda *args: "new"))
    assert dartClient.collectorStats() == "new"


def test_catalog_is_lazy_and_resets_after_failure(monkeypatch, caplog):
    monkeypatch.setattr(di, "_capabilityCatalogProvider", None)
    empty = di.getCapabilityCatalog()
    empty["old"] = 1
    assert di.getCapabilityCatalog() == {}

    calls = []

    def broken():
        calls.append("request")
        raise ValueError("invalid catalog")

    di.setCapabilityCatalogProvider(broken)
    assert not calls
    with caplog.at_level(logging.WARNING, logger=di.__name__):
        assert di.getCapabilityCatalog() == {}
    assert calls == ["request"]
    assert "invalid catalog" in caplog.text
    di.setCapabilityCatalogProvider(lambda: {"story": 1})
    assert di.getCapabilityCatalog() == {"story": 1}
    di.setCapabilityCatalogProvider(None)
    assert di.getCapabilityCatalog() == {}


def test_required_listing_distinguishes_missing_provider_from_unknown_code(monkeypatch):
    monkeypatch.setattr(listingResolver, "_RESOLVER", None)
    with pytest.raises(ImportError, match="ListingResolver"):
        listingResolver.requireListingResolver()
    assert listingResolver.kindClassification("000001") == (None, None)

    table = pl.DataFrame({"종목코드": ["000001", "000002"], "업종": ["은행", "제조"], "주요제품": [None, "소재"]})
    provider = SimpleNamespace(kindList=lambda: table)
    listingResolver.registerListingResolver(provider)
    assert listingResolver.requireListingResolver() is provider
    assert listingResolver.kindClassification("000001") == ("은행", "")
    assert listingResolver.kindClassification("000002") == ("제조", "소재")
    assert listingResolver.kindClassification("000003") == (None, None)


def test_explicit_scan_and_narrative_providers_keep_separate_ownership(monkeypatch):
    monkeypatch.setattr(narrativeAccess, "_ACCESS", None)
    monkeypatch.setattr(scanAccess, "_ACCESS", None)
    with pytest.raises(RuntimeError):
        narrativeAccess.getNarrativeAccess()
    with pytest.raises(RuntimeError):
        scanAccess.getScanAccess()

    def unexpected(*args, **kwargs):
        pytest.fail("등록된 공급자 외의 모듈을 호출했습니다")

    scan = scanAccess.ScanAccess(unexpected, unexpected, unexpected, lambda: {"000001": "KR"}, unexpected, unexpected)
    scanAccess.registerScanAccess(scan)
    narrative = narrativeAccess.NarrativeAccess(unexpected, lambda *, market: {"market": market})
    narrativeAccess.registerNarrativeAccess(narrative)
    composition.configureBuiltins()
    assert narrativeAccess.getNarrativeAccess().score(market="KR") == {"market": "KR"}
    assert scanAccess.getScanAccess().markets() == {"000001": "KR"}
    replacement = narrativeAccess.NarrativeAccess(unexpected, lambda: {"score": 2})
    narrativeAccess.registerNarrativeAccess(replacement)
    assert narrativeAccess.getNarrativeAccess() is replacement
    assert scanAccess.getScanAccess() is scan
