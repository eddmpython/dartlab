"""카탈로그 실행과 페이지 재개가 공유하는 공개 엔진 조회 계약."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from dartlab.core.pluginDiscovery import bootstrap

_resolver: Callable[[str], Callable[..., Any] | None] | None = None


def register(resolver: Callable[[str], Callable[..., Any] | None]) -> None:
    """실행과 코드 검증에 동일한 엔진 해석기를 등록한다."""
    global _resolver
    _resolver = resolver


def resolveEngine(owner: str) -> Callable[..., Any] | None:
    """등록된 공개 엔진을 조회한다. 미등록 소유자는 실행하지 않는다."""
    bootstrap(__name__)
    if _resolver is None:
        raise RuntimeError("엔진 해석기가 등록되지 않았습니다")
    return _resolver(owner)


def queryHub(*args: Any, **kwargs: Any) -> Any:
    """공개 DataHub의 query 축을 호출한다."""
    hub = resolveEngine("dataHub")
    if hub is None:
        raise RuntimeError("데이터 조회 엔진이 등록되지 않았습니다")
    return hub("query", *args, **kwargs)
