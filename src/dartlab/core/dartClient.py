"""DART OpenAPI fetch seam — DI Protocol (정공법 B).

gather 가 모든 DART network fetch 를 전담(ETL Extract). providers 의 build/read
코드가 client·키가 필요하면 본 core seam 으로 접근 — providers↛gather 단방향 유지.
``gather/dart/client.py`` 의 ``DartFetchProvider`` 구현이 import 시점에 register.

``DartApiError`` 는 pure infra 예외라 core 에 정의(공유 식별자) — gather 가 raise,
providers 가 except 한다. 본 모듈의 ``DartClient`` 는 *factory 함수* — 소비자
호출부(``DartClient(...)``)는 그대로 두고 import 경로만 본 모듈로 교체하면 된다.

CredentialProvider/LoaderProvider/DisclosureFetcher 와 동일 패턴.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

from dartlab.core.pluginDiscovery import bootstrap

# 호환 경로는 수집 계층을 직접 참조할 수 없다. 공개 호출 규약만 선언하고
# 실제 클래스의 생성자와 메서드는 test_lazyExports에서 대조한다.
if TYPE_CHECKING:
    from datetime import date, datetime
    from pathlib import Path
    from typing import Literal

    import polars as pl

    class Dart:
        """OpenDART 공시와 재무제표를 조회하는 클라이언트의 호출 규약이다."""

        def __init__(self, keys: str | list[str] | None = None) -> None: ...
        def filings(
            self,
            corp: str | None = None,
            start: str | datetime | date | None = None,
            end: str | datetime | date | None = None,
            *,
            type: str | None = None,
            final: bool = False,
            market: Literal["Y", "K", "N", "E"] | None = None,
        ) -> pl.DataFrame:
            """기간과 공시 유형, 시장에 해당하는 공시 목록을 조회한다."""
            ...

        def company(self, corp: str) -> dict[str, str]:
            """기업명이나 코드로 기업 개황을 조회한다."""
            ...

        def search(self, query: str, listed: bool = False, *, limit: int | None = None) -> pl.DataFrame:
            """기업을 검색하며 상장 여부와 결과 수를 제한할 수 있다."""
            ...

        def corpCode(self, query: str) -> str | None:
            """검색어에 대응하는 DART 고유번호를 반환한다."""
            ...

        def corpCodes(self, refresh: bool = False) -> pl.DataFrame:
            """전체 법인 고유번호 목록을 조회하거나 갱신한다."""
            ...

        def finstate(
            self,
            corp: str,
            start: str | int | None = None,
            *,
            end: int | None = None,
            q: int | None = None,
            consolidated: bool = True,
            full: bool = False,
        ) -> pl.DataFrame:
            """기업의 보고 기간과 연결 여부에 따른 재무계정을 조회한다."""
            ...

        def finstateMulti(
            self, corps: list[str], year: str | int | None = None, *, q: int | None = None
        ) -> pl.DataFrame:
            """여러 기업의 같은 보고 기간에 대한 주요 계정을 조회한다."""
            ...

        def xbrlTaxonomy(self, category: str = "BS1") -> pl.DataFrame:
            """재무제표 분류에 해당하는 XBRL 표준 계정 목록을 조회한다."""
            ...

        def report(
            self,
            corp: str,
            reportType: str,
            start: str | int | None = None,
            *,
            end: int | None = None,
            q: int | None = None,
        ) -> pl.DataFrame:
            """기업과 보고 항목을 지정해 정기보고서의 주요 정보를 조회한다."""
            ...

        def majorShareholders(self, corp: str) -> pl.DataFrame:
            """기업의 대량보유 보고 내역을 조회한다."""
            ...

        def executiveShares(self, corp: str) -> pl.DataFrame:
            """임원과 주요 주주의 소유 증권 보고 내역을 조회한다."""
            ...

        def document(self, rceptNo: str, savePath: str | Path | None = None) -> Path:
            """접수번호에 해당하는 공시 원문을 저장하고 파일 경로를 반환한다."""
            ...

        def documentText(self, rceptNo: str) -> str:
            """접수번호에 해당하는 공시 원문에서 본문을 추출한다."""
            ...

        @staticmethod
        def filingTypes() -> dict[str, str]:
            """공시 유형 코드와 각 코드의 의미를 반환한다."""
            ...

        @staticmethod
        def markets() -> dict[str, str]:
            """시장 구분 코드와 시장명을 반환한다."""
            ...

        @staticmethod
        def reportTypes() -> list[str]:
            """조회할 수 있는 보고 항목 목록을 반환한다."""
            ...

        def __call__(self, corp: str) -> DartCompany: ...

    class DartCompany:
        """선택한 기업의 공시와 재무제표를 조회하고 저장하는 호출 규약이다."""

        def __init__(self, dart: Dart, corp: str) -> None: ...
        def report(
            self, category: str, start: str | int | None = None, *, end: int | None = None, q: int | None = None
        ) -> pl.DataFrame:
            """선택한 기업의 지정 기간별 보고 항목을 조회한다."""
            ...

        def finance(
            self,
            start: str | int | None = None,
            *,
            end: int | None = None,
            q: int | None = None,
            consolidated: bool = True,
            full: bool = False,
        ) -> pl.DataFrame:
            """선택한 기업의 연결 또는 별도 재무제표를 조회한다."""
            ...

        def filings(
            self,
            start: str | datetime | date | None = None,
            end: str | datetime | date | None = None,
            *,
            type: str | None = None,
            final: bool = False,
        ) -> pl.DataFrame:
            """선택한 기업의 기간별 공시 목록을 조회한다."""
            ...

        def info(self) -> dict[str, str]:
            """선택한 기업의 DART 등록 정보를 조회한다."""
            ...

        def shares(self, type: Literal["major", "executive", "all"] = "all") -> pl.DataFrame | dict[str, pl.DataFrame]:
            """선택한 기업의 대량보유 및 임원 지분 보고 내역을 조회한다."""
            ...

        def document(self, rceptNo: str, savePath: str | Path | None = None) -> Path:
            """접수번호에 해당하는 공시 원문을 저장하고 파일 경로를 반환한다."""
            ...

        def documentText(self, rceptNo: str) -> str:
            """접수번호에 해당하는 공시 원문에서 본문을 추출한다."""
            ...

        def saveFinance(
            self, start: str | int | None = None, *, end: int | None = None, q: int | None = None, full: bool = True
        ) -> Path:
            """대상 기간의 재무제표를 저장하고 파일 경로를 반환한다."""
            ...

        def saveReport(
            self,
            start: str | int | None = None,
            *,
            end: int | None = None,
            q: int | None = None,
            categories: list[str] | None = None,
        ) -> Path:
            """지정한 보고 항목을 저장하고 파일 경로를 반환한다."""
            ...

        def saveFilings(
            self,
            start: str | datetime | date | None = None,
            end: str | datetime | date | None = None,
            *,
            type: str | None = None,
            final: bool = False,
        ) -> Path:
            """기간과 공시 유형별 목록을 저장하고 파일 경로를 반환한다."""
            ...

        def xbrl(self, year: str | int | None = None, *, q: int | None = None) -> Path:
            """지정한 보고 기간의 XBRL 원본 파일을 저장한다."""
            ...


class DartApiError(Exception):
    """OpenDART API 에러 (공유 infra 예외 — gather raise, providers except)."""

    def __init__(self, status: str, message: str):
        self.status = status
        self.message = message
        super().__init__(f"[{status}] {message}")


@runtime_checkable
class DartFetchProvider(Protocol):
    """DART fetch 추상화 — providers build/read 가 client·키를 얻는 seam."""

    def makeClient(
        self,
        apiKey: str | None = None,
        apiKeys: list[str] | None = None,
        requestsPerMinute: int = 580,
    ) -> Any:
        """멀티 키 DART HTTP 클라이언트 인스턴스 생성."""
        ...

    def resolveKeys(self, apiKey: str | None = None, apiKeys: list[str] | None = None) -> list[str]:
        """DART API 키 list resolve (env/.env/파라미터)."""
        ...

    def hasKey(self) -> bool:
        """DART API 키 설정 여부."""
        ...

    def call(self, module: str, func: str, *args: Any, **kwargs: Any) -> Any:
        """gather/dart.<module>.<func> 위임 호출 (fetch orchestration 출력)."""
        ...


_PROVIDER: DartFetchProvider | None = None


def _discover() -> None:
    """root composition이 등록한 DartFetchProvider bootstrap을 실행한다."""
    bootstrap(__name__)


def registerDartFetchProvider(provider: DartFetchProvider) -> None:
    """DartFetchProvider 등록 — gather/dart/client 가 import 시점에 호출."""
    global _PROVIDER
    _PROVIDER = provider


def getDartFetchProvider() -> DartFetchProvider | None:
    """현재 등록된 DartFetchProvider 반환. 미등록이면 None. auto-discovery 트리거."""
    _discover()
    return _PROVIDER


def _provider() -> DartFetchProvider:
    provider = getDartFetchProvider()
    if provider is None:
        raise RuntimeError("DartFetchProvider가 composition root에 등록되지 않았습니다")
    return provider


def DartClient(
    apiKey: str | None = None,
    apiKeys: list[str] | None = None,
    requestsPerMinute: int = 580,
) -> Any:
    """DART OpenAPI 클라이언트 factory — gather DartFetchProvider 위임.

    Requires: ``dartlab.gather.dart.client`` (DartFetchProvider 등록) + DART_API_KEY(S).
    Raises: RuntimeError — DartFetchProvider 미등록. ValueError — 키 부재.
    Example:
        >>> from dartlab.core.dartClient import DartClient  # doctest: +SKIP
        >>> client = DartClient()  # gather DartClient 인스턴스
    """
    return _provider().makeClient(apiKey=apiKey, apiKeys=apiKeys, requestsPerMinute=requestsPerMinute)


def resolveDartKeys(apiKey: str | None = None, apiKeys: list[str] | None = None) -> list[str]:
    """DART API 키 list resolve — gather DartFetchProvider 위임.

    Requires: ``dartlab.gather.dart.keys`` (env DART_API_KEY/DART_API_KEYS + .env).
    Raises: RuntimeError — DartFetchProvider 미등록.
    Example:
        >>> resolveDartKeys()  # doctest: +SKIP
    """
    return _provider().resolveKeys(apiKey=apiKey, apiKeys=apiKeys)


def hasDartApiKey() -> bool:
    """DART API 키 설정 여부 — gather DartFetchProvider 위임.

    Requires: ``dartlab.gather.dart.keys``.
    Raises: RuntimeError — DartFetchProvider 미등록.
    Example:
        >>> hasDartApiKey()  # doctest: +SKIP
    """
    return _provider().hasKey()


# ── gather/dart fetch orchestration 위임 delegate (providers 소비자 호환 seam) ──
# 소비자(providers build/read)는 import 경로만 본 모듈로 교체. 실제 구현은 gather/dart 서브모듈.
# providers↛gather 단방향 유지 — providers 는 core.dartClient 만 import.


def _call(module: str, func: str, *args: Any, **kwargs: Any) -> Any:
    return _provider().call(module, func, *args, **kwargs)


def dartCollector(*args: Any, **kwargs: Any) -> Any:
    """Dart 파사드 인스턴스 생성 — gather/dart 위임. Requires: gather.dart + DART_API_KEY. Raises: ValueError. Example: >>> dartCollector()("005930")  # doctest: +SKIP"""
    return _call("dart", "Dart", *args, **kwargs)


