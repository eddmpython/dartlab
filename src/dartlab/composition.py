"""DartLab built-in 구현체의 lazy composition root.

L0는 Protocol과 registry만 소유한다. 이 모듈이 구체 gather/providers/viz 구현 경로를
소유하고 callback을 주입하므로, core에는 상위 모듈명이나 import가 남지 않는다.
"""

from __future__ import annotations

import importlib
import logging
import threading
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, Any, Literal

from dartlab.core.pluginDiscovery import registerBootstrap, registerExports, validateOwnedModule

if TYPE_CHECKING:
    from typing import TypedDict

    import polars as pl

    from dartlab.core.companyAccess import CompanyInput
    from dartlab.providers.edgar.docs import _DownloadListedEdgarDocs, _FetchEdgarDocs
    from dartlab.providers.edgar.search import _IterHits, _Search

    class _SearchExports(TypedDict):
        search: _Search
        fetchHits: _Search
        iterHits: _IterHits

    class _DocsExports(TypedDict):
        fetchEdgarDocs: _FetchEdgarDocs
        downloadListedEdgarDocs: _DownloadListedEdgarDocs


_CONFIGURED = False
_LOCK = threading.Lock()


def _providerExports():
    import dartlab.providers.dart as dart
    import dartlab.providers.edgar as edgar

    return {"dart": dart, "edgar": edgar}


def _dartExports():
    from dartlab.gather.dart import dart
    from dartlab.providers.dart.build.saver import korColumns

    return {name: getattr(dart, name) for name in ("OpenDart", "OpenDartCompany", "Dart", "DartCompany")} | {
        "korColumns": korColumns
    }


def _edgarExports():
    from dartlab.gather.edgar.edgar import OpenEdgar, OpenEdgarCompany

    return {"OpenEdgar": OpenEdgar, "OpenEdgarCompany": OpenEdgarCompany}


def _edgarSearchExports() -> _SearchExports:
    from dartlab.gather.edgar.search import fetchHits, iterHits, search

    return {"search": search, "fetchHits": fetchHits, "iterHits": iterHits}


def _edgarDocsExports() -> _DocsExports:
    from dartlab.gather.edgar.docs.fetch import downloadListedEdgarDocs, fetchEdgarDocs

    return {"fetchEdgarDocs": fetchEdgarDocs, "downloadListedEdgarDocs": downloadListedEdgarDocs}


def _capabilityBootstrap() -> None:
    import dartlab
    from dartlab.reference.capability.sources import CapabilitySources, register

    def publicEntries():
        """실행 환경에서 조회할 수 있는 공개 심볼만 전달한다."""
        for name in dartlab.__all__:
            try:
                obj = getattr(dartlab, name)
            except (ImportError, AttributeError):
                logging.getLogger(__name__).debug("공개 심볼 조회 실패: %s", name, exc_info=True)
                continue
            if obj is not None:
                yield name, obj

    def ownerModule(owner: str, modulePath: str):
        """선언한 패키지에 속한 메타데이터와 축만 조회한다."""
        if not owner.isidentifier() or modulePath.split(".")[1:2] != [owner]:
            raise ValueError(f"소유자와 모듈이 일치하지 않습니다: {owner}, {modulePath}")
        return importlib.import_module(validateOwnedModule(modulePath, "dartlab"))

    register(CapabilitySources(dartlab.__path__, ownerModule, publicEntries))


def _engineAccessBootstrap() -> None:
    import dartlab
    from dartlab.dataHub.engineAccess import register

    def resolve(owner: str):
        """공개 계약 엔진의 현재 호출체를 반환한다."""
        if owner not in dartlab._CONTRACT_ENGINES:
            return None
        engine = getattr(dartlab, owner, None)
        return engine if callable(engine) else None

    register(resolve)


def _companyAccessBootstrap() -> None:
    import dartlab
    from dartlab.core.companyAccess import register

    def resolve(name: Literal["Company", "listing"]) -> Callable[..., Any]:
        """호출 시점에 공개 진입점을 해석해 지연 로딩과 등록 이후의 교체를 보존한다."""
        target = getattr(dartlab, name)
        if not callable(target):
            raise TypeError(f"호출할 수 없는 회사 진입점: {name}")
        return target

    register(lambda code: resolve("Company")(code), lambda *args, **kwargs: resolve("listing")(*args, **kwargs))


