"""원격 dartlab 서버를 통한 OpenDART 프록시 클라이언트.

DART API 키가 없을 때 DartClient 대신 사용.
서버(HF Spaces 등)에 DART_API_KEY가 있으므로 사용자는 키 없이 사용 가능.
"""

from __future__ import annotations

import logging
import os

import httpx
import polars as pl

_log = logging.getLogger(__name__)

_DEFAULT_SERVER = "https://eddmpython-dartlab.hf.space"


def _serverUrl() -> str:
    return os.environ.get("DARTLAB_SERVER_URL", _DEFAULT_SERVER)


class RemoteDartClient:
    """원격 dartlab 서버 프록시. DartClient의 핵심 인터페이스 호환."""

    def __init__(self):
        self._base = _serverUrl().rstrip("/")
        self._session = httpx.Client(timeout=30.0, follow_redirects=True)
        _log.info("RemoteDartClient: %s", self._base)

    def getBytes(self, endpoint: str, params: dict | None = None) -> bytes:
        """원격 프록시에서 지원하지 않는 원문 다운로드 요청을 거절한다.

        Args:
            endpoint: ``corpCode.xml`` 또는 ``document.xml`` 같은 OpenDART 경로.
            params: 로컬 클라이언트와 같은 형식의 요청 인자. 서버로 전송하지 않는다.

        Capabilities:
            JSON 조회와 ZIP 다운로드의 지원 범위를 구분한다.

        AIContext:
            이 예외는 원문 부재를 의미하지 않는다.

        Guide:
            원문이 필요하면 API 키를 설정한 ``DartClient``를 사용한다.

        When:
            공통 수집 코드가 원격 클라이언트에 ZIP 자료를 요청할 때 호출된다.

        How:
            네트워크 요청을 보내기 전에 요청 경로를 포함한 예외를 발생시킨다.

        Requires:
            원문을 실제로 내려받으려면 로컬 클라이언트에 OpenDART API 키가 필요하다.

        Raises:
            NotImplementedError: 원격 프록시에서는 모든 경로에 대해 발생한다.

        Example:
            >>> RemoteDartClient().getBytes("corpCode.xml")
            Traceback (most recent call last):
            ...
            NotImplementedError: corpCode.xml 원문 다운로드에는 OpenDART API 키가 필요합니다.

        See Also:
            ``DartClient.getBytes``, ``RemoteDartClient.getJson``.
        """
        raise NotImplementedError(f"{endpoint} 원문 다운로드에는 OpenDART API 키가 필요합니다.")

    def getJson(self, endpoint: str, params: dict, *, emptyOn013: bool = False) -> dict:
        """서버 프록시를 통한 JSON 조회.

        Args:
            endpoint: 인자.
            params: 인자.
            emptyOn013: 인자.

        Raises:
            없음.

        Example:
            >>> getJson(...)

        Returns:
            dict — DART API JSON 응답 (프록시).

        SeeAlso:
            - ``DartClient`` — 로컬 키 사용 클라이언트 (본 모듈의 대안).
            - ``DARTLAB_SERVER_URL`` 환경변수.

        Requires:
            - httpx
            - logging
            - polars

        Capabilities:
            - DART API 키 없는 사용자용 — dartlab HF Spaces 서버를 프록시로 사용. DartClient 인터페이스 호환.

        Guide:
            - "DART 키 없이 사용" → 본 client.

        AIContext:
            internal proxy — AI 직접 호출 X.

        LLM Specifications:
            AntiPatterns:
                - 서버 다운 시 fallback X — caller 가 RuntimeError 분기 의무.
                - 프록시 latency (네트워크 hop 추가).
            OutputSchema:
                - dict / pl.DataFrame / bytes — endpoint 별.
            Prerequisites:
                - 인터넷 + dartlab 서버 (HF Spaces) 접근.
            Freshness:
                - DART OpenAPI 실시간 (프록시 hop 추가).
            Dataflow:
                - 사용자 인자 → dartlab 서버 → DART API → 응답 → 본 함수.
            TargetMarkets:
                - KR (DART) — 프록시 client.
        """
        url = f"{self._base}/api/dart{endpoint}"
        resp = self._session.get(url, params=params)
        resp.raise_for_status()
        return resp.json()

    def getDf(self, endpoint: str, params: dict, listKey: str = "list") -> pl.DataFrame:
        """서버 프록시를 통한 DataFrame 조회.

        Args:
            endpoint: 인자.
            params: 인자.
            listKey: 인자.

        Raises:
            없음.

        Example:
            >>> getDf(...)

        Returns:
            pl.DataFrame — DART API 응답 정규화 (프록시).

        SeeAlso:
            - ``DartClient`` — 로컬 키 사용 클라이언트 (본 모듈의 대안).
            - ``DARTLAB_SERVER_URL`` 환경변수.

        Requires:
            - httpx
            - logging
            - polars

        Capabilities:
            - DART API 키 없는 사용자용 — dartlab HF Spaces 서버를 프록시로 사용. DartClient 인터페이스 호환.

        Guide:
            - "DART 키 없이 사용" → 본 client.

        AIContext:
            internal proxy — AI 직접 호출 X.

        LLM Specifications:
            AntiPatterns:
                - 서버 다운 시 fallback X — caller 가 RuntimeError 분기 의무.
                - 프록시 latency (네트워크 hop 추가).
            OutputSchema:
                - dict / pl.DataFrame / bytes — endpoint 별.
            Prerequisites:
                - 인터넷 + dartlab 서버 (HF Spaces) 접근.
            Freshness:
                - DART OpenAPI 실시간 (프록시 hop 추가).
            Dataflow:
                - 사용자 인자 → dartlab 서버 → DART API → 응답 → 본 함수.
            TargetMarkets:
                - KR (DART) — 프록시 client.
        """
        data = self.getJson(endpoint, params)
        rows = data.get("rows", data.get(listKey, []))
        if not rows:
            return pl.DataFrame()
        return pl.DataFrame(rows)

    def getDfAll(self, endpoint: str, params: dict, listKey: str = "list", pageSize: int = 100) -> pl.DataFrame:
        """getDf와 동일 (서버가 페이지네이션 처리).

        Args:
            endpoint: 인자.
            params: 인자.
            listKey: 인자.
            pageSize: 인자.

        Raises:
            없음.

        Example:
            >>> getDfAll(...)

        Returns:
            pl.DataFrame — DART API 응답 정규화 (프록시).

        LLM Specifications:
            AntiPatterns:
                - 서버 다운 시 fallback X — caller RuntimeError 분기.
            OutputSchema:
                - dict / pl.DataFrame / bytes — endpoint 별.
            Prerequisites:
                - 인터넷 + dartlab 서버.
            Freshness:
                - DART OpenAPI 실시간 (프록시 hop).
            Dataflow:
                - 사용자 인자 → dartlab 서버 → DART API → 본 함수.
            TargetMarkets:
                - KR (DART) — 프록시.
        """
        return self.getDf(endpoint, params, listKey=listKey)
