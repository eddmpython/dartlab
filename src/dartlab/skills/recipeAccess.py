"""운영자 CLI에서 요청할 수 있는 실행 이력 조회와 검증 기능."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from dartlab.core.pluginDiscovery import bootstrap

if TYPE_CHECKING:
    import polars as pl


@dataclass(frozen=True, slots=True)
class RecipeAccess:
    """검증 서비스는 실행 이력과 결과를 제공한다. 승격 권한은 CLI에 남는다."""

    loadRuns: Callable[[str], pl.DataFrame]
    computeScorecard: Callable[..., Any]
    detectDrift: Callable[[str, pl.DataFrame], Any]
    validate: Callable[..., Any]


_access: RecipeAccess | None = None


def registerRecipeAccess(access: RecipeAccess) -> None:
    """레시피 실행 이력과 검증 서비스의 구현을 등록한다."""
    global _access
    _access = access


def getRecipeAccess() -> RecipeAccess:
    """패키지 호출과 스크립트 직접 실행이 같은 구현을 사용하도록 한다."""
    if _access is None:
        bootstrap(__name__)
    if _access is None:
        raise RuntimeError("레시피 검증 구현이 등록되지 않았습니다.")
    return _access
