"""EDGAR OpenAPI 공통 HTTP 클라이언트."""

from __future__ import annotations

import time
from typing import Any

import httpx

from dartlab.core.edgarClient import (
    DEFAULT_BASE_URL,  # noqa: F401  re-export (소비자 호환)
    DEFAULT_SEC_URL,  # noqa: F401  re-export
    DEFAULT_USER_AGENT,
    EdgarApiError,
    registerEdgarFetchProvider,
)
from dartlab.core.requestPacing import waitMinInterval


class EdgarClient:
    """SEC public API 클라이언트.

    원칙:
    - source-native JSON 응답 유지
    - polite pacing + 재시도
    - 실패는 명시적 예외로 전파
    """

    def __init__(
        self,
        *,
        userAgent: str | None = None,
        email: str | None = None,
        minInterval: float = 0.2,
        timeout: float = 30.0,
        maxRetries: int = 3,
    ):
        self.userAgent = self._buildUserAgent(userAgent=userAgent, email=email)
        self.minInterval = max(float(minInterval), 0.0)
        self.timeout = float(timeout)
        self.maxRetries = max(int(maxRetries), 1)
        self._session = httpx.Client(follow_redirects=True)
        self._lastRequestAt = 0.0

    @staticmethod
    def _buildUserAgent(*, userAgent: str | None, email: str | None) -> str:
        if userAgent:
            return userAgent
        if email:
            return f"DartLab {email}"
        return DEFAULT_USER_AGENT

    @property
    def headers(self) -> dict[str, str]:
        """SEC API 요청에 사용할 HTTP 헤더.

        Returns:
            ``{"User-Agent": ...}`` dict.

        Raises:
            없음.

        Example:
            >>> EdgarClient().headers

        LLM Specifications:
            AntiPatterns:
                - User-Agent 미설정 → 403. _buildUserAgent 가 기본 주입.
                - minInterval 너무 짧음 (< 0.1) → rate limit. 0.2 권장.
            OutputSchema:
                - dict / bytes / pl.DataFrame — endpoint 별.
            Prerequisites:
                - 인터넷 + SEC EDGAR public API.
            Freshness:
                - SEC EDGAR 실시간.
            Dataflow:
                - 인자 → httpx → SEC API → 정규화 → 본 함수.
            TargetMarkets:
                - US (SEC EDGAR).
        """
        return {"User-Agent": self.userAgent}

    def _wait(self) -> None:
        waitMinInterval(self._lastRequestAt, self.minInterval)

    def getJson(self, url: str) -> dict[str, Any]:
        """URL 에서 JSON 을 가져오고, 속도 제한과 재시도를 자동 처리.

        Args:
            url: SEC endpoint URL.

        Returns:
            JSON dict.

        Raises:
            EdgarApiError: API 호출 실패 또는 JSON object 아님.

        Example:
            >>> EdgarClient().getJson("https://data.sec.gov/...")

        SeeAlso:
            - ``AsyncEdgarClient`` — 비동기 버전.
            - ``OpenEdgar`` — facade.

        Requires:
            - httpx
            - time

        Capabilities:
            - SEC EDGAR public API 호출 + User-Agent 자동 주입 + polite pacing.

        Guide:
            - 사용자 facade 는 ``OpenEdgar()`` — 본 클래스 직접 호출 X.

        AIContext:
            internal SEC client — AI 직접 호출 X.

        LLM Specifications:
            AntiPatterns:
                - User-Agent 미설정 → 403. _buildUserAgent 가 기본 주입.
                - minInterval 너무 짧음 (< 0.1) → rate limit. 0.2 권장.
            OutputSchema:
                - dict / bytes / pl.DataFrame — endpoint 별.
            Prerequisites:
                - 인터넷 + SEC EDGAR public API.
            Freshness:
                - SEC EDGAR 실시간.
            Dataflow:
                - 인자 → httpx → SEC API → 정규화 → 본 함수.
            TargetMarkets:
                - US (SEC EDGAR).
        """
        lastErr: Exception | None = None
        for attempt in range(self.maxRetries):
            self._wait()
            try:
                resp = self._session.get(url, headers=self.headers, timeout=self.timeout)
                self._lastRequestAt = time.monotonic()
                resp.raise_for_status()
                data = resp.json()
                if not isinstance(data, dict):
                    raise EdgarApiError(f"JSON object expected: {url}")
                return data
            except httpx.HTTPStatusError as exc:
                lastErr = exc
                status = exc.response.status_code
                if status not in (429, 500, 502, 503, 504) or attempt == self.maxRetries - 1:
                    raise EdgarApiError(f"SEC API 요청 실패 ({status}): {url}") from exc
                time.sleep(2**attempt)
            except httpx.HTTPError as exc:
                lastErr = exc
                if attempt == self.maxRetries - 1:
                    raise EdgarApiError(f"SEC API 네트워크 오류: {url}") from exc
                time.sleep(2**attempt)
        if lastErr is not None:
            raise EdgarApiError(f"SEC API 요청 실패: {url}") from lastErr
        raise EdgarApiError(f"SEC API 요청 실패: {url}")