def _moduleBootstrap(*moduleNames: str) -> Callable[[], None]:
    """모듈 import 자체가 core registry 등록을 수행하는 callback을 만든다."""

    def load() -> None:
        """선언된 구현 모듈을 순서대로 불러 registry 등록 부작용을 실행한다."""
        for moduleName in moduleNames:
            importlib.import_module(validateOwnedModule(moduleName, "dartlab"))

    return load


def _storyChartsBootstrap() -> None:
    from dartlab.story.charts import StoryCharts, registerStoryCharts
    from dartlab.viz import renderAscii
    from dartlab.viz.generators import (
        specGrowthYoyBar,
        specLeverageTrend,
        specMarginTrend,
        specPeerRadar,
        specRevenueScenarioBand,
        specSensitivityHeatmap,
    )

    def saveSvg(spec: dict, path: str) -> bool:
        """보고서용 차트를 SVG로 저장하고 저장 성공 여부를 돌려준다."""
        from dartlab.viz.spec import VizSpec

        return VizSpec.fromDict(spec).toImage(path)

    registerStoryCharts(
        StoryCharts(
            leverageTrend=specLeverageTrend,
            peerRadar=specPeerRadar,
            marginTrend=specMarginTrend,
            growthYoyBar=specGrowthYoyBar,
            revenueScenarioBand=specRevenueScenarioBand,
            sensitivityHeatmap=specSensitivityHeatmap,
            saveSvg=saveSvg,
            renderAscii=renderAscii,
        )
    )


def _recipeAccessBootstrap() -> None:
    from dartlab.ai.recipes import computeScorecard, detectDrift, loadRuns
    from dartlab.skills.recipeAccess import RecipeAccess, registerRecipeAccess

    def validate(skillId: str, **options):
        """검증 요청이 있을 때만 레시피 실행 도구를 초기화한다."""
        from dartlab.ai.tools.validateRecipe import validateRecipe

        return validateRecipe(skillId, **options)

    registerRecipeAccess(
        RecipeAccess(loadRuns=loadRuns, computeScorecard=computeScorecard, detectDrift=detectDrift, validate=validate)
    )


