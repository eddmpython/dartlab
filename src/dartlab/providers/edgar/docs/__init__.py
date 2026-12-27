"""EDGAR 공시 문서 저장소 엔진.

현재 단계는 저장 규약, 로더 연동, sections horizontal view까지 포함한다.
개별 disclosure 파서는 experiments/055_edgarDocs, 057_edgarSectionMap 결과를 바탕으로 순차 흡수한다.

NOTE: fetchEdgarDocs/downloadListedEdgarDocs(SEC HTML fetch)는 gather/edgar/docs 로 이관 —
lazy ``__getattr__`` re-export(providers↛gather module-level 회피). sections(build)는 providers.
"""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from dartlab.core.pluginDiscovery import compatibilityAttribute
from dartlab.providers.edgar.docs.sections import sections

__all__ = ["fetchEdgarDocs", "downloadListedEdgarDocs", "sections"]

if TYPE_CHECKING:
    from pathlib import Path
    from typing import Protocol

    import polars as pl

    class _FetchEdgarDocs(Protocol):
        def __call__(
            self,
            ticker: str,
            outPath: Path,
            *,
            sinceYear: int = ...,
            maxFilings: int | None = None,
            filingTimeout: int = ...,
            showProgress: bool = True,
            sourceMode: str = "sec_api",
            strictQuality: bool = False,
        ) -> Path: ...

    class _DownloadListedEdgarDocs(Protocol):
        def __call__(
            self,
            *,
            limit: int = 2000,
            sinceYear: int = ...,
            batchSize: int = ...,
            cooldownSeconds: float = ...,
            skipExisting: bool = True,
        ) -> pl.DataFrame: ...

    fetchEdgarDocs: _FetchEdgarDocs
    downloadListedEdgarDocs: _DownloadListedEdgarDocs
else:
    __getattr__ = partial(compatibilityAttribute, __name__, public=__all__)