# ── EdgarFetchProvider 구현 + register (정공법 B — DIP) ─────────────
# providers build/read 가 core.edgarClient seam 으로 client 를 얻는다 (providers↛gather).


class _EdgarFetchProvider:
    """core.edgarClient.EdgarFetchProvider 구현 — gather 가 SEC fetch+normalize 전담."""

    def makeClient(self, **kwargs):
        """SEC HTTP 클라이언트 인스턴스 생성.

        Args:
            **kwargs: EdgarClient 생성자로 forward (userAgent·timeout 등).

        Returns:
            EdgarClient — SEC 요청용 HTTP 클라이언트.

        Raises:
            없음.

        Example:
            >>> _EdgarFetchProvider().makeClient()  # doctest: +SKIP
        """
        return EdgarClient(**kwargs)

    def call(self, module, func, *args, **kwargs):
        """gather/edgar.<module>.<func> 위임 호출 — providers 소비자 seam.

        Args:
            module: gather/edgar 하위 모듈명 (예 "docs.fetch", "facts").
            func: 모듈 내 함수/심볼명.
            *args: 위임 함수로 forward.
            **kwargs: 위임 함수로 forward.

        Returns:
            위임 함수의 반환값 (fetch+normalize 출력).

        Raises:
            ValueError: 등록된 (모듈, 함수) 쌍이 아닌 경우.
            ImportError: 구현 모듈 부재. AttributeError: 구현 함수 부재.

        Example:
            >>> _EdgarFetchProvider().call("facts", "getCompanyFactsJson", "0000320193")  # doctest: +SKIP
        """
        # core.edgarClient가 공개하는 (모듈, 함수) 쌍만 해당 분기에서 로드한다.
        match module, func:
            case "submissions", "getSubmissionsJson" | "mergeSubmissionFilings" | "findRegularFilings" | "filingsFrame":
                from dartlab.gather.edgar import submissions

                return getattr(submissions, func)(*args, **kwargs)
            case "facts", "getCompanyFactsJson" | "getCompanyConceptJson" | "getFrameJson" | "companyFactsToRows":
                from dartlab.gather.edgar import facts

                return getattr(facts, func)(*args, **kwargs)
            case "identity", "loadTickers" | "searchIssuers" | "iterIssuers":
                from dartlab.gather.edgar import identity

                return getattr(identity, func)(*args, **kwargs)
            case (
                "docs.fetch",
                "fetchEdgarDocs"
                | "_downloadFilingSource"
                | "_findFilings"
                | "_getSubmissions"
                | "_resolveTickerMeta"
                | "_collectFilingRows"
                | "_makeProgress"
                | "filingTimeoutSeconds",
            ):
                from dartlab.gather.edgar.docs import fetch

                return getattr(fetch, func)(*args, **kwargs)
            case "docs.fetchHtmlParse", "_htmlToText":
                from dartlab.gather.edgar.docs import fetchHtmlParse

                return getattr(fetchHtmlParse, func)(*args, **kwargs)
            case "saver", "saveDocs" | "saveFinance":
                from dartlab.gather.edgar import saver

                return getattr(saver, func)(*args, **kwargs)
            case (
                "bulk",
                "downloadCompanyfactsBulk"
                | "extractCompanyfactsZip"
                | "ensureFinanceParquet"
                | "convertBulkToParquets",
            ):
                from dartlab.gather.edgar import bulk

                return getattr(bulk, func)(*args, **kwargs)
            case "datasetBulk", "downloadQuarterlyDataset" | "discoverLatestQuarter":
                from dartlab.gather.edgar import datasetBulk

                return getattr(datasetBulk, func)(*args, **kwargs)
            case "universe", "updateListedUniverse":
                from dartlab.gather.edgar import universe

                return getattr(universe, func)(*args, **kwargs)
            case "edgar", "OpenEdgar":
                from dartlab.gather.edgar import edgar

                return getattr(edgar, func)(*args, **kwargs)
            case "batch", "batchCollectEdgar":
                from dartlab.gather.edgar import batch

                return getattr(batch, func)(*args, **kwargs)
            case _:
                raise ValueError(f"edgarClient 미등록 호출: {module}.{func}")


registerEdgarFetchProvider(_EdgarFetchProvider())