class _CompanyServices:
    """Provider의 자료로 응용 엔진을 실행한다. 각 엔진은 요청 시점에만 불러온다."""

    def selectResult(self, frame: pl.DataFrame, topic: str, metadata: dict[str, str]) -> Any:
        """표에 분석과 차트 기능을 연결한다."""
        from dartlab.frame.select import SelectResult

        return SelectResult(frame, topic, metadata)

    def analysis(self, company: CompanyInput, axis: str | None, sub: str | None, **kwargs: Any) -> Any:
        """무인자 목록 조회와 회사에 대한 단일 분석을 구분한다."""
        from dartlab.analysis.financial import Analysis

        engine = Analysis()
        if axis is None:
            return engine()
        if sub is not None:
            return engine(axis, sub, company=company, **kwargs)
        return engine(axis, company=company, **kwargs)

    def credit(
        self,
        company: CompanyInput,
        *,
        axis: str | None,
        detail: bool,
        basePeriod: str | None,
        overrides: dict | None = None,
    ) -> Any:
        """신용 평가에 허용된 가정만 넘긴다."""
        from dartlab.credit import creditCompany

        options = {}
        if overrides:
            from dartlab.synth.overrides import validateOverrides

            clean = validateOverrides(overrides, engine="credit")
            if clean:
                options["overrides"] = clean
        return creditCompany(company, axis=axis, detail=detail, basePeriod=basePeriod, **options)

    def quant(
        self,
        company: CompanyInput,
        market: Literal["KR", "US"],
        axis: Any,
        options: dict[str, Any],
        *,
        overrides: dict | None = None,
    ) -> Any:
        """국내 지표에는 검증한 가정을 기록하고 미국 지표에는 기존 옵션을 전달한다."""
        from dartlab.quant import Quant

        engine = Quant()
        if market == "US":
            return engine() if axis is None else engine(axis, company.stockCode, **options)

        from dartlab.synth.overrides import buildAssumptions, validateOverrides

        clean = validateOverrides(overrides, engine="quant")
        if axis is None:
            return engine()
        merged = {**clean, **options}
        result = engine(axis, company.stockCode, **merged)
        if isinstance(result, dict):
            enriched = {
                **result,
                **{
                    key: value for key, value in merged.items() if key in ("window", "threshold", "period", "benchmark")
                },
            }
            assumptions = buildAssumptions(enriched, engine="quant", overrides=clean)
            if assumptions:
                result.setdefault("assumptions", assumptions)
        return result

    def macro(
        self, company: CompanyInput, axis: Any, target: Any, *, market: Literal["KR", "US"], **kwargs: Any
    ) -> Any:
        """회사의 시장을 유지해 거시 지표를 조회한다."""
        from dartlab.macro import Macro

        return Macro()(axis, target, market=market, company=company, **kwargs)

    def reportModel(self, company: CompanyInput, perspective: str, *, basePeriod: str | None) -> dict:
        """선택한 분석 관점으로 보고서 자료를 조립한다."""
        from dartlab.story.report import buildReportModel

        return buildReportModel(company, perspective, basePeriod=basePeriod)

    def story(self, company: CompanyInput, *, reportType: str | None, **kwargs: Any) -> Any:
        """보고서 형식 인자를 검증한 후 유형별 생성기를 호출한다."""
        from dartlab.story.registry import buildStory

        if reportType is not None:
            if kwargs.get("type") is not None and kwargs["type"] != reportType:
                raise ValueError("story(type=...)와 story(reportType=...)는 같은 값이어야 합니다.")
            kwargs["type"] = reportType
        return buildStory(company, **kwargs)

    def validateStory(self, company: CompanyInput) -> dict:
        """세 가지 검증을 실행하고 규칙에서 보고한 경고 수준을 반영한다."""
        from dartlab.analysis.financial.storyValidation import (
            calcPlausibilityBand,
            calcStoryPrecedents,
            calcValuationSins,
        )

        precedents = calcStoryPrecedents(company)
        plausibility = calcPlausibilityBand(company)
        rules = calcValuationSins(company)
        severity = rules.get("severity") if rules else None
        return {
            "precedents": precedents,
            "plausibility": plausibility,
            "rules": rules,
            "overall": severity if severity in ("warn", "critical") else "info",
        }

    def causalWeights(self, company: CompanyInput) -> list[dict]:
        """서술 근거에서 인과 경로별 가중치를 구한다."""
        from dartlab.story.narrative import buildCausalWeights

        return buildCausalWeights(company, {})

    def valuationImpact(self, company: CompanyInput) -> dict:
        """같은 인과 경로의 가중치를 가치 변화로 환산한다."""
        from dartlab.story.narrative import buildValuationImpact

        return buildValuationImpact(self.causalWeights(company))

    def storyTree(self, company: CompanyInput, *, basePeriod: str | None) -> dict:
        """주어진 기준 시점의 시나리오 트리를 생성한다."""
        from dartlab.story.storyTree import buildStoryTree

        return buildStoryTree(company, basePeriod=basePeriod)

    def narrativeDiff(self, company: CompanyInput, *, claims: list[str] | None) -> list[dict]:
        """회사 서술에서 지정한 주장의 변화를 측정한다."""
        from dartlab.story.narrativeDiff import computeImpact

        return computeImpact(company, claims=claims)

    def simulate(
        self,
        company: CompanyInput,
        axis: str,
        *,
        scenario: str | dict | None,
        horizon: int,
        asOf: str | None,
        overrides: dict | None,
    ) -> Any:
        """전략 비교를 분기하고 단일 시나리오는 가정을 검증한 후 엔진 결과를 모은다."""
        if axis == "strategies":
            from dartlab.simulate.strategies import compareStrategies

            return compareStrategies(company, horizon=horizon, asOf=asOf, scenario=scenario, overrides=overrides)
        if axis != "scenario":
            raise ValueError(f"알 수 없는 simulate 축: {axis!r}; 유효값: scenario, strategies")

        from dartlab.simulate.assumptions import resolveDriverOverrides, resolveScenarioPaths
        from dartlab.simulate.run import runScenario
        from dartlab.story.lensProducts import collectLensProducts

        scenarioPaths = resolveScenarioPaths(scenario, horizon)
        driverOverrides = dict(resolveDriverOverrides(overrides))
        lensBundle = collectLensProducts(company, engines=("analysis", "credit", "quant", "macro"), basePeriod=asOf)
        return runScenario(
            company,
            scenario=scenarioPaths,
            horizon=horizon,
            asOf=asOf,
            lensBundle=lensBundle,
            overrides=driverOverrides or None,
        )

    def industry(self, company: CompanyInput, *, detail: bool) -> dict:
        """요청한 범위만 산업 지표로 조립한다."""
        from dartlab.industry.calcs.companyCalcs import companyIndustryResult

        return companyIndustryResult(company, detail=detail)

    def audit(self, company: CompanyInput) -> Any:
        """감사 이상 징후를 분석한다."""
        from dartlab.analysis.financial.insight.pipeline import analyzeAudit

        return analyzeAudit(company)

    def rank(self, stockCode: str) -> Any:
        """기존 스냅샷에 기록된 순위를 반환한다."""
        from dartlab.scan.screen.rank import getRank

        return getRank(stockCode)

    def watch(self, company: CompanyInput, *, topic: str | None) -> pl.DataFrame | None:
        """공시 변경이 감지되면 결과를 표로 변환한다."""
        from dartlab.scan.watch.scanner import scanCompany

        result = scanCompany(company, topic=topic)
        return None if result is None else result.toDataframe()

    def ask(self, question: str, *, stockCode: str, **kwargs: Any) -> str | Iterator[Any]:
        """지정한 종목을 질문의 대상으로 전달한다."""
        from dartlab.ai.kernel import ask

        return ask(question, stockCode=stockCode, **kwargs)


