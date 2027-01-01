"""국내 시세 요약 발행. 연초, 분할·병합, 거래정지, 수집 중단을 발행 파일 형식의 자료로 확인한다."""

import importlib.util
import json
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import pytest

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def snap(monkeypatch, tmp_path):
    path = ROOT / ".github" / "scripts" / "prebuild" / "buildPricesSnapshot.py"
    spec = importlib.util.spec_from_file_location("buildPricesSnapshot", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "OUT_LOCAL", tmp_path / "prices-snapshot.json")
    monkeypatch.setattr(mod, "LOCAL_DATE_DIR", tmp_path / "date")
    return mod


def _shard(last: date, closes: list[int], *, code="000660", rates=None, traded=True) -> pl.DataFrame:
    """last 에서 끝나는 평일 이력. rates 는 기준가 대비 등락률이다."""
    days: list[date] = []
    day = last
    while len(days) < len(closes):
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    rates = rates or [0.0] + [round((b / a - 1) * 100, 2) for a, b in zip(closes, closes[1:])]
    return pl.DataFrame(
        {
            "BAS_DD": [d.strftime("%Y%m%d") for d in reversed(days)],
            "ISU_CD": [code] * len(closes),
            "TDD_CLSPRC": closes,
            "TDD_HGPRC": [c + 10 if traded else 0 for c in closes],
            "TDD_LWPRC": [c - 10 if traded else 0 for c in closes],
            "ACC_TRDVOL": [100 if traded else 0] * len(closes),
            "MKTCAP": [c * 1000 for c in closes],
            "FLUC_RT": rates,
        }
    )


def _serve(mod, monkeypatch, frame: pl.DataFrame) -> None:
    """연도 파일을 대신한다. 자료가 없는 연도는 None이다."""
    byYear = {int(y): g for (y,), g in frame.group_by(pl.col("BAS_DD").str.slice(0, 4))}
    monkeypatch.setattr(mod, "_loadYearShard", lambda year: byYear.get(year))


def testSplitDoesNotChangeReturnsOrRange(snap, monkeypatch):
    """5주를 1주로 병합하면 종가가 5배가 된다. 수익률과 52주 고저는 병합 전 가격을 5배로 맞춰 계산한다."""
    closes = [700] * 40 + [3500] * 10
    _serve(snap, monkeypatch, _shard(date(2026, 12, 30), closes, rates=[0.0] * 50))
    row = snap.buildRows(snap.loadWindow(date(2027, 1, 1)), {})["000660"]
    assert row["return1m"] == 0.0
    assert (row["week52Low"], row["week52High"]) == (3450.0, 3550.0)
    assert row["currentPrice"] == 3500 and row["marketCap"] == 3500000


def testNewerNaverCloseBecomesTheLastDay(snap, monkeypatch):
    """정부 시세는 다음 영업일 오후에 발행된다. 그 전에는 네이버 종가로 수익률과 52주 범위까지 같은 날로 계산한다."""
    _serve(snap, monkeypatch, _shard(date(2026, 12, 29), [1000] * 262 + [1157]))
    window = snap.loadWindow(date(2027, 1, 1))
    quote = {"tradeDate": "20261230", "current": 1300, "marketCap": 1300000.0, "dividendYield": 1.96}

    row = snap.buildRows(window, {"000660": quote})["000660"]
    assert (row["currentPrice"], row["priceUpdated"], row["marketCap"]) == (1300, "20261230", 1300000.0)
    assert (row["return1y"], row["week52High"], row["dividendYield"]) == (30.0, 1300, 1.96)

    # 정부 시세가 같은 날까지 발행되면 정부 시세를 사용한다.
    row = snap.buildRows(window, {"000660": {**quote, "tradeDate": "20261229"}})["000660"]
    assert (row["currentPrice"], row["priceUpdated"], row["dividendYield"]) == (1157.0, "20261229", 1.96)

    # 5대 1로 병합한 날의 종가는 병합 전 이력과 이어지지 않는다.
    row = snap.buildRows(window, {"000660": {**quote, "current": 6500}})["000660"]
    assert (row["currentPrice"], row["priceUpdated"]) == (1157.0, "20261229")


