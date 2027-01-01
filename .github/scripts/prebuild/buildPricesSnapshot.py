"""gov/prices date 샤드 → landing/map/prices-snapshot.json (터미널·scan·companyLive 시세 스냅샷).

소비처(landing)가 부팅 시 1파일로 읽는 전종목 시세 요약. 원천은 매 영업일 cron 이
upsert 하는 ``gov/prices/date/{YYYY}.parquet`` (KRX raw schema) — 본 스크립트는 그
레이아웃 파생일 뿐 외부 API 호출 0 (prebuild offline 규약). 행 계산과 발행 전 검사는 미국과 같은
``dartlab.pipeline.priceSnapshot`` 을 쓴다.

출력 shape (schemaVersion 1 — 기존 소비처 ``types.ts PriceRow`` 와 동일)::

    {
      "schemaVersion": 1,
      "builtAt": "2026-06-12T05:00:00+00:00",
      "lookbackDays": 400,
      "count": 2555,
      "data": {
        "005930": {
          "currentPrice": 60400.0, "marketCap": 3.6e14,
          "return1m": 1.2, "return3m": -3.4, "return1y": 11.0,
          "volatility1y": 22.19, "week52High": 71400.0, "week52Low": 55600.0,
          "volumeAvg30d": 66554, "foreignPct": null, "beta": null,
          "priceUpdated": "20260611"
        }, ...
      }
    }

실행::

    uv run python -X utf8 .github/scripts/prebuild/buildPricesSnapshot.py [--skip-upload]
    # ~20초, <500MB. HF_TOKEN 필요 (업로드 시).

wiring: buildGovPriceData.yml daily 분기 마지막 스텝 — date 샤드 upsert 직후 같은
러너 로컬 캐시(data/gov/prices/date)를 재사용해 HF 재다운로드 0.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from _hfRetry import retryHfCall  # noqa: E402

from dartlab.pipeline.priceSnapshot import checkSnapshot, snapshotRow  # noqa: E402

HF_REPO = "eddmpython/dartlab-data"
PATH_IN_REPO = "landing/map/prices-snapshot.json"
OUT_LOCAL = ROOT / "landing" / "static" / "map" / "prices-snapshot.json"
LOOKBACK_DAYS = 400  # 달력일 — return1y(252거래일) + 휴장 버퍼
LOCAL_DATE_DIR = ROOT / "data" / "gov" / "prices" / "date"


def _env(name: str) -> str:
    """환경변수 우선, 없으면 repo 루트 .env 직독."""
    val = os.environ.get(name, "").strip()
    if val:
        return val
    envPath = ROOT / ".env"
    if envPath.exists():
        m = dict(re.findall(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", envPath.read_text(encoding="utf-8"), re.M))
        return m.get(name, "").strip().strip('"').strip("'")
    return ""


def _loadYearShard(year: int) -> pl.DataFrame | None:
    """date 샤드 1개 — 과거 연도는 로컬 캐시 우선(불변), 현재 연도는 로컬+HF 병합.

    러너는 actions/cache 가 방금 upsert 한 파일이라 로컬=최신이지만, 운영자 로컬의
    data/ 는 며칠 묵을 수 있다(6/11 누락 실측). 현재 연도만 HF 와 dedup-merge 해
    어느 환경에서든 둘 중 신선한 쪽이 이긴다 (buildGovData upsert 와 동일 규약).
    """
    local = LOCAL_DATE_DIR / f"{year}.parquet"
    localDf = pl.read_parquet(local) if local.exists() else None
    if localDf is not None and year < date.today().year:
        return localDf
    cached = _published(f"gov/prices/date/{year}.parquet")
    if cached is None:
        print(f"[snapshot] {year} 연도 파일이 아직 발행되지 않았습니다")
        return localDf
    hfDf = pl.read_parquet(cached)
    if localDf is None or localDf.is_empty():
        return hfDf
    return pl.concat([localDf, hfDf], how="diagonal_relaxed").unique(subset=["BAS_DD", "ISU_CD"], keep="last")


def _published(filename: str) -> str | None:
    """HF 발행 파일을 받아 로컬 경로를 반환한다. 발행된 적이 없으면(404) None, 그 밖의 실패는 올린다."""
    from huggingface_hub import hf_hub_download
    from huggingface_hub.errors import EntryNotFoundError

    try:
        return retryHfCall(
            hf_hub_download,
            repo_id=HF_REPO,
            repo_type="dataset",
            filename=filename,
            token=_env("HF_TOKEN") or None,
            # Windows 비심링크 열화 캐시가 같은 ref 의 옛 blob 을 재서빙(6/11 누락 실측) — 신선도가
            # 본 스크립트의 존재 이유라 강제 재다운로드. 러너는 로컬 캐시 우선이라 이 경로 자체가 드묾.
            force_download=True,
        )
    except EntryNotFoundError:
        return None


def _previousRows() -> dict[str, dict]:
    """직전 발행본의 행. 첫 발행이면 비어 있다."""
    path = _published(PATH_IN_REPO)
    return {} if path is None else json.loads(Path(path).read_text(encoding="utf-8"))["data"]


def loadWindow(asOf: date) -> pl.DataFrame:
    """최근 LOOKBACK_DAYS 달력일 전종목 일별 시세. 분할·병합·감자·권리락 이전 가격은 현재 기준으로 맞춘다."""
    from dartlab.gather.transforms.adjustPrice import applyAdjustment, detectEventsFromPrices

    cutoff = (asOf - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
    frames: list[pl.DataFrame] = []
    for year in range(int(cutoff[:4]), asOf.year + 1):
        df = _loadYearShard(year)
        if df is not None and not df.is_empty():
            frames.append(df)
            print(f"[snapshot] {year}: {df.height}행")
    if not frames:
        raise SystemExit("[snapshot] date 샤드 0건 — 원천 부재")
    numeric = ["TDD_CLSPRC", "TDD_HGPRC", "TDD_LWPRC", "ACC_TRDVOL", "MKTCAP", "FLUC_RT"]
    # ISU_CD: 'A'+코드와 코드 단독이 섞여 있다. 'A'를 제거하고 숫자로 시작하는 6자리 코드만 남긴다.
    # 2024년 이후 상장사는 0001A0처럼 영문이 들어간 코드를 받는다(buildGovData와 같은 기준).
    raw = (
        pl.concat(frames, how="diagonal_relaxed")
        .select("BAS_DD", pl.col("ISU_CD").cast(pl.Utf8).str.replace(r"^A", ""), *numeric)
        .with_columns(pl.col(numeric).cast(pl.Float64, strict=False))
        .filter(
            pl.col("ISU_CD").str.contains(r"^\d[0-9A-Z]{5}$")
            & (pl.col("BAS_DD") >= cutoff)
            & (pl.col("TDD_CLSPRC") > 0)
        )
        .unique(subset=["BAS_DD", "ISU_CD"], keep="last")
        .sort(["ISU_CD", "BAS_DD"])
    )
    return applyAdjustment(raw, detectEventsFromPrices(raw)).with_columns(
        pl.col("TDD_CLSPRC", "TDD_HGPRC", "TDD_LWPRC").round(2), pl.col("ACC_TRDVOL") / pl.col("splitFactor")
    )


def buildRows(window: pl.DataFrame) -> dict[str, dict]:
    """종목별 시세 요약 — 2,500여 그룹 Python 루프 (행수 ~70만, 수 초).

    일별 자료에는 거래가 없는 종목도 매일 들어 있으므로, 최근 일주일 동안 없는 종목은 상장폐지된 것이다. 마지막 며칠의
    정리매매 수익률이 현재 수익률로 집계되지 않도록 제외한다.
    """
    latest = datetime.strptime(window["BAS_DD"].max(), "%Y%m%d")
    listed = (latest - timedelta(days=7)).strftime("%Y%m%d")
    return {
        str(code): snapshotRow(
            grp["TDD_CLSPRC"].to_list(),
            grp["TDD_HGPRC"].to_list(),
            grp["TDD_LWPRC"].to_list(),
            grp["ACC_TRDVOL"].to_list(),
            lastDate=str(grp["BAS_DD"][-1]),
            marketCap=grp["MKTCAP"][-1],
        )
        for (code,), grp in window.partition_by("ISU_CD", as_dict=True).items()
        if grp["BAS_DD"][-1] >= listed
    }


def main() -> None:
    # prebuild = offline only (HF 다운로드/업로드만 — offlineGuard 기본 허용 호스트).
    from dartlab.core.offlineGuard import enforceOffline

    enforceOffline()

    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-upload", action="store_true", help="로컬 JSON 만 생성 (검증용)")
    args = parser.parse_args()

    today = date.today()
    window = loadWindow(today)
    data = buildRows(window)
    latest = max((r["priceUpdated"] for r in data.values()), default="")
    payload = {
        "schemaVersion": 1,
        "builtAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lookbackDays": LOOKBACK_DAYS,
        "count": len(data),
        "data": data,
    }
    OUT_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    OUT_LOCAL.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"[snapshot] {len(data)}종목, 최신 {latest} → {OUT_LOCAL} ({OUT_LOCAL.stat().st_size / 1e6:.1f}MB)")

    problems = checkSnapshot(data, today=today, previous=_previousRows())
    if problems:
        raise SystemExit(f"[snapshot] 발행하지 않습니다: {' / '.join(problems)}")
    if args.skip_upload:
        return
    token = _env("HF_TOKEN")
    if not token:
        raise SystemExit("[snapshot] HF_TOKEN 없음 — 업로드 불가 (--skip-upload 로 로컬만 생성 가능)")
    from huggingface_hub import HfApi

    retryHfCall(
        HfApi(token=token).upload_file,
        path_or_fileobj=str(OUT_LOCAL),
        path_in_repo=PATH_IN_REPO,
        repo_id=HF_REPO,
        repo_type="dataset",
        commit_message=f"갱신: prices-snapshot {latest} ({len(data)}종목)",
    )
    print(f"[snapshot] HF 업로드 완료 → {PATH_IN_REPO}")


if __name__ == "__main__":
    main()
