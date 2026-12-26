"""카탈로그가 조회하는 공개 기능과 소유 패키지 메타데이터의 공급 계약."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from types import ModuleType
from typing import Any

from dartlab.core.pluginDiscovery import bootstrap


@dataclass(frozen=True)
class CapabilitySources:
    """패키지 탐색, 소유자별 모듈 해석, 공개 심볼 열거를 분리한다."""

    packagePaths: Iterable[str]
    ownerModule: Callable[[str, str], ModuleType]
    publicEntries: Callable[[], Iterable[tuple[str, Any]]]


_sources: CapabilitySources | None = None


def register(sources: CapabilitySources) -> None:
    """카탈로그에 공개 기능의 조회 방법을 등록한다."""
    global _sources
    _sources = sources


def getSources() -> CapabilitySources:
    """최초 탐색 시 공개 기능 공급자를 초기화한다."""
    bootstrap(__name__)
    if _sources is None:
        raise RuntimeError("공개 기능 공급자가 등록되지 않았습니다")
    return _sources
