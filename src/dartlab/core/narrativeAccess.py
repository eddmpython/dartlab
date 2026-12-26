"""뉴스 수집 진입점의 두 분석 요청 계약. 구성 단계에서 대상별 구현을 주입한다."""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, NamedTuple

from dartlab.core.pluginDiscovery import bootstrap

if TYPE_CHECKING:
    import polars as pl


class NarrativeAccess(NamedTuple):
    """주제별 집계와 기간 점수만 노출한다. 원본 기사 조회는 수집 계층이 담당한다."""

    pulse: Callable[..., pl.DataFrame]
    score: Callable[..., dict]


_ACCESS: NarrativeAccess | None = None


def registerNarrativeAccess(access: NarrativeAccess) -> None:
    """내러티브 분석 함수를 등록한다.

    Args:
        access: 주제 집계와 점수 산출 함수.

    Returns:
        None.

    Example:
        >>> registerNarrativeAccess(access)  # doctest: +SKIP
    """
    global _ACCESS
    _ACCESS = access


def getNarrativeAccess() -> NarrativeAccess:
    """분석 요청 시에만 등록된 함수 쌍을 조회한다.

    Raises:
        RuntimeError: 분석 공급자 미등록.

    Example:
        >>> callable(getNarrativeAccess().pulse)
        True
    """
    if _ACCESS is None:
        bootstrap(__name__)
    if _ACCESS is None:
        raise RuntimeError("내러티브 분석 공급자 미등록")
    return _ACCESS