def openDart(*args: Any, **kwargs: Any) -> Any:
    """OpenDart 파사드 인스턴스 생성 — gather/dart 위임. Requires: gather.dart + DART_API_KEY. Raises: ValueError. Example: >>> openDart().filings("005930")  # doctest: +SKIP"""
    return _call("dart", "OpenDart", *args, **kwargs)


def dartHtmlToText(*args: Any, **kwargs: Any) -> Any:
    """DART 공시 HTML → text normalize — gather/dart 위임. Requires: gather.dart. Raises: 없음. Example: >>> dartHtmlToText(html)  # doctest: +SKIP"""
    return _call("viewerPage", "htmlToText", *args, **kwargs)


def collectMissing(*args: Any, **kwargs: Any) -> Any:
    """누락 카테고리 수집 — gather/dart 위임. Requires: gather.dart + 인터넷. Raises: httpx. Example: >>> collectMissing("005930", categories=["finance"])  # doctest: +SKIP"""
    return _call("freshness", "collectMissing", *args, **kwargs)


def checkFreshness(*args: Any, **kwargs: Any) -> Any:
    """수집 신선도 점검 — gather/dart 위임. Requires: gather.dart. Raises: 없음. Example: >>> checkFreshness("005930")  # doctest: +SKIP"""
    return _call("freshness", "checkFreshness", *args, **kwargs)


