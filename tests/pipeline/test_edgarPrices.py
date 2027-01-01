"""미국 주가 이력과 시세 요약. HF 발행본과 Polygon 을 대신하는 작은 시장으로 전체 경로를 실행한다."""

import inspect
import json
import textwrap
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest
import yaml

from dartlab.pipeline.stages import edgarPrices as prices

pytestmark = pytest.mark.unit
TODAY = date(2026, 12, 31)
HOLIDAYS = {"20261225", "20261126"}
LISTED = ["AAPL", "AMZN", "KO", "META", "SPLIT"]


def _weekdays(days: int = 400) -> list[str]:
    window = [TODAY - timedelta(days=n) for n in range(1, days + 1)]
    return sorted(d.strftime("%Y%m%d") for d in window if d.weekday() < 5)


class Market:
    """하루 전 종목을 돌려주는 Polygon 대역. 주가는 매일 1달러씩 오르고 SPLIT 은 splitOn 에 10대 1로 나뉜다."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.broken: set[str] = set()
        self.closed = set(HOLIDAYS)
        self.splitOn = ""

    def rows(self, day: str, *, splitKnown: bool) -> pl.DataFrame:
        base = 100.0 + (datetime.strptime(day, "%Y%m%d").date() - date(2025, 11, 1)).days
        out = []
        for ticker in (*LISTED, "WARRANT"):
            divided = ticker == "SPLIT" and self.splitOn and (day >= self.splitOn or splitKnown)
            k = 10 if divided else 1
            close = base / k
            out.append((ticker, day, close, close + 1 / k, close - 1 / k, close, 1000 * k))
        names = ["ticker", "date", "open", "high", "low", "close", "volume"]
        return pl.DataFrame(out, schema=names, orient="row").with_columns(pl.col("volume").cast(pl.Int64))

    def fetch(self, day, **_kwargs) -> pl.DataFrame:
        self.asked.append(day)
        if day in self.broken:
            raise RuntimeError("Polygon 오류 429")
        return pl.DataFrame() if day in self.closed else self.rows(day, splitKnown=bool(self.splitOn))


@pytest.fixture
def us(monkeypatch, tmp_path):
    """published 는 HF 에 있는 파일, sent 는 이번 실행이 발행한 파일이다."""
    import dartlab.config as cfg
    from dartlab.gather.domains import polygon

    market = Market()
    env = SimpleNamespace(market=market, published={}, sent={}, tmp=tmp_path)
    hf = tmp_path / "hf"
    hf.mkdir()

    def publish(path: str, frame: pl.DataFrame | dict | list) -> None:
        local = hf / path.replace("/", "_")
        frame.write_parquet(local) if isinstance(frame, pl.DataFrame) else local.write_text(json.dumps(frame))
        env.published[path] = local

    def send(files, _message, _token) -> None:
        for path, local in files.items():
            env.sent[path] = json.loads(local.read_text()) if path.endswith(".json") else pl.read_parquet(local)

    env.publish = publish
    publish(prices._TICKERS_PATH, pl.DataFrame({"ticker": LISTED}))
    publish(prices._SEARCH_PATH, [{"stockCode": "AAPL"}])
    monkeypatch.setattr(cfg, "dataDir", str(tmp_path / "data"))
    monkeypatch.setattr(polygon, "fetchGroupedDaily", market.fetch)
    monkeypatch.setattr(prices, "_MIN_TICKERS", 2)
    monkeypatch.setattr(prices, "_POLYGON_PACE_SECONDS", 0)
    monkeypatch.setattr(prices, "_hfFile", lambda path, _token: env.published.get(path))
    monkeypatch.setattr(prices, "_publish", send)
    monkeypatch.setattr(prices, "__file__", str(tmp_path / "a/b/c/d/edgarPrices.py"))
    return env


def _rows(env, days: list[str]) -> pl.DataFrame:
    return pl.concat([env.market.rows(day, splitKnown=False) for day in days if day not in HOLIDAYS])


def _keep(env, days: list[str]) -> None:
    """이전 실행이 캐시에 보관한 이력."""
    path = env.tmp / "data" / prices._HISTORY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    _rows(env, days).write_parquet(path)


def _history(env) -> pl.DataFrame:
    return pl.read_parquet(env.tmp / "data" / prices._HISTORY_PATH)


def testDailyStartsFromThePublishedFileAndFillsEveryMissingDay(us):
    """캐시가 없는 러너에서도 발행본에 이어 붙인다. 6일치만 남아 있던 발행본의 앞 공백도 입력 없이 채운다."""
    us.publish(prices._DAILY_PATH, _rows(us, _weekdays(8)))
    res = prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")

    history = _history(us)
    expected = [d for d in _weekdays() if d not in HOLIDAYS]
    assert history.filter(pl.col("ticker") == "AAPL")["date"].to_list() == expected
    assert history["ticker"].unique().sort().to_list() == LISTED  # SEC 목록에 없는 워런트는 뺀다
    assert us.market.asked[0] == "20261230" and len(us.market.asked) == len(set(us.market.asked))
    assert res.report.err == 0 and res.report.skip == len(HOLIDAYS)


def testOnlyRecentDaysArePublic(us):
    """Polygon 자료는 차트 연결에 필요한 45일만 공개한다. 수익률을 계산하는 400일 이력은 발행하지 않는다."""
    _keep(us, _weekdays()[:-1])
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert set(us.sent) == {prices._DAILY_PATH, prices._SNAPSHOT_PATH}
    public = us.sent[prices._DAILY_PATH]
    assert (public["date"].min(), public["date"].max()) == ("20261116", "20261230")
    assert _history(us)["date"].min() < "20251201"


def testDailyAsksOnlyForNewDayWhenHistoryIsComplete(us):
    _keep(us, _weekdays()[:-1])
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert us.market.asked == ["20261229", "20261230", *sorted(HOLIDAYS, reverse=True)]
    assert _history(us)["date"].n_unique() == len(_weekdays()) - len(HOLIDAYS)


def testUnpublishedDaysAreSentEvenIfAlreadyReceived(us):
    """받은 다음 발행에 실패한 날을 다음 실행이 발행한다. 새로 발행할 날이 없으면 커밋하지 않는다."""
    _keep(us, _weekdays())
    us.publish(prices._DAILY_PATH, _rows(us, _weekdays(40)[:-1]))
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert us.sent[prices._DAILY_PATH]["date"].max() == "20261230"

    us.publish(prices._DAILY_PATH, us.sent[prices._DAILY_PATH])
    us.sent.clear()
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert us.sent == {}


def testDailyRefetchesDayWithFewTickers(us):
    """장애로 일부 종목만 저장된 날을 받은 날로 보지 않는다."""
    frame = _rows(us, _weekdays(40))
    us.publish(prices._DAILY_PATH, frame.filter((pl.col("date") != "20261215") | (pl.col("ticker") == "AAPL")))
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert "20261215" in us.market.asked and "20261214" not in us.market.asked
    assert us.sent[prices._DAILY_PATH].filter(pl.col("date") == "20261215").height == len(LISTED)


def testSnapshotUsesOneHistoryForPriceAndRange(us):
    """현재가만 최신이고 52주 고저는 6월인 행이 나오지 않는다. 상장이 끝난 종목이 빠지는 것은 감소로 세지 않는다."""
    us.publish(prices._DAILY_PATH, _rows(us, _weekdays(8)))
    old = {"currentPrice": 1, "week52High": 2, "week52Low": 1}
    gone = [f"OLD{n}" for n in range(20)]
    us.publish(prices._TICKERS_PATH, pl.DataFrame({"ticker": LISTED + gone}))
    before = {t: {**old, "priceUpdated": "20261229"} for t in LISTED}
    before |= {t: {**old, "priceUpdated": f"202606{n + 1:02d}"} for n, t in enumerate(gone)}
    us.publish(prices._SNAPSHOT_PATH, {"data": before})
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    row = us.sent[prices._SNAPSHOT_PATH]["data"]["AAPL"]
    assert row["priceUpdated"] == "20261230" and row["currentPrice"] == 524.0
    assert row["week52High"] == 525.0 and row["week52Low"] < 170 and row["return1y"] > 200


def testSplitKeepsHistoryContinuous(us):
    """10대 1 분할을 그대로 이어 붙이면 하루 만에 90% 폭락한 것으로 보인다."""
    us.market.splitOn = "20261230"
    _keep(us, _weekdays()[:-1])
    prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    split = _history(us).filter(pl.col("ticker") == "SPLIT").sort("date")
    assert split["close"].pct_change().abs().max() < 0.05
    assert split["volume"].unique().to_list() == [10000]
    assert us.sent[prices._SNAPSHOT_PATH]["data"]["SPLIT"]["week52High"] == 52.5


def testFailedDaysAreReportedAndKeptForNextRun(us):
    """실패한 날은 오류로 집계하고, 받은 날은 보관해 다음 실행이 이어 받는다."""
    us.publish(prices._DAILY_PATH, _rows(us, _weekdays(8)))
    us.market.broken = {"20261201", "20261202"}
    res = prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert res.report.err == 2 and "429" in res.report.failures[0]
    assert "20261201" not in _history(us)["date"] and "20261203" in _history(us)["date"]


def testShortHistoryPublishesNoSnapshot(us):
    """대부분의 날을 받지 못하면 52주 값을 만들지 않고 오류로 끝낸다. 받은 이력은 남긴다."""
    us.publish(prices._DAILY_PATH, _rows(us, _weekdays(8)))
    us.market.broken = {d for d in _weekdays() if d < "20261001"}
    with pytest.raises(SystemExit, match="거래일이라 52주"):
        prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert list(us.sent) == [prices._DAILY_PATH]


def testStoppedSourceFails(us):
    """조회는 되지만 새 날이 계속 비어 있으면 성공으로 끝내지 않는다."""
    days = [d for d in _weekdays() if d < "20261201"]
    _keep(us, days)
    us.publish(prices._DAILY_PATH, _rows(us, days[-20:]))
    us.market.closed.update(d for d in _weekdays() if d >= "20261201")
    with pytest.raises(SystemExit, match="20261130"):
        prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")
    assert us.sent == {}


def testTruncatedTickerListIsRejected(us, monkeypatch):
    monkeypatch.setattr(prices, "_MIN_TICKERS", 5000)
    with pytest.raises(RuntimeError, match="5개뿐"):
        prices.runEdgarPricesDaily(today=TODAY, polygonKey="k")


def _gather(monkeypatch, frame: pl.DataFrame) -> None:
    import dartlab.gather as gather

    monkeypatch.setattr(gather, "getDefaultGather", lambda: SimpleNamespace(price=lambda *_a, **_k: frame))


def _bars(every: str) -> pl.DataFrame:
    days = pl.date_range(date(2018, 1, 31), date(2026, 12, 30), every, eager=True)
    return pl.DataFrame({"date": days}).with_columns(
        *[pl.lit(10.0).alias(c) for c in ("open", "high", "low", "close")], volume=pl.lit(5)
    )


def testBakeRejectsMonthlyBars(monkeypatch, tmp_path):
    """월봉을 일봉 파일로 저장하지 않는다."""
    import dartlab.config as cfg

    monkeypatch.setattr(cfg, "dataDir", str(tmp_path))
    _gather(monkeypatch, _bars("1mo"))
    res = prices.runEdgarPrices(tickers=["AAPL"], upload=False)
    assert res.report.err == 1 and "일봉이 아닙니다" in res.report.failures[0]
    assert not (tmp_path / "edgar/prices/company/AAPL.parquet").exists()

    _gather(monkeypatch, _bars("1d").filter(pl.col("date").dt.weekday() < 6))
    assert prices.runEdgarPrices(tickers=["AAPL"], upload=False).report.ok == 1
    baked = pl.read_parquet(tmp_path / "edgar/prices/company/AAPL.parquet")
    assert baked["date"][0] == "20180131" and baked.columns == ["date", "open", "high", "low", "close", "volume"]


def testStaleTickersIncludeOldAndMissingFiles(us, monkeypatch):
    """파일이 있다는 이유로 건너뛰면 6월에 받은 이력이 다시 갱신되지 않는다."""
    import huggingface_hub

    now = datetime.now(timezone.utc)
    ages = {"AAPL": 190, "FRESH": 3, "GONE": 190}

    class Api:
        def __init__(self, **_kwargs):
            pass

        def list_repo_tree(self, *_args, **_kwargs):
            return [
                SimpleNamespace(
                    path=f"edgar/prices/company/{t}.parquet", last_commit=SimpleNamespace(date=now - timedelta(days=d))
                )
                for t, d in ages.items()
            ]

    monkeypatch.setattr(huggingface_hub, "HfApi", Api)
    us.publish(prices._TICKERS_PATH, pl.DataFrame({"ticker": ["AAPL", "FRESH", "OTHER"]}))
    us.publish(prices._SEARCH_PATH, [{"stockCode": "AAPL"}, {"stockCode": "NEW"}])  # NEW 는 SEC 목록에 아직 없다
    assert prices.staleTickers(maxAgeDays=30) == ["NEW", "AAPL"]
    assert prices.staleTickers(maxAgeDays=0) == ["NEW", "AAPL", "FRESH"]


def _runStep(workflow: str, job: str, **expressions: str) -> None:
    """워크플로 단계에 적힌 파이썬 코드를 그대로 실행한다."""
    path = Path(__file__).resolve().parents[2] / ".github/workflows" / workflow
    steps = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"][job]["steps"]
    code = next(step["run"] for step in steps if '-c "' in step.get("run", "")).split('-c "', 1)[1].rsplit('"', 1)[0]
    for name, value in expressions.items():
        code = code.replace("${{ matrix.%s }}" % name, value)
    exec(textwrap.dedent(code), {})


def _stub(monkeypatch, name: str, result) -> list[dict]:
    """실제 함수의 인자 이름을 지키는 대역. 받은 인자를 순서대로 돌려준다."""
    signature, calls = inspect.signature(getattr(prices, name)), []

    def call(**kwargs):
        signature.bind(**kwargs)
        calls.append(kwargs)
        return result

    monkeypatch.setattr(prices, name, call)
    return calls


def testDailyWorkflowKeepsTheHistoryBetweenRuns():
    path = Path(__file__).resolve().parents[2] / ".github/workflows/edgarPricesDaily.yml"
    steps = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]["daily"]["steps"]
    caches = [step["with"]["path"] for step in steps if "actions/cache/" in step.get("uses", "")]
    assert caches == [f"data/{prices._HISTORY_PATH}"] * 2


@pytest.mark.parametrize(("err", "code"), [(0, 0), (1, "20261201: RuntimeError")])
def testDailyWorkflowFailsWhenDaysAreMissing(monkeypatch, err, code):
    """받지 못한 날이 있는데 초록으로 끝나면 다시 실행되지 않는다."""
    failures = ["20261201: RuntimeError"] * err
    report = SimpleNamespace(ok=5, skip=1, err=err, failures=failures)
    calls = _stub(monkeypatch, "runEdgarPricesDaily", SimpleNamespace(report=report))
    with pytest.raises(SystemExit) as exit_:
        _runStep("edgarPricesDaily.yml", "daily")
    assert exit_.value.code == code and calls == [{"upload": True}]


def testBackfillWorkflowSplitsStaleTickersOnce(monkeypatch, tmp_path):
    """고른 종목을 16개 러너가 겹치거나 빠뜨리지 않고 나눠 받는다."""
    stale = [f"T{n}" for n in range(37)]
    planned = _stub(monkeypatch, "staleTickers", stale)
    monkeypatch.setenv("MAX_AGE_DAYS", "30")
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "out"))
    _runStep("edgarPricesBackfill.yml", "plan")
    name, _, value = (tmp_path / "out").read_text(encoding="utf-8").strip().partition("=")
    assert planned == [{"maxAgeDays": 30}] and name == "tickers"

    report = SimpleNamespace(ok=3, skip=0, err=0)
    baked = _stub(monkeypatch, "runEdgarPrices", SimpleNamespace(report=report))
    monkeypatch.setenv("TICKERS", value)
    for shard in range(16):
        _runStep("edgarPricesBackfill.yml", "bake", shard=str(shard))
    assert sorted(t for call in baked for t in call["tickers"]) == sorted(stale)
    assert not any(call["upload"] for call in baked)

    report.ok, report.err = 1, 2
    with pytest.raises(SystemExit, match="절반 넘게"):
        _runStep("edgarPricesBackfill.yml", "bake", shard="0")
