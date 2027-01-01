import importlib.util
from datetime import date, timedelta
from pathlib import Path

import polars as pl
import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _loadGovBuild():
    path = ROOT / ".github" / "scripts" / "sync" / "buildGovData.py"
    spec = importlib.util.spec_from_file_location("buildGovData", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.unit
def testGovBuildUsesSharedHfRetryForReadAndWrites():
    text = (ROOT / ".github" / "scripts" / "sync" / "buildGovData.py").read_text(encoding="utf-8")
    assert "retryHfCall(\n            hf_hub_download" in text
    assert "retryHfCall(create_repo" in text
    assert "retryHfCall(\n        api.upload_folder" in text
    assert "retryHfCall(upload)" in text


@pytest.mark.unit
@pytest.mark.parametrize("workflow", ["buildGovPriceData.yml", "buildGovIndexData.yml"])
def testGovWorkflowSeparatesRerunCacheAndBoundsRetries(workflow):
    text = (ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8")
    assert "github.run_id }}-${{ github.run_attempt" in text
    # 9회 = 대기 257초(govApi._GOV_BACKOFF_SECONDS) + connect 10초 x 9, 약 6분 불통 구간을 run 한 번이 버틴다.
    assert 'DARTLAB_GOV_RETRY_ATTEMPTS: "9"' in text
    assert 'DARTLAB_HF_RETRY_MAX_SINGLE_WAIT_SECONDS: "300"' in text


@pytest.mark.unit
@pytest.mark.parametrize("workflow", ["buildGovPriceData.yml", "buildGovIndexData.yml"])
def testGovWorkflowSavesCacheOnlyAfterPublishing(workflow):
    """발행에 실패한 실행의 캐시를 재실행이 복원하면 이미 수집한 날로 보고 발행 없이 성공 처리된다."""
    job = yaml.safe_load((ROOT / ".github" / "workflows" / workflow).read_text(encoding="utf-8"))["jobs"]["build"]
    saves = [step for step in job["steps"] if str(step.get("uses", "")).startswith("actions/cache/save")]
    assert saves and all("if" not in step for step in saves)


def _weekdays(first: str, last: str) -> list[str]:
    day, end = date.fromisoformat(first), date.fromisoformat(last)
    out = []
    while day <= end:
        if day.weekday() < 5:
            out.append(day.strftime("%Y%m%d"))
        day += timedelta(days=1)
    return out


def _priceRows(days: list[str]) -> pl.DataFrame:
    """날짜마다 2종목인 전종목 자료(gov 정규화 결과와 같은 열)."""
    cols = ("TDD_OPNPRC", "TDD_HGPRC", "TDD_LWPRC", "TDD_CLSPRC", "ACC_TRDVOL", "ACC_TRDVAL", "MKTCAP", "LIST_SHRS")
    return pl.DataFrame(
        [
            {"BAS_DD": day, "ISU_CD": code, "FLUC_RT": 0.0, **{c: 100 for c in cols}}
            for day in days
            for code in ("000660", "005930")
        ]
    )


def _indexRows(days: list[str]) -> pl.DataFrame:
    """날짜마다 지수 2개인 전지수 자료."""
    return pl.DataFrame(
        [
            {"BAS_DD": day, "MARKET_GROUP": "KOSPI", "IDX_CLSS": "KOSPI", "IDX_NM": name, "CLSPRC_IDX": 1.0}
            for day in days
            for name in ("코스피", "코스피 200")
        ]
    )


@pytest.fixture
def gov(monkeypatch, tmp_path):
    """HF 발행본과 정부 API를 대신하는 환경. calls는 조회한 날, sent는 발행한 경로다."""
    mod = _loadGovBuild()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("DARTLAB_GOV_MIN_COMPLETE_ROWS", "2")
    import dartlab.gather.gov.govApi as govApi

    class Gov:
        published: dict = {}
        closed: set = set()
        calls: list = []
        sent: dict = {}

    env = Gov()
    env.mod, env.published, env.closed, env.calls, env.sent = mod, {}, set(), [], {}

    def answer(build):
        def fetch(day, **_kwargs):
            env.calls.append(day)
            return pl.DataFrame() if day in env.closed else build([day])

        return fetch

    def deploy(localRoot, pathInRepo, *_args, **_kwargs):
        for path in Path(localRoot).glob("*.parquet"):
            env.sent[f"{pathInRepo}/{path.name}"] = pl.read_parquet(path)
        return 1

    monkeypatch.setattr(mod, "_hfRead", lambda path: env.published.get(path))
    monkeypatch.setattr(mod, "_deployFolder", deploy)
    monkeypatch.setattr(mod, "_uploadFile", lambda df, path, *_a, **_k: env.sent.__setitem__(path, df))
    monkeypatch.setattr(govApi, "fetchGovBydd", answer(_priceRows))
    monkeypatch.setattr(govApi, "normalizeGovToKrxRaw", lambda df: df)
    monkeypatch.setattr(govApi, "fetchGovIndex", answer(_indexRows))
    monkeypatch.setattr(govApi, "normalizeGovIndexFrame", lambda df: df)
    return env


@pytest.mark.unit
@pytest.mark.parametrize("kind", ["prices", "indices"])
def testGovDailyFillsEveryWeekdaySinceLastCollected(gov, kind):
    """2026-12-04에서 멈춘 자료를 2027-01-01 실행 한 번이 빈 날 없이 채운다. 2027년 파일은 아직 없다."""
    rows = _priceRows if kind == "prices" else _indexRows
    gov.published[f"gov/{kind}/date/2026.parquet"] = rows(_weekdays("2026-11-16", "2026-12-04"))
    gov.closed = {"20261225", "20261231", "20270101"}

    run = gov.mod.daily if kind == "prices" else gov.mod.dailyIndex
    assert run(apiKey="key", hfToken="token", basDt="20270101") > 0

    wanted = [d for d in _weekdays("2026-11-16", "2026-12-30") if d not in gov.closed]
    shard = gov.sent[f"gov/{kind}/date/2026.parquet"]
    assert sorted(shard["BAS_DD"].unique()) == wanted
    assert sorted(gov.calls) == _weekdays("2026-12-07", "2027-01-01")
    assert f"gov/{kind}/date/2027.parquet" not in gov.sent


@pytest.mark.unit
def testGovDailySkipsApiWhenEveryWeekdayCollected(gov, monkeypatch):
    """첫 슬롯이 모두 수집했으면 다음 슬롯은 외부 API와 HF 발행을 반복하지 않는다."""
    gov.published["gov/prices/date/2026.parquet"] = _priceRows(_weekdays("2026-08-03", "2026-08-13"))
    monkeypatch.setattr(gov.mod, "_deployFolder", lambda *_args, **_kwargs: pytest.fail("HF 재발행 금지"))

    assert gov.mod.daily(apiKey="key", hfToken="token", basDt="20260813") == 0
    assert gov.calls == []


@pytest.mark.unit
def testGovDailyRefetchesPartialAndMissingRecentDay(gov):
    """일부 종목만 받은 날과 마지막 보유일 직전에 빠진 날을 다시 받는다."""
    days = _weekdays("2026-08-03", "2026-08-13")
    full = _priceRows([d for d in days if d not in ("20260811", "20260812")])
    gov.published["gov/prices/date/2026.parquet"] = pl.concat([full, _priceRows(["20260811"]).head(1)])

    gov.mod.daily(apiKey="key", hfToken="token", basDt="20260813")
    assert sorted(gov.calls) == ["20260811", "20260812"]


@pytest.mark.unit
def testGovDailyFailsWhenSourceStopsPublishing(gov):
    """응답이 정상이어도 자료가 계속 비어 있으면 성공으로 끝내지 않는다."""
    gov.published["gov/indices/date/2026.parquet"] = _indexRows(_weekdays("2026-11-16", "2026-12-04"))
    gov.closed = set(_weekdays("2026-12-07", "2027-01-01"))

    with pytest.raises(RuntimeError, match="20261204"):
        gov.mod.dailyIndex(apiKey="key", hfToken="token", basDt="20270101")


@pytest.mark.unit
def testGovRecentSpansNewYear(gov, monkeypatch):
    """새 연도 파일에 하루만 있어도 최근 30거래일을 직전 연도에서 이어 받는다."""
    monkeypatch.setattr(gov.mod, "_NOW_YEAR", 2027)
    gov.published["gov/prices/date/2026.parquet"] = _priceRows(_weekdays("2026-11-02", "2026-12-30"))
    gov.published["gov/prices/date/2027.parquet"] = _priceRows(["20270104"])

    gov.mod.buildRecent(hfToken="token")
    days = gov.sent["gov/prices/recent.parquet"]["date"].unique().sort().to_list()
    assert len(days) == 30 and days[-2:] == ["20261230", "20270104"]