def _companyServicesBootstrap() -> None:
    from dartlab.core.companyServices import registerCompanyServices

    registerCompanyServices(_CompanyServices())


def _pluginsBootstrap() -> None:
    from dartlab.plugins import discover

    discover()


def _financeAccessorBootstrap() -> None:
    from dartlab.core.di import setFinanceAccessor
    from dartlab.gather.accessors import DefaultFinanceAccessor

    setFinanceAccessor(DefaultFinanceAccessor())


def _quantAccessorBootstrap() -> None:
    from dartlab.core.di import setQuantAccessor
    from dartlab.gather.accessors import DefaultQuantAccessor

    setQuantAccessor(DefaultQuantAccessor())


def _industryAccessorBootstrap() -> None:
    from dartlab.core.di import setIndustryAccessor
    from dartlab.gather.accessors import DefaultIndustryAccessor

    setIndustryAccessor(DefaultIndustryAccessor())


def _macroProviderBootstrap() -> None:
    from dartlab.core.di import setMacroProvider
    from dartlab.gather.macroProvider import DefaultMacroProvider

    setMacroProvider(DefaultMacroProvider())


def _scanAccessBootstrap() -> None:
    """회사 조회에서 요청한 횡단 데이터의 공급자를 연결한다."""
    from dartlab.core.scanAccess import registerScanAccess
    from dartlab.scan.companyData import COMPANY_DATA

    registerScanAccess(COMPANY_DATA)


