"""EDGAR 공시 문서 저장소 엔진.

현재 단계는 저장 규약, 로더 연동, sections horizontal view까지 포함한다.
개별 disclosure 파서는 experiments/055_edgarDocs, 057_edgarSectionMap 결과를 바탕으로 순차 흡수한다.

NOTE: fetchEdgarDocs/downloadListedEdgarDocs(SEC HTML fetch)는 gather/edgar/docs 로 이관 —
lazy ``__getattr__`` re-export(providers↛gather module-level 회피). sections(build)는 providers.
"""

from __future__ import annotations

from dartlab.core.pluginDiscovery import compatibilityAttribute
from dartlab.providers.edgar.docs.sections import sections

__all__ = ["fetchEdgarDocs", "downloadListedEdgarDocs", "sections"]


def __getattr__(name: str):
    """기존 공개 이름의 구현을 첫 접근 시 조회한다."""
    return compatibilityAttribute(__name__, name, __all__)
