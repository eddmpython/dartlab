"""EDGAR prices stage. 미국 주가의 회사별 전체 이력, 전 종목 최근 이력, 시세 요약을 만든다.

  ① ``edgar/prices/company/{ticker}.parquet`` 회사별 일봉 전체 이력(2015~). 종목마다 한 번씩 조회하므로
     백필 워크플로가 오래된 파일부터 나눠 받는다(``runEdgarPrices``).
  ② ``edgar/prices/daily.parquet`` 전 종목 최근 45일 일봉. Polygon 조회 1회가 하루치 전 종목이다
     (``runEdgarPricesDaily``). 브라우저는 종목 하나의 구간만 읽으므로 종목 순으로 정렬한다.
  ③ ``landing/map/prices-snapshot-us.json`` 현재가·수익률·52주·변동성 요약(국내 ``prices-snapshot.json`` 동형).
     Polygon 최근 400일 이력 하나로 계산한다. 다른 시점에 받은 ①의 값과 섞으면 현재가가 52주 범위를 벗어난다.
     이 이력은 공개하지 않고 워크플로 캐시(``history.parquet``)에만 보관한다.

차트는 ②가 있는 기간은 ②를, 그 이전은 ①을 쓴다. ①은 30일이 지나면 다시 받으므로 두 기간이 겹친다. 수집은
gather 에 위임하고 본 모듈은 날짜·종목 선택, 병합, 발행만 한다.
"""

from __future__ import annotations

import json
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import polars as pl

from dartlab.pipeline.priceSnapshot import checkSnapshot, snapshotRow
from dartlab.pipeline.types import PipelineMode, StageResult

# date=Utf8 'YYYYMMDD' (Candle.t 규약). edgarPriceSource.parseEdgarPriceRows 가 대시 제거로 흡수하지만
# 정본을 8자리 문자열로 굳혀 브라우저(hyparquet) read 가 결정적이게 한다.
_START_DEFAULT = "2015-01-01"
_REPO = "eddmpython/dartlab-data"
_COMPANY_DIR = "edgar/prices/company"
# 이전 파일 recent.parquet 은 이어 쓰지 않는다. 6일치뿐이고 우선주와 보통주가 같은 기호로 섞여 있다(TPC).
_DAILY_PATH = "edgar/prices/daily.parquet"
_HISTORY_PATH = "edgar/prices/history.parquet"  # 로컬 전용. 워크플로 캐시가 실행 사이에 보관한다
_TICKERS_PATH = "edgar/tickers/tickers.parquet"
_SEARCH_PATH = "landing/map/search-index-us.json"
_SNAPSHOT_PATH = "landing/map/prices-snapshot-us.json"

_POLYGON_PACE_SECONDS = 13.0  # 무료 5콜/분 → 12s/콜 + 여유
_HISTORY_DAYS = 400  # 계산용 이력의 달력일. 1년 수익률(252거래일)과 휴장일까지 덮는다
_PUBLIC_DAYS = 45  # ②의 달력일. Polygon 자료의 공개 범위를 차트 연결에 필요한 기간으로 제한한다
_MIN_TRADING_DAYS = 240  # 이보다 적으면 52주 값을 계산하지 않는다
_MIN_TICKERS = 5000  # SEC 종목 목록이 이보다 짧으면 잘린 파일로 본다
_ROW_GROUP_SIZE = 8_000  # 약 30종목. 브라우저가 한 종목을 읽을 때 받는 양을 정한다


def _universeTickers() -> list[str]:
    """주가 bake 대상 유니버스 ticker(대문자) — edgarPanel 우선순위(상장 universe)와 동일 scope.

    Returns:
        list[str] — 중복 제거 ticker 목록. 부재 시 빈 목록(상위가 skip).
    """
    try:
        from dartlab.pipeline.stages.edgarPanel import _priorityTickers

        seen: dict[str, None] = {}
        for t in _priorityTickers():
            tk = str(t).strip().upper()
            if tk and tk not in seen:
                seen[tk] = None
        return list(seen)
    # 유니버스 산출 실패는 skip 하고 빌드는 격리
    except Exception as exc:  # noqa: BLE001
        print(f"[pipeline] edgarPrices universe 산출 실패: {type(exc).__name__}: {exc}", flush=True)
        return []