def collectMetaRange(*args: Any, **kwargs: Any) -> Any:
    """공시 메타(전체목록) 범위 수집 — gather/dart 위임. Requires: gather.dart + 인터넷. Raises: httpx. Example: >>> collectMetaRange("20240101", "20240131")  # doctest: +SKIP"""
    return _call("allFilingsCollector", "collectMetaRange", *args, **kwargs)


def fillContent(*args: Any, **kwargs: Any) -> Any:
    """공시 원문(section_content) 채우기 — gather/dart 위임. Requires: gather.dart + 인터넷. Raises: httpx. Example: >>> fillContent("202401")  # doctest: +SKIP"""
    return _call("allFilingsCollector", "fillContent", *args, **kwargs)


def fillContentAll(*args: Any, **kwargs: Any) -> Any:
    """공시 원문 전체 채우기 — gather/dart 위임. Requires: gather.dart + 인터넷. Raises: httpx. Example: >>> fillContentAll()  # doctest: +SKIP"""
    return _call("allFilingsCollector", "fillContentAll", *args, **kwargs)


def allFilingsDir(*args: Any, **kwargs: Any) -> Any:
    """allFilings 메타 parquet 저장 디렉토리 — gather/dart 위임. Requires: gather.dart. Raises: 없음. Example: >>> allFilingsDir()  # doctest: +SKIP"""
    return _call("allFilingsCollector", "_allFilingsDir", *args, **kwargs)


def allFilingsMetaSuffix(*args: Any, **kwargs: Any) -> Any:
    """allFilings 메타 parquet 파일 suffix(``_meta``) — gather/dart 위임. Requires: gather.dart. Raises: 없음. Example: >>> allFilingsMetaSuffix()  # doctest: +SKIP"""
    return _call("allFilingsCollector", "metaSuffix", *args, **kwargs)


def collectorStats(*args: Any, **kwargs: Any) -> Any:
    """allFilings 수집 통계 — gather/dart 위임. Requires: gather.dart. Raises: 없음. Example: >>> collectorStats()  # doctest: +SKIP"""
    return _call("allFilingsCollector", "stats", *args, **kwargs)
