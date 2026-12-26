"""회사 생성과 목록 조회를 위한 지연 주입 계약."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from dartlab.core.pluginDiscovery import bootstrap

if TYPE_CHECKING:
    import polars as pl

    from dartlab.core.protocols import CompanyProtocol

_factory: Callable[[str], CompanyProtocol] | None = None
_listing: Callable[..., pl.DataFrame] | None = None


def register(factory: Callable[[str], CompanyProtocol], lookup: Callable[..., pl.DataFrame]) -> None:
    """시장별 회사 라우팅과 종목 조회의 구현을 함께 등록한다."""
    global _factory, _listing
    _factory, _listing = factory, lookup


def openCompany(stockCode: str) -> CompanyProtocol:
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