def _hfFile(pathInRepo: str, token: str | None) -> Path | None:
    """HF 발행 파일을 받아 로컬 경로를 반환한다. 발행된 적이 없으면(404) None, 그 밖의 실패는 올린다."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import EntryNotFoundError

    from dartlab.core.hfRetry import retryHfCall

    try:
        return Path(retryHfCall(hf_hub_download, _REPO, pathInRepo, repo_type="dataset", token=token))
    except EntryNotFoundError:
        return None


def _publish(files: dict[str, Path], message: str, token: str | None) -> None:
    """여러 파일을 커밋 하나로 발행한다. 이력과 요약이 서로 다른 날짜로 남지 않는다."""
    from huggingface_hub import CommitOperationAdd, HfApi

    from dartlab.core.hfRetry import retryHfCall
    from dartlab.pipeline.hfUpload import _resolveHfToken

    retryHfCall(
        HfApi(token=_resolveHfToken(token)).create_commit,
        _REPO,
        [CommitOperationAdd(path_in_repo=path, path_or_fileobj=str(local)) for path, local in files.items()],
        commit_message=message,
        repo_type="dataset",
    )
    print(f"[edgarPrices] HF 발행: {', '.join(files)}", flush=True)


# ── 회사별 전체 이력 ──────────────────────────────────────────────────────────────────


def staleTickers(*, maxAgeDays: int = 30, token: str | None = None) -> list[str]:
    """회사별 이력을 새로 받아야 할 종목을 고른다.

    대상은 검색되는 회사와, 이미 발행한 회사 중 아직 상장된 종목이다. 파일이 있다는 이유로 건너뛰면 이력이 처음
    받은 날에 멈추므로(2026-06-26 이후 그대로였다) 마지막 발행일로 판단한다.

    Args:
        maxAgeDays: 마지막 발행이 이 일수보다 오래된 파일을 다시 받는다. 0이면 전부.
        token: HF 토큰(None=env).

    Returns:
        list[str]. 대문자 ticker. 파일이 없거나 오래된 순.

    Raises:
        RuntimeError: 검색 색인이나 SEC 종목 목록을 읽지 못하면.

    Example:
        >>> staleTickers(maxAgeDays=30)  # doctest: +SKIP
        ['AAPL', 'GOOGL', ...]
    """
    from huggingface_hub import HfApi

    from dartlab.core.hfRetry import retryHfCall

    searchable = _searchableTickers(token)
    entries = retryHfCall(
        lambda: list(HfApi(token=token).list_repo_tree(_REPO, _COMPANY_DIR, expand=True, repo_type="dataset"))
    )
    baked = {Path(e.path).stem.upper(): e.last_commit.date for e in entries if e.path.endswith(".parquet")}
    cutoff = datetime.now(timezone.utc) - timedelta(days=maxAgeDays)
    never = datetime.min.replace(tzinfo=timezone.utc)
    wanted = [t for t in _companyTickers(token) if t in searchable or t in baked]
    return sorted((t for t in wanted if baked.get(t, never) < cutoff), key=lambda t: baked.get(t, never))


def _searchableTickers(token: str | None) -> set[str]:
    """화면에서 검색되는 미국 회사(대문자)."""
    path = _hfFile(_SEARCH_PATH, token)
    if path is None:
        raise RuntimeError("[edgarPrices] 미국 검색 색인이 없습니다")
    return {str(row["stockCode"]).upper() for row in json.loads(path.read_text(encoding="utf-8"))}


def _companyTickers(token: str | None) -> list[str]:
    """회사 자료가 있는 종목(대문자). 워런트와 유닛은 여기에 없어 이력과 요약에서 빠진다.

    발행된 SEC 목록은 갱신이 늦어 새로 상장했거나 기호를 바꾼 회사가 없다(2026-12 검색되는 회사 중 109개). 그래서
    검색되는 회사를 더한다.
    """
    path = _hfFile(_TICKERS_PATH, token)
    sec = [] if path is None else pl.read_parquet(path, columns=["ticker"])["ticker"].drop_nulls().to_list()
    if len(sec) < _MIN_TICKERS:
        raise RuntimeError(f"[edgarPrices] SEC 종목 목록이 {len(sec)}개뿐입니다")
    return sorted({str(t).strip().upper() for t in sec} | _searchableTickers(token))


def _bakeOne(ticker: str, start: str, outDir: Path) -> bool:
    """단일 ticker 의 일봉을 gather 위임으로 받아 parquet 으로 굽는다. 자료가 없으면 False."""
    from dartlab.gather import getDefaultGather

    df = getDefaultGather().price(ticker, market="US", start=start)
    if not isinstance(df, pl.DataFrame) or df.is_empty():
        return False
    # gather 출력 = [date(Date), open, high, low, close, volume]. date → Utf8 'YYYYMMDD'.
    out = (
        df.with_columns(pl.col("date").cast(pl.Utf8).str.replace_all("-", ""))
        .select(["date", "open", "high", "low", "close", "volume"])
        .filter(pl.col("date").str.contains(r"^\d{8}$") & pl.col("close").is_not_null())
        .unique(subset=["date"], keep="last")
        .sort("date")
    )
    gap = out["date"].str.to_date("%Y%m%d").diff().dt.total_days().median()
    if isinstance(gap, float) and gap >= 5:
        raise ValueError(f"일봉이 아닙니다(봉 간격 중앙값 {gap:.0f}일)")
    if out.is_empty():
        return False
    out.write_parquet(outDir / f"{ticker}.parquet", compression="zstd", statistics=True)
    return True


def runEdgarPrices(
    *,
    category: str = "edgarPriceCompany",
    mode: PipelineMode = "recent",
    tickers: list[str] | None = None,
    start: str = _START_DEFAULT,
    limit: int | None = None,
    offset: int = 0,
    pauseSeconds: float = 0.0,
    upload: bool = True,
    token=None,
) -> StageResult:
    """유니버스 회사별 US 일봉 전체 이력 → ``edgar/prices/company/{ticker}.parquet`` + HF 발행.

    offset/limit = 청크(matrix 백필 분산 IP — runner 마다 distinct IP 라 Yahoo throttle 회피).

    수집은 gather(429 백오프·fallback 체인 내장)에 위임한다. tickers 미지정이면 상장 universe
    전체(edgarPanel scope), 지정 시 그 목록만(스모크·증분). 개별 실패는 격리(나머지 진행).

    Args:
        category: 그래프 parquet HF 카테고리(``edgarPriceCompany``).
        mode: 미사용(인터페이스 호환).
        tickers: bake 대상 ticker 목록(대문자 무관). None=유니버스 전체.
        start: OHLCV 시작일 'YYYY-MM-DD'.
        limit: 처리 ticker 수 상한(스모크·부분 실행). None=전체.
        pauseSeconds: ticker 간 대기(추가 페이싱 — gather 자체 백오프 위. 0=없음).
        upload: True 면 parquet 증분 HF 발행.
        token: HF 토큰(None=env).

    Returns:
        StageResult. ok=성공 ticker 수, skip=자료 없음, err=실패 수.

    Raises:
        없음 — 개별 실패 격리.

    Example:
        >>> runEdgarPrices(tickers=["AAPL"], upload=False)  # doctest: +SKIP
        StageResult(category='edgarPriceCompany', ...)
    """
    import dartlab.config as cfg

    res = StageResult(category=category)
    uni = [str(t).strip().upper() for t in (tickers if tickers is not None else _universeTickers()) if str(t).strip()]
    if offset:
        uni = uni[offset:]
    if limit is not None:
        uni = uni[:limit]
    if not uni:
        print("[pipeline] edgarPrices: 대상 ticker 0 → skip", flush=True)
        res.report.skip += 1
        return res

    outDir = Path(cfg.dataDir) / _COMPANY_DIR
    outDir.mkdir(parents=True, exist_ok=True)
    changed: list[str] = []
    for i, ticker in enumerate(uni):
        try:
            if _bakeOne(ticker, start, outDir):
                changed.append(f"{ticker}.parquet")
                res.report.ok += 1
            else:
                res.report.skip += 1
        except Exception as exc:  # noqa: BLE001 — 개별 ticker 실패 격리
            res.report.err += 1
            res.report.failures.append(f"{ticker}: {type(exc).__name__}: {exc}")
            print(f"[pipeline] edgarPrices bake 실패({ticker}): {exc}", flush=True)
        if pauseSeconds and i + 1 < len(uni):
            time.sleep(pauseSeconds)

    print(f"[pipeline] edgarPrices: {res.report.ok}개 bake (대상 {len(uni)})", flush=True)
    if changed:
        from dartlab.pipeline.changed import writeChanged

        writeChanged(category, changed)
        if upload:
            from dartlab.pipeline.hfUpload import uploadCategoryToHf

            n = uploadCategoryToHf(category, changedFiles=changed, token=token)
            print(f"[pipeline] edgarPrices parquet HF 발행: {n}개", flush=True)
    return res


# ── 전 종목 최근 이력 (Polygon by-day) ────────────────────────────────────────────────────


def _resolvePolygonKey(key: str | None = None) -> str:
    """Polygon(Massive) 키 해석 — 인자 > POLYGON_API_KEY env > repo .env. 도메인은 env 미참조라 여기서 주입."""
    if key:
        return key
    import os

    env = os.environ.get("POLYGON_API_KEY", "").strip()
    if env:
        return env
    envPath = Path(__file__).resolve().parents[4] / ".env"
    if envPath.exists():
        import re

        m = re.search(r"^POLYGON_API_KEY=(.*)$", envPath.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).strip().strip('"').strip("'").strip()
    return ""


def _heldDates(history: pl.DataFrame) -> list[str]:
    """전 종목을 받은 날짜(오름차순). 종목 수가 평소의 절반에 못 미치는 날은 다시 받는다."""
    counts = history.group_by("date").len()
    return sorted(counts.filter(pl.col("len") >= pl.col("len").median() / 2)["date"].to_list())


def _alignSplits(stored: pl.DataFrame, fresh: pl.DataFrame) -> pl.DataFrame:
    """이미 보관한 가격을 지금의 주식 분할 기준으로 맞춘다.

    Polygon 은 조회한 시점까지의 분할을 반영한 값을 준다. 같은 날짜를 다시 조회한 값과 보관한 값의 비율이 곧 그
    사이의 분할 비율이다. 맞추지 않으면 분할한 날 주가가 폭락한 것으로 보인다.
    """
    ratio = (
        stored.join(fresh, on=["ticker", "date"], suffix="New")
        .filter((pl.col("close") > 0) & (pl.col("closeNew") > 0))
        .group_by("ticker")
        .agg((pl.col("closeNew") / pl.col("close")).median().alias("ratio"))
        .filter((pl.col("ratio") - 1).abs() > 0.01)
    )
    if ratio.is_empty():
        return stored
    print(f"[edgarPricesDaily] 분할 기준 조정: {dict(ratio.sort('ticker').iter_rows())}", flush=True)
    return (
        stored.join(ratio, on="ticker", how="left")
        .with_columns(pl.col("ratio").fill_null(1.0))
        .with_columns(
            pl.col("open", "high", "low", "close") * pl.col("ratio"),
            (pl.col("volume") / pl.col("ratio")).round().cast(pl.Int64),
        )
        .drop("ratio")
    )


def _writeSnapshot(history: pl.DataFrame) -> tuple[Path, dict[str, dict]]:
    """전 종목 이력에서 시세 요약을 계산해 쓴다. 시가총액은 원천에 없어 비운다."""
    rows = {
        str(ticker): snapshotRow(
            grp["close"].to_list(),
            grp["high"].to_list(),
            grp["low"].to_list(),
            grp["volume"].to_list(),
            lastDate=grp["date"][-1],
        )
        for (ticker,), grp in history.partition_by("ticker", as_dict=True).items()
    }
    # repo 루트 = stages→pipeline→dartlab→src→repo (parents[4]). landing 정적 자산은 repo 상대(데이터 dir 무관).
    path = Path(__file__).resolve().parents[4] / "landing" / "static" / "map" / "prices-snapshot-us.json"
    payload = {
        "schemaVersion": 1,
        "builtAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "currency": "USD",
        "count": len(rows),
        "data": rows,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path, rows


def runEdgarPricesDaily(
    *,
    today: date | None = None,
    upload: bool = True,
    token=None,
    polygonKey: str | None = None,
) -> StageResult:
    """최근 400일 이력에서 빠진 평일을 Polygon 으로 채우고 시세 요약과 최근 45일 공개 파일을 다시 만든다.

    평소에는 어제 하루만 조회한다. 며칠을 놓쳤거나 이력이 짧으면 빠진 날을 모두 조회한다(분당 5회 한도라 하루치에
    13초, 400일을 처음 채우면 약 1시간). 보관한 이력이 없으면 공개 파일에서 시작한다. 발행 전 검사를 통과하지
    못하면 요약은 발행하지 않는다. 이력은 합치기만 해 줄지 않으므로 다음 실행이 남은 날을 이어 받는다.

    Args:
        today: 실행일(UTC). None=오늘.
        upload: True 면 HF 발행.
        token: HF 토큰(None=env).
        polygonKey: Polygon 키(None=env/.env).

    Returns:
        StageResult. ok=받은 날 수, skip=휴장일 수, err=조회에 실패한 날 수.

    Raises:
        SystemExit: 키가 없거나 발행 전 검사를 통과하지 못하면.
        httpx.HTTPStatusError: 마지막 보유일을 다시 조회하지 못하면(분할 기준을 맞출 수 없다).

    Example:
        >>> runEdgarPricesDaily(upload=False)  # doctest: +SKIP
    """
    import httpx

    import dartlab.config as cfg
    from dartlab.gather.domains.polygon import fetchGroupedDaily

    res = StageResult(category="edgarPriceDaily")
    key = _resolvePolygonKey(polygonKey)
    if not key:
        raise SystemExit("[edgarPricesDaily] POLYGON_API_KEY 없음 — .env/secret 등록 필요")
    today = today or datetime.now(timezone.utc).date()
    listed = _companyTickers(token)
    window = [today - timedelta(days=n) for n in range(1, _HISTORY_DAYS + 1)]
    weekdays = [day.strftime("%Y%m%d") for day in window if day.weekday() < 5]

    path = _hfFile(_DAILY_PATH, token)
    published = None if path is None else pl.read_parquet(path)
    local = Path(cfg.dataDir) / _HISTORY_PATH
    stored = pl.read_parquet(local) if local.exists() else published
    if stored is not None:
        stored = stored.filter(pl.col("ticker").is_in(listed))
    held = [] if stored is None else _heldDates(stored)
    anchor = held[-1:]  # 마지막 보유일을 다시 받아 분할 기준을 맞춘다
    frames: list[pl.DataFrame] = []
    with httpx.Client(timeout=30.0, headers={"User-Agent": "Mozilla/5.0"}) as client:
        for i, day in enumerate([*anchor, *(d for d in weekdays if d not in held)]):
            if i:
                time.sleep(_POLYGON_PACE_SECONDS)
            try:
                frame = fetchGroupedDaily(day, apiKey=key, client=client)
            except Exception as exc:  # noqa: BLE001 (개별 날짜 실패 격리, 다음 실행이 다시 받는다)
                if day in anchor:
                    raise
                res.report.err += 1
                res.report.failures.append(f"{day}: {type(exc).__name__}: {exc}")
                print(f"[edgarPricesDaily] {day} 실패: {exc}", flush=True)
                continue
            print(f"[edgarPricesDaily] {day}: {frame.height}행", flush=True)
            if frame.is_empty():
                res.report.skip += 1
            else:
                res.report.ok += 1
                frames.append(frame.filter(pl.col("ticker").is_in(listed)))
    if not frames:
        raise SystemExit("[edgarPricesDaily] 받은 날이 없습니다")

    fresh = pl.concat(frames)
    history = (
        (fresh if stored is None else pl.concat([_alignSplits(stored, fresh), fresh], how="vertical_relaxed"))
        .unique(subset=["ticker", "date"], keep="last")
        .filter((pl.col("date") >= weekdays[-1]) & (pl.col("close") > 0))
        .sort(["ticker", "date"])
    )
    days = history["date"].n_unique()
    local.parent.mkdir(parents=True, exist_ok=True)
    history.write_parquet(local, compression="zstd")
    recent = history.filter(pl.col("date") >= (today - timedelta(days=_PUBLIC_DAYS)).strftime("%Y%m%d"))
    daily = local.with_name(Path(_DAILY_PATH).name)
    recent.write_parquet(daily, compression="zstd", statistics=True, row_group_size=_ROW_GROUP_SIZE)
    snapshot, rows = _writeSnapshot(history)
    print(f"[edgarPricesDaily] {days}거래일 {history.height}행, {len(rows)}종목", flush=True)

    previous = _hfFile(_SNAPSHOT_PATH, token)
    before = {} if previous is None else json.loads(previous.read_text(encoding="utf-8"))["data"]
    problems = checkSnapshot(rows, today=today, previous={t: before[t] for t in listed if t in before})
    if days < _MIN_TRADING_DAYS:
        problems.append(f"이력이 {days}거래일이라 52주 값을 계산할 수 없습니다")
    unpublished = set(recent["date"]) - set([] if published is None else _heldDates(published))
    if upload and unpublished:
        files = {_DAILY_PATH: daily} if problems else {_DAILY_PATH: daily, _SNAPSHOT_PATH: snapshot}
        _publish(files, f"갱신: edgar/prices {history['date'].max()} ({days}거래일, {len(rows)}종목)", token)
    if problems:
        raise SystemExit(f"[edgarPricesDaily] 시세 요약을 발행하지 않습니다: {' / '.join(problems)}")
    return res
