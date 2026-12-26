"""단일 회사 조회에서 소비하는 횡단 데이터 계약. 캐시 수명은 소비자가 소유한다."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from dartlab.core.pluginDiscovery import bootstrap

if TYPE_CHECKING:
    import polars as pl


COMPANY_AXES = frozenset({"governance", "workforce", "capital", "debt"})


class ScanAccess(NamedTuple):
    """시장 그래프, 회사별 축, 시장 구분과 재무 조회에 필요한 데이터만 제공한다."""

    graph: Callable[[], tuple[dict, dict]]
    ego: Callable[[dict, dict, str, int], dict]
    axis: Callable[[str], pl.DataFrame | None]
    markets: Callable[[], dict[str, str]]
    financePath: Callable[[], Path]
    rawFinance: Callable[[Path, list[str], int, set[str]], pl.LazyFrame | None]


_ACCESS: ScanAccess | None = None


def registerScanAccess(access: ScanAccess) -> None:
    """횡단 데이터 공급자를 등록한다.

    Args:
        access: 회사 조회에 사용할 공급자.

    Returns:
        None.

    Example:
        >>> registerScanAccess(access)  # doctest: +SKIP
    """
    global _ACCESS
    _ACCESS = access


def getScanAccess() -> ScanAccess:
    """최초 횡단 조회 시 등록된 공급자를 가져온다.

    Raises:
        RuntimeError: 횡단 데이터 공급자 미등록.

    Example:
        >>> callable(getScanAccess().axis)
        True
    """
    if _ACCESS is None:
        bootstrap(__name__)
    if _ACCESS is None:
        raise RuntimeError("횡단 데이터 공급자 미등록")
    return _ACCESS
