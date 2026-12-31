"""CI 용 valuation snapshot 프리빌드 + HF 업로드.

매일 장 마감 이후 (KST 04:00, UTC 19:00) GH Actions cron 으로 실행된다.
네이버 API 로 전종목 시세·밸류에이션 raw 데이터를 수집해 `dart/scan/valuation.parquet`
을 생성하고 HuggingFace 에 업로드한다. 실패 시 기존 parquet 은 그대로 유지된다.

흐름:
  1. `dartlab.scan.builders.kr.buildValuation()` 호출
  2. 생성된 parquet 검증 (0건 / 55% 미만 → 기존 유지)
  3. HF upload_file → `dart/scan/valuation.parquet`

환경변수:
  DARTLAB_DATA_DIR : 데이터 경로 (기본: ./data)
  HF_TOKEN         : HuggingFace write 토큰
"""

import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prebuild"))
from planning.prebuildManifest import publishSnapshot  # noqa: E402


def _build(dataDir: str) -> Path | None:
    """`buildValuation()` 실행. parquet 경로 반환 (실패면 None)."""
    from dartlab.scan.builders.kr import buildValuation

    return buildValuation(verbose=True)


def _revision() -> str | None:
    if not os.environ.get("HF_TOKEN"):
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise RuntimeError("가치평가 발행 권한 미확인")
        return None
    from huggingface_hub import HfApi

    from dartlab.core.dataConfig import HF_REPO
    from dartlab.core.hfRetry import retryHfCall

    return retryHfCall(HfApi().dataset_info, HF_REPO, expand=["sha"]).sha


def _writeSummary(parquet: Path | None, elapsed: float) -> None:
    summaryPath = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summaryPath:
        return
    with open(summaryPath, "a", encoding="utf-8") as f:
        f.write("## Valuation Snapshot\n\n")
        f.write("| 항목 | 값 |\n|------|----|\n")
        if parquet and parquet.exists():
            import polars as pl

            df = pl.read_parquet(str(parquet))
            sizeMb = parquet.stat().st_size / 1024 / 1024
            f.write(f"| 종목 수 | {df.height} |\n")
            f.write(f"| 파일 크기 | {sizeMb:.1f} MB |\n")
            if "snapshotAt" in df.columns and df.height > 0:
                f.write(f"| 수집 시각 | {df['snapshotAt'][0]} UTC |\n")
        else:
            f.write("| 결과 | 생성 실패 (기존 parquet 유지) |\n")
        f.write(f"| 소요 시간 | {elapsed:.0f}초 |\n")


def main() -> int:
    if "DARTLAB_DATA_DIR" not in os.environ:
        os.environ["DARTLAB_DATA_DIR"] = os.path.join(os.getcwd(), "data")
    dataDir = os.environ["DARTLAB_DATA_DIR"]
    os.makedirs(dataDir, exist_ok=True)

    print(f"[valuation] dataDir={dataDir}")

    revision = _revision()
    start = time.time()
    parquet = _build(dataDir)
    elapsed = time.time() - start

    if parquet is None:
        print(f"[valuation] 빌드 또는 품질 검사 실패 ({elapsed:.0f}s). 기존 발행본 유지")
        _writeSummary(None, elapsed)
        return 1

    if revision is not None:
        publishSnapshot(parquet, revision)
    _writeSummary(parquet, elapsed)
    return 0


if __name__ == "__main__":
    sys.exit(main())
