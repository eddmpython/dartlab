"""Provider Company가 제공하는 응용 기능의 호출 계약.

Provider는 원자료와 회사별 캐시를 관리한다. 엔진 선택과 조합은 composition이
등록한 서비스가 맡는다. 직접 생성한 Company도 같은 계약으로 서비스를 요청한다.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, Literal, Protocol, runtime_checkable

from dartlab.core.pluginDiscovery import bootstrap

if TYPE_CHECKING:
    import polars as pl

    from dartlab.core.companyAccess import CompanyInput


@runtime_checkable
class CompanyServices(Protocol):
    """두 시장의 Company에서 호출 가능한 응용 기능과 입력 범위."""

    def selectResult(self, frame: pl.DataFrame, topic: str, metadata: dict[str, str]) -> Any:
        """필터링된 표에 주제와 회사 정보를 붙인다."""
        ...

    def analysis(self, company: CompanyInput, axis: str | None, sub: str | None, **kwargs: Any) -> Any:
        """재무 분석 목록 또는 지정한 항목을 반환한다."""
        ...

    def credit(
        self,
        company: CompanyInput,
        *,
        axis: str | None,
        detail: bool,
        basePeriod: str | None,
        overrides: dict | None = None,
    ) -> Any:
        """요청한 시점과 가정으로 신용을 평가한다."""
        ...

    def quant(
        self,
        company: CompanyInput,
        market: Literal["KR", "US"],
        axis: Any,
        options: dict[str, Any],
        *,
        overrides: dict | None = None,
    ) -> Any:
        """시장별 옵션을 적용해 주가 지표를 계산한다."""
        ...

    def macro(
        self, company: CompanyInput, axis: Any, target: Any, *, market: Literal["KR", "US"], **kwargs: Any
    ) -> Any:
        """회사의 시장에 맞게 거시 지표를 조회한다."""
        ...

    def reportModel(self, company: CompanyInput, perspective: str, *, basePeriod: str | None) -> dict:
        """보고서에 필요한 자료를 모은다."""
        ...

    def story(self, company: CompanyInput, *, reportType: str | None, **kwargs: Any) -> Any:
        """요청한 형식의 보고서를 생성한다."""
        ...

    def validateStory(self, company: CompanyInput) -> dict:
        """보고서의 가정과 규칙을 검증한다."""
        ...

    def causalWeights(self, company: CompanyInput) -> list[dict]:
        """인과 경로별 가중치를 계산한다."""
        ...

    def valuationImpact(self, company: CompanyInput) -> dict:
        """인과 경로에 따른 가치 변화를 계산한다."""
        ...

    def storyTree(self, company: CompanyInput, *, basePeriod: str | None) -> dict:
        """기준 시점별 시나리오 트리를 생성한다."""
        ...

    def narrativeDiff(self, company: CompanyInput, *, claims: list[str] | None) -> list[dict]:
        """서술 변화가 미치는 영향을 계산한다."""
        ...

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
        """시나리오를 실행하거나 전략을 비교한다."""
        ...

    def industry(self, company: CompanyInput, *, detail: bool) -> dict:
        """회사의 산업 내 위치를 계산한다."""
        ...

    def audit(self, company: CompanyInput) -> Any:
        """회사의 감사 관련 이상 징후를 확인한다."""
        ...

    def rank(self, stockCode: str) -> Any:
        """회사 순위 스냅샷을 조회한다."""
        ...

    def watch(self, company: CompanyInput, *, topic: str | None) -> pl.DataFrame | None:
        """공시 변경 내역을 표로 반환한다."""
        ...

    def ask(self, question: str, *, stockCode: str, **kwargs: Any) -> str | Iterator[Any]:
        """회사에 관한 질문을 전달한다."""
        ...


_services: CompanyServices | None = None


def registerCompanyServices(services: CompanyServices) -> None:
    """구현체를 등록한다. 누락된 기능은 등록 단계에서 차단한다."""
    global _services
    if not isinstance(services, CompanyServices):
        raise TypeError("CompanyServices 계약을 충족하는 구현이 필요합니다.")
    _services = services


def getCompanyServices() -> CompanyServices:
    """최초 응용 기능 호출 시점에만 내장 구현을 초기화한다."""
    if _services is None:
        bootstrap(__name__)
    if _services is None:
        raise RuntimeError("CompanyServices 구현이 등록되지 않았습니다.")
    return _services
