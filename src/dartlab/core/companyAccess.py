"""회사 생성과 목록 조회를 위한 지연 주입 계약."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from dartlab.core.pluginDiscovery import bootstrap

if TYPE_CHECKING:
    from typing import Protocol, Self

    import polars as pl

    from dartlab.core.protocols import CompanyProtocol

    class CompanyInput(Protocol):
        """회사별 분석에 필요한 종목 식별자와 재무 시계열 접근만 요구한다."""

        @property
        def stockCode(self) -> str:
            """국내 종목코드 또는 미국 티커를 반환한다."""
            ...

        def _buildFinanceSeries(self, *, freq: str = "Q", scope: str = "consolidated") -> Any:
            """주기와 연결 범위에 해당하는 재무 시계열을 조회한다."""
            ...

    class CompanySession(CompanyProtocol, CompanyInput, Protocol):
        """공개 팩토리의 분석 입력을 컨텍스트 내부에서도 유지한다."""

        def __enter__(self) -> Self:
            """회사별 캐시를 관리하는 세션에서 같은 회사 객체를 반환한다."""
            ...


_factory: Callable[[str], CompanySession] | None = None
_listing: Callable[..., pl.DataFrame] | None = None


def register(factory: Callable[[str], CompanySession], lookup: Callable[..., pl.DataFrame]) -> None:
    """시장별 회사 라우팅과 종목 조회의 구현을 함께 등록한다."""
    global _factory, _listing
    _factory, _listing = factory, lookup


def openCompany(stockCode: str) -> CompanySession:
    """등록된 공개 팩토리에서 시장에 맞는 회사를 생성한다."""
    bootstrap(__name__)
    if _factory is None:
        raise RuntimeError("회사 생성 구현이 등록되지 않았습니다")
    return _factory(stockCode)


def listing(*args: Any, **kwargs: Any) -> pl.DataFrame:
    """종목 목록과 검색 인자를 공개 조회 규약 그대로 전달한다."""
    bootstrap(__name__)
    if _listing is None:
        raise RuntimeError("목록 조회 구현이 등록되지 않았습니다")
    return _listing(*args, **kwargs)