def _narrativeAccessBootstrap() -> None:
    """뉴스의 주제 집계와 기간 점수를 각각 요청할 때 로드한다."""
    from dartlab.core.narrativeAccess import NarrativeAccess, registerNarrativeAccess

    def pulse(*args, **kwargs):
        """주제별 빈도와 감성을 집계한다.

        Args:
            *args: 시작일, 종료일과 시장.
            **kwargs: 관측일과 감성 모델.

        Returns:
            날짜별 주제 집계 표.

        Example:
            >>> pulse("2025-01-01", "2025-01-31", "KR")  # doctest: +SKIP
        """
        from dartlab.quant.text.narrativePulse import buildNarrativePulse

        return buildNarrativePulse(*args, **kwargs)

    def score(*args, **kwargs):
        """시장별 뉴스 점수와 주요 주제를 계산한다.

        Args:
            *args: 시장과 기준일.
            **kwargs: 조회 기간과 감성 모델.

        Returns:
            점수, 근거와 주요 주제의 매핑.

        Example:
            >>> score(market="KR", lookbackDays=30)  # doctest: +SKIP
        """
        from dartlab.macro.narrative.narrative import analyzeNarrative

        return analyzeNarrative(*args, **kwargs)

    registerNarrativeAccess(NarrativeAccess(pulse=pulse, score=score))


_MODULE_BOOTSTRAPS: dict[str, tuple[str, ...]] = {
    "dartlab.core.credentials": ("dartlab.gather.dart.keys",),
    "dartlab.core.dartBuild": ("dartlab.providers.dart.build",),
    "dartlab.core.dartClient": ("dartlab.gather.dart.client",),
    "dartlab.core.disclosureFetcher": ("dartlab.providers.dart.company",),
    "dartlab.core.edgarBuild": ("dartlab.providers.edgar.buildSeam",),
    "dartlab.core.edgarClient": ("dartlab.gather.edgar.client",),
    "dartlab.core.gatherProvider": ("dartlab.gather.entry",),
    "dartlab.core.htmlRenderer": ("dartlab.viz.display.htmlRenderer",),
    "dartlab.core.insiderRawProvider": ("dartlab.providers.dart.ops.insiderTrades",),
    "dartlab.core.listingResolver": ("dartlab.gather.krx.listing",),
    "dartlab.core.loaders": (
        "dartlab.providers.edgar.docs.loader",
        "dartlab.providers.edgar.bulk",
    ),
    "dartlab.core.panelTableAccessor": ("dartlab.providers.dart.parse.panelExportGrid",),
    "dartlab.core.render": ("dartlab.viz",),
}

_FACTORY_BOOTSTRAPS: dict[str, Callable[[], None]] = {
    "dartlab.story.charts": _storyChartsBootstrap,
    "dartlab.skills.recipeAccess": _recipeAccessBootstrap,
    "dartlab.core.companyServices": _companyServicesBootstrap,
    "dartlab.plugins": _pluginsBootstrap,
    "dartlab.core.di:finance": _financeAccessorBootstrap,
    "dartlab.core.companyAccess": _companyAccessBootstrap,
    "dartlab.reference.capability.sources": _capabilityBootstrap,
    "dartlab.dataHub.engineAccess": _engineAccessBootstrap,
    "dartlab.core.di:quant": _quantAccessorBootstrap,
    "dartlab.core.di:industry": _industryAccessorBootstrap,
    "dartlab.core.di:macro": _macroProviderBootstrap,
    "dartlab.core.scanAccess": _scanAccessBootstrap,
    "dartlab.core.narrativeAccess": _narrativeAccessBootstrap,
}


def configureBuiltins() -> None:
    """내장 구현의 lazy callback을 L0 registry key에 한 번 등록한다."""
    global _CONFIGURED
    with _LOCK:
        if _CONFIGURED:
            return
        registerExports("dartlab.providers", _providerExports)
        registerExports("dartlab.providers.dart.openapi", _dartExports)
        registerExports("dartlab.providers.edgar.openapi", _edgarExports)
        registerExports("dartlab.providers.edgar.search", _edgarSearchExports)
        registerExports("dartlab.providers.edgar.docs", _edgarDocsExports)
        for registryKey, moduleNames in _MODULE_BOOTSTRAPS.items():
            registerBootstrap(registryKey, _moduleBootstrap(*moduleNames))
        for registryKey, callback in _FACTORY_BOOTSTRAPS.items():
            registerBootstrap(registryKey, callback)
        _CONFIGURED = True


__all__ = ["configureBuiltins"]