def testNaverQuotesAreReadFromThePublishedFile(snap, monkeypatch, tmp_path):
    row = {"stockCode": "000660", "tradeDate": "20261230", "current": 1129000, "marketCap": 8e14, "dividendYield": 1.96}
    pl.DataFrame([{**row, "per": 4.3}]).write_parquet(tmp_path / "valuation.parquet")
    monkeypatch.setattr(snap, "_published", {"dart/scan/valuation.parquet": str(tmp_path / "valuation.parquet")}.get)
    assert snap._quotes() == {"000660": row}
    monkeypatch.setattr(snap, "_published", lambda _path: None)
    assert snap._quotes() == {}


def testNewListingCodeWithLettersIsIncluded(snap, monkeypatch):
    """2024년 이후 상장사의 코드에는 영문이 들어간다(0001A0). 숫자 6자리만 받으면 시세가 없는 회사가 된다."""
    last = date(2026, 12, 30)
    frame = pl.concat([_shard(last, [1000] * 30), _shard(last, [2000] * 30, code="A0001A0")])
    _serve(snap, monkeypatch, frame)
    rows = snap.buildRows(snap.loadWindow(date(2027, 1, 1)), {})
    assert sorted(rows) == ["0001A0", "000660"]
    assert rows["0001A0"]["currentPrice"] == 2000


def testDelistedStockIsExcluded(snap, monkeypatch):
    """제일바이오는 2026년 2월 정리매매 뒤 상장폐지됐는데 1개월 수익률 15,284%인 현재 종목으로 발행되고 있었다."""
    delisted = _shard(date(2026, 2, 20), [2080] * 22 + [625000, 320000], code="052670")
    _serve(snap, monkeypatch, pl.concat([_shard(date(2026, 12, 30), [1000] * 30), delisted]))
    assert list(snap.buildRows(snap.loadWindow(date(2027, 1, 1)), {})) == ["000660"]


def testHaltedStockHasNoZeroLow(snap, monkeypatch):
    _serve(snap, monkeypatch, _shard(date(2026, 12, 30), [1000] * 30, traded=False))
    row = snap.buildRows(snap.loadWindow(date(2027, 1, 1)), {})["000660"]
    assert (row["week52Low"], row["week52High"]) == (1000.0, 1000.0)


def testMissingYearIsSkippedButBrokenDownloadFails(snap, monkeypatch):
    """새해 첫 거래일 전에는 올해 파일이 없다(404). 그 밖의 읽기 실패를 자료 없음으로 처리하지 않는다."""
    from huggingface_hub.errors import EntryNotFoundError

    monkeypatch.setenv("HF_TOKEN", "token")
    replies = [EntryNotFoundError("404"), ConnectionError("network down")]

    def download(*_args, **_kwargs):
        raise replies.pop(0)

    monkeypatch.setattr(snap, "retryHfCall", download)
    assert snap._loadYearShard(2027) is None
    with pytest.raises(ConnectionError):
        snap._loadYearShard(2026)


@pytest.mark.parametrize(
    ("lastDay", "previous", "reason"),
    [
        (date(2026, 12, 4), 1, "20261204"),
        (date(2026, 12, 30), 100, "100"),
    ],
)
def testBlockedSnapshotIsNotUploaded(snap, monkeypatch, lastDay, previous, reason):
    """12월 4일에 멈춘 자료와 종목이 크게 줄어든 자료는 발행하지 않고 오류로 끝낸다."""
    import huggingface_hub

    import dartlab.core.offlineGuard as offlineGuard

    class Api:
        def __init__(self, **_kwargs):
            pass

        def upload_file(self, **_kwargs):
            pytest.fail("발행 금지")

    class Today(date):
        @classmethod
        def today(cls):
            return date(2027, 1, 1)

    monkeypatch.setenv("HF_TOKEN", "token")
    monkeypatch.setattr(huggingface_hub, "HfApi", Api)
    monkeypatch.setattr(offlineGuard, "enforceOffline", lambda: None)
    monkeypatch.setattr(snap, "date", Today)
    rows = {str(n): {"priceUpdated": "20261229"} for n in range(previous)}
    monkeypatch.setattr(snap, "_previousRows", lambda: rows)
    monkeypatch.setattr(snap, "_quotes", dict)
    monkeypatch.setattr("sys.argv", ["buildPricesSnapshot.py"])
    _serve(snap, monkeypatch, _shard(lastDay, [1000] * 30))

    with pytest.raises(SystemExit) as excInfo:
        snap.main()
    assert excInfo.value.code not in (0, None) and reason in str(excInfo.value.code)
    assert json.loads(snap.OUT_LOCAL.read_text(encoding="utf-8"))["count"] == 1
