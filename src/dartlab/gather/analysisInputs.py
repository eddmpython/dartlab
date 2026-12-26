"""분석용 원자료 조회. 시세와 거시 자료의 출처, 관측일과 캐시 처리를 통합한다."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import polars as pl

from dartlab.core.logger import getLogger

_log = getLogger(__name__)


class AnalysisInputReader:
    """DefaultFinanceAccessor가 제공하는 분석 원자료 조회."""

    def fetchMarketQuote(
        self, stockCode: str, *, market: str, timeout: float | None = None, limit: int | None = None
    ) -> Any:
        """현재가와 시가총액을 한 종목씩 조회한다.

        Capabilities:
            유효한 시세 재사용과 시간 제한을 함께 처리한다.
        AIContext:
            현재 가격과 과거 거래 자료의 출처를 구분한다.
        Guide:
            일별 거래 이력은 정량 접근자의 fetchOhlcv에서 조회한다.
        When:
            현재 주가와 시가총액으로 가치를 평가할 때.
        How:
            시세 캐시를 먼저 확인하고 필요하면 시장별 가격 공급자를 호출한다.
        Args:
            stockCode와 market은 조회 대상이다. timeout은 초 단위이고 limit=0은 조회를 생략한다.
        Returns:
            가격 스냅샷 또는 자료가 없으면 None.
        Requires:
            해당 시장 가격 공급자 또는 유효한 캐시.
        Raises:
            TimeoutError 또는 공급자 오류가 전파될 수 있다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchMarketQuote("005930", market="KR", timeout=5)
        SeeAlso:
            fetchHistoryPair에서 종목과 지수를 함께 읽는다.
        """
        from dartlab.gather.infra.http import runAsync
        from dartlab.gather.sources.price import _freshMarketQuote, fetch

        if limit is not None and limit <= 0:
            return None
        cached = _freshMarketQuote(stockCode, market)
        if cached is not None:
            return cached
        pending = fetch(stockCode, market=market)
        return runAsync(asyncio.wait_for(pending, timeout=timeout) if timeout is not None else pending)

    def fetchHistoryPair(
        self, stockCode: str, benchmark: str, *, limit: int | None = None
    ) -> tuple[list[dict], list[dict]]:
        """종목과 지수 이력을 같은 연결과 동일한 시장 기준으로 수집한다.

        Capabilities:
            두 시계열의 최근 관측 구간을 함께 제한한다.
        AIContext:
            회귀 베타 계산에서 공급자가 다른 자료의 혼용을 방지한다.
        Guide:
            거래일 교집합은 회귀 계산에서 결정한다.
        When:
            국내 종목의 시장 수익률 민감도를 산출하기 전.
        How:
            한 HTTP 클라이언트로 종목과 지수를 순서대로 조회한다.
        Args:
            stockCode와 benchmark는 국내 종목과 지수 코드다. limit은 각 시계열의 최근 행 수다.
        Returns:
            종목과 지수의 원시 거래 기록 두 목록.
        Requires:
            국내 거래일 이력을 제공하는 네이버 가격 자료.
        Raises:
            연결 실패와 공급자 응답 오류를 호출자에게 전달한다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchHistoryPair("005930", "KOSPI", limit=260)
        SeeAlso:
            fetchMarketQuote에서 단일 종목의 현재가를 읽는다.
        """
        import httpx

        from dartlab.gather.domains.naver import fetchHistory
        from dartlab.gather.infra.http import runAsync

        async def _read():
            async with httpx.AsyncClient(timeout=15) as client:
                stock = await fetchHistory(stockCode, client, market="KR")
                index = await fetchHistory(benchmark, client, market="KR")
                if limit is not None:
                    return stock[-limit:] if limit > 0 else [], index[-limit:] if limit > 0 else []
                return stock, index

        return runAsync(_read())

    def fetchNewsArchive(
        self, start: str, end: str, market: str, *, asof: str | None = None, limit: int | None = None
    ) -> pl.DataFrame:
        """조회 기간과 관측 기준일을 함께 적용해 기사 목록을 읽는다.

        Capabilities:
            기간과 시장에 맞는 공개 기사를 조회한다.
        AIContext:
            과거 사건 분석 시 미래 기사가 근거에 포함되지 않도록 한다.
        Guide:
            당시 알려진 기사만 필요하면 asof를 지정한다.
        When:
            뉴스 맥락과 감성 요인을 계산하기 전.
        How:
            종료일을 관측일 이내로 제한하고 원본의 공개 시점 필터를 적용한다.
        Args:
            start, end와 asof는 ISO 날짜다. market은 시장 코드이고 limit은 반환 행 상한이다.
        Returns:
            기사 자료표. 원본의 행 순서를 유지한다.
        Requires:
            시장별 기사 보관 자료.
        Raises:
            잘못된 날짜는 ValueError를 발생시킨다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchNewsArchive("2025-01-01", "2025-01-31", "KR", asof="2025-01-15")
        SeeAlso:
            loadNewsArchive에서 출처와 날짜별 기사를 결합한다.
        """
        from dartlab.gather.bulkData.newsHeadlines import loadNewsArchive

        if asof is not None:
            end = min(end, asof)
        frame = loadNewsArchive(start, end, market, asof=asof)
        return frame if limit is None else frame.head(max(limit, 0))

    def fetchIndicatorGroups(
        self,
        currency: str,
        *,
        stockCode: str | None = None,
        industry: str | None = None,
        product: str | None = None,
        limit: int | None = None,
    ) -> tuple[list[Any], list[Any]]:
        """실시간 분석과 사전 집계에 같은 업종별 지표와 통화별 기준 지표를 제공한다.

        Capabilities:
            기업 맞춤형 지표와 일반 비교 지표를 분리한다.
        AIContext:
            회귀 결과가 어떤 비교 기준을 사용했는지 밝힌다.
        Guide:
            미국 기업에는 국내 업종 매핑을 적용하지 않는다.
        When:
            매출 변화의 거시 요인 설명력을 비교하기 전.
        How:
            통화와 업종 정보로 외생변수 매핑과 비교 지표를 선택한다.
        Args:
            currency와 stockCode 또는 industry와 product로 식별하며 limit은 각 목록의 최대 길이다.
        Returns:
            업종별 지표와 비교 지표 목록의 쌍.
        Requires:
            외생변수 매핑 사전과 필요시 상장사 분류 자료.
        Raises:
            매핑 자료의 누락된 필드는 KeyError를 일으킬 수 있다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchIndicatorGroups("KRW", stockCode="005930")
        SeeAlso:
            fetchMacroCandidates는 계산에 필요한 시계열 식별자를 제공한다.
        """
        from dartlab.gather.mapping.exogenousAxes import ExogenousIndicator, getExogenousIndicators

        n = None if limit is None else max(limit, 0)
        if currency == "USD":
            return [], [
                ExogenousIndicator("FEDFUNDS", "fred", "Federal Funds Rate", "financial"),
                ExogenousIndicator("DTWEXBGS", "fred", "USD Index", "fx"),
                ExogenousIndicator("INDPRO", "fred", "Industrial Production", "domestic"),
            ][:n]
        optimal = getExogenousIndicators(stockCode=stockCode, industry=industry, product=product)
        return optimal[:n], [
            ExogenousIndicator("BASE_RATE", "ecos", "기준금리", "financial"),
            ExogenousIndicator("USDKRW", "ecos", "원/달러", "fx"),
            ExogenousIndicator("IPI", "ecos", "산업생산", "domestic"),
        ][:n]

    def fetchMacroCandidates(
        self, stockCode: str | None, *, includeCustoms: bool, limit: int | None = None
    ) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
        """기본 지표와 수출 업종의 관세청 통계를 구분해 반환한다.

        Capabilities:
            산업과 수출 품목을 기준으로 시계열 후보를 구성한다.
        AIContext:
            수출 비중이 없는 업종에 품목별 수출 통계를 강제하지 않는다.
        Guide:
            관세청 통계가 필요하면 includeCustoms를 활성화한다.
        When:
            매출 성장률과 상관관계가 높은 외생변수를 선별하기 전.
        How:
            일반 지표를 먼저 조회하고 요청한 경우에만 품목별 통계를 조회한다.
        Args:
            stockCode는 종목코드다. includeCustoms는 품목 매핑 여부이고 limit은 각 목록의 상한이다.
        Returns:
            일반 지표와 관세청 지표의 식별자 및 출처 목록.
        Requires:
            외생변수와 품목별 지표 매핑 자료.
        Raises:
            입력 자료를 읽는 과정의 파일 오류가 전파될 수 있다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchMacroCandidates("005930", includeCustoms=True)
        SeeAlso:
            fetchMacroPair에서 후보의 당기와 전년 동기 값을 읽는다.
        """
        try:
            from dartlab.gather.mapping.exogenousAxes import getExogenousSeriesIds

            mapped = getExogenousSeriesIds(stockCode=stockCode)
        except (ImportError, KeyError):
            mapped = [("IPI", "ecos"), ("BASE_RATE", "ecos"), ("USDKRW", "ecos")]
        customs = []
        if includeCustoms and stockCode:
            try:
                from dartlab.gather.mapping.productIndicators import getProductIndicators

                customs = [
                    (ind["seriesId"], "customs")
                    for ind in getProductIndicators(stockCode)
                    if ind.get("source") == "customs"
                ]
            except (ImportError, KeyError):
                pass
        n = None if limit is None else max(limit, 0)
        return mapped[:n], customs[:n]

    def fetchMacroPair(
        self, seriesId: str, source: str, periods: list[str], *, materialize: bool, limit: int | None = None
    ) -> tuple[list[float | None], list[float | None]] | None:
        """거시 관측치를 한 번 읽고 당기와 전년 동기 순서로 정렬한다.

        Capabilities:
            일치하는 재무 기간끼리 비교할 수 있도록 두 목록을 구성한다.
        AIContext:
            결측을 0으로 채우지 않고 원래 시계열의 결손을 전달한다.
        Guide:
            로컬 자료만 사용할 때는 materialize를 끈다.
        When:
            전년 동기 대비 변화율이나 금리 차이를 계산하기 전.
        How:
            캐시가 비어 있고 요청이 있으면 원자료를 받아 정렬한다.
        Args:
            seriesId와 source가 지표를 지정한다. limit은 periods의 끝에서 선택할 기간 수다.
        Returns:
            동일 순서의 당기와 전년 동기 관측값 목록. 자료가 없으면 None.
        Requires:
            거시 시계열 캐시와 선택적인 원격 자료.
        Raises:
            연도를 해석할 수 없는 기간은 ValueError를 발생시킨다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchMacroPair("IPI", "ecos", ["2025Q4"], materialize=False)
        SeeAlso:
            fetchMacroCandidates에서 지표와 출처를 얻는다.
        """
        from dartlab.gather.transforms.macro import alignToFinancialPeriods, loadMacroParquet

        if limit is not None:
            periods = periods[-limit:] if limit > 0 else []
        if not periods:
            return None
        df = loadMacroParquet(seriesId, source=source)
        if (df is None or df.is_empty()) and materialize:
            try:
                from dartlab.gather.bulkData import macroHf
                from dartlab.gather.transforms.macro import enrichAndCache

                raw = macroHf.fetchSeries(source, seriesId)
                if raw is not None and not raw.is_empty():
                    df = enrichAndCache(seriesId, raw, source=source)
            except Exception as exc:
                _log.warning("HF 시계열 구성 실패 (%s): %s: %s", seriesId, type(exc).__name__, exc)
                return None
        if df is None or df.is_empty():
            return None
        previous = [f"{int(col[:4]) - 1}{col[4:]}" for col in periods]
        return (
            alignToFinancialPeriods(df, periods).get_column("value").to_list(),
            alignToFinancialPeriods(df, previous).get_column("value").to_list(),
        )

    def fetchFxHistory(self, *, limit: int | None = None) -> dict[str, tuple[list[date], list[float]]]:
        """ECOS 환율 자료를 날짜순으로 정렬하고 1단위당 원으로 환산한다.

        Capabilities:
            통화별 고시 단위 차이를 반영한 환율을 제공한다.
        AIContext:
            외화 보증액을 원화로 환산할 때 관측일을 추적한다.
        Guide:
            기준일 이전 마지막 환율 선택과 경과일 검사는 호출자가 한다.
        When:
            복수 통화로 공시된 채무보증 내역을 합산하기 전.
        How:
            환율 계열을 선별하고 통화별 기준 단위로 나눈다.
        Args:
            limit은 통화별 최근 관측일 수다. 생략하면 전체 이력을 반환한다.
        Returns:
            통화별 관측일 목록과 환율 목록을 담은 사전.
        Requires:
            ECOS 계열 목록과 관측 자료.
        Raises:
            관측 자료 로드 오류와 잘못된 환산 단위 오류를 전달한다.
        Example:
            >>> from dartlab.core.di import getAnalysisInputs
            >>> reader = getAnalysisInputs()
            >>> reader.fetchFxHistory(limit=30)
        SeeAlso:
            fxSeries에 통화 코드와 고시 단위가 정의되어 있다.
        """
        from dartlab.core.dataLoader import loadData
        from dartlab.gather.ecos.catalog import fxSeries

        series = fxSeries()
        byId = {seriesId: (currency, per) for currency, (seriesId, per) in series.items()}
        df = loadData(
            "observations",
            category="macroEcos",
            columns=["seriesId", "date", "value"],
            predicate=pl.col("seriesId").is_in(list(byId)),
        )
        df = df.with_columns(pl.col("date").cast(pl.Date)).drop_nulls(["date", "value"]).sort("seriesId", "date")
        out: dict[str, tuple[list[date], list[float]]] = {}
        for (seriesId,), part in df.group_by("seriesId", maintain_order=True):
            if limit is not None:
                part = part.tail(max(limit, 0))
            currency, per = byId[seriesId]
            out[currency] = (part["date"].to_list(), [v / per for v in part["value"].to_list()])
        return out
