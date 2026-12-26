"""EDGAR search — SEC Full-Text Search wrapper.

Implementation status
---------------------
- 구현 상태: **구현 완료 (v1, thin wrapper)**
- 대응 dart 모듈: ``providers/dart/search/`` (5 파일 / 4266 줄) — ngram + BM25
  자체 인덱스 빌드 + searchScope.
- SEC EDGAR 측 본질:
  - SEC 가 **EDGAR Full-Text Search API** 공식 제공 (``https://efts.sec.gov/
    LATEST/search-index``). dart 측처럼 자체 인덱스 빌드 불필요.
  - thin wrapper — SEC API 호출 + 응답 dataframe 정규화. dart 와 LOC 평형 X.

공개 surface
------------
- ``search(query, ...)`` — 단발 검색 (limit ≤ pageSize 결과 반환).
- ``fetchHits(query, ...)`` — fetch-prefix alias (룰 8 limit + 룰 10 iter pair).
- ``iterHits(query, ..., pageSize, maxPages)`` — streaming page generator.

NOTE: SEC efts.sec.gov fetch 본체는 gather/edgar/search 로 이관(수집 일원화) —
본 패키지는 lazy ``__getattr__`` re-export shim(providers↛gather module-level 회피).
공개명 ``dartlab.providers.edgar.search.{search,fetchHits,iterHits}`` 보존.
"""

from __future__ import annotations

from dartlab.core.pluginDiscovery import compatibilityAttribute

__all__ = ["search", "fetchHits", "iterHits"]


def __getattr__(name: str):
    """기존 공개 이름의 구현을 첫 접근 시 조회한다."""
    return compatibilityAttribute(__name__, name, __all__)
