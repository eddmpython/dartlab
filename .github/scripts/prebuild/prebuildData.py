"""CI용 scan 프리빌드 + HF 업로드.

수집 완료 후 실행되어 scan 프리빌드 데이터를 생성하고 HuggingFace에 업로드.

일일 흐름 (증분 — 기본):
  1. base seed: finance/report 는 Actions cache 우선, scan 은 알려진 산출물 직접 seed
  2. panel listing 1 회(다운로드 0) → 직전 ledger 대비 변경/삭제 종목 가림
  3. 변경 종목 panel parquet 만 다운로드 (전 92K seed 금지 = OOM/디스크 고갈 회피)
  4. buildScan(incremental=True): changes/sharesOutstanding 는 변경분만 재계산 후 기존 parquet 에
     종목 단위 머지. finance/report 는 입력이 full 캐시이므로 full 빌드.
  5. docsIndex 증분 머지 + 삭제 종목 prune + _scanBuildState 갱신
  6. HF upload_folder → dart/scan/

주간 흐름 (full — PREBUILD_FULL=1, 디스크 확보된 별도 job):
  전 종목 panel seed → buildScan(incremental=False) full 재생성 (빌더 변경/backfill drift 교정 안전망)

환경변수:
  DARTLAB_DATA_DIR: 데이터 경로 (기본: ./data)
  HF_TOKEN: HuggingFace write 토큰
  PREBUILD_TARGETS: scan (기본, 쉼표 구분 확장 가능)
  PREBUILD_FULL: "1"/"true" 면 전 종목 full 재생성 (주간 cron)
"""

import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(SCRIPT_DIR.parent))
from _hfRetry import retryHfCall  # noqa: E402
from planning.panelSnapshot import PanelSnapshot, confirmRemovals, snapshot, verifyContent  # noqa: E402
from planning.prebuildManifest import (  # noqa: E402
    categoryFileCount,
    fileDigest,
    publicationProof,
    publishOnce,
    receiptPath,
    requireScanOutputs,
    scanArtifactRelPaths,
)
from planning.prebuildPlan import DEFAULT_INCREMENTAL_DOWNLOAD_CAP, planBaseSeed, planPanelDelta  # noqa: E402

# scan 프리빌드가 읽는 입력 카테고리 SSOT — buildScan 하위 빌더의 원천.
#   finance/report → 재무·보고서 빌더, panel → changes/sharesOutstanding/docsIndex 빌더.
INPUT_CATEGORIES: tuple[str, ...] = ("finance", "report", "panel")
# 증분 사이클 base seed: finance/report(full 빌드 입력) + scan(직전 산출물 + ledger).
# panel 은 전량 seed 하지 않고 변경분만 받는다 (전 92K seed = prebuild OOM/디스크 고갈 근본원인).
BASE_SEED_CATEGORIES: tuple[str, ...] = ("finance", "report", "scan")

SCAN_OUTPUT_KEYS = (
    ("changes.parquet", "stockCode"),
    ("sharesOutstanding.parquet", "stock_code"),
    ("docsIndex.parquet", "stockCode"),
)

# 일일 증분 변경분 다운로드 상한 — 초과분은 다음 사이클로 drain (대량 변경 시 디스크/시간 폭주
# 방지, OOM 근본원인 재발 차단). 정상 일일 변경은 수십~수백이라 거의 닿지 않는다.
INCREMENTAL_DOWNLOAD_CAP = DEFAULT_INCREMENTAL_DOWNLOAD_CAP
AFFILIATE_DOCS_RELATIVE_PATH = "network/affiliateDocs.parquet"


def _isFullMode() -> bool:
    return os.environ.get("PREBUILD_FULL", "").strip().lower() in ("1", "true", "yes")


def _requiresAffiliateDocsBootstrap(dataDir: str, scanDir: str, *, incremental: bool) -> bool:
    """Return whether an incremental run must promote itself to the first full network baseline."""

    if not incremental:
        return False
    artifact = Path(dataDir) / scanDir / AFFILIATE_DOCS_RELATIVE_PATH
    from dartlab.scan.network.affiliates import isCurrentAffiliateDocsArtifact

    return not isCurrentAffiliateDocsArtifact(artifact)


def _categoryFileCount(dataDir: str, category: str) -> int:
    """Return local file count for a data category."""
    from dartlab.core.dataConfig import DATA_RELEASES

    return categoryFileCount(dataDir, category, DATA_RELEASES)


def _knownScanRelPaths() -> list[str]:
    """Return fixed scan artifacts for direct seed without HF tree listing."""
    from dartlab.core.dataConfig import DATA_RELEASES
    from dartlab.scan.builders.kr.notes import SCAN_NOTE_CONCEPTS
    from dartlab.scan.builders.kr.report.build import SCAN_API_TYPES

    noteBares = [bare for bare, _, _ in SCAN_NOTE_CONCEPTS]
    return scanArtifactRelPaths(DATA_RELEASES["scan"]["dir"], SCAN_API_TYPES, noteBares)


def _seedKnownScanArtifacts(dataDir: str, revision: str) -> tuple[int, int, float]:
    """Seed known scan outputs by direct resolve URLs, avoiding HF tree-list 429."""
    from dartlab.pipeline.seed import downloadCategoryFiles

    root = Path(dataDir)
    missing = [rel for rel in _knownScanRelPaths() if not (root / rel).exists()]
    if missing:
        downloaded, skipped404 = downloadCategoryFiles("scan", missing, dataDir=dataDir, revision=revision)
    else:
        downloaded, skipped404 = 0, 0

    downloadedBytes = sum((root / rel).stat().st_size for rel in missing if (root / rel).exists())
    total = _categoryFileCount(dataDir, "scan")
    skip = f", 404-skip {skipped404}" if skipped404 else ""
    print(
        f"[prebuild] base seed scan: 로컬 {total}개 (known 신규 {downloaded}{skip} / {downloadedBytes / 1024 / 1024:.1f}MB)"
    )
    return total, downloaded, downloadedBytes / 1024 / 1024


def _alignInputs(dataDir: str, category: str, revision: str) -> None:
    """재무와 정기보고서 캐시도 공시와 동일한 판본으로 검증한다."""
    from huggingface_hub import HfApi

    from dartlab.core.dataConfig import DATA_RELEASES, HF_REPO, repoFor
    from dartlab.pipeline.seed import downloadCategoryFiles

    if repoFor(category) != HF_REPO:
        raise RuntimeError(f"{category} 원본 저장소 불일치")
    root = Path(dataDir)
    directory = DATA_RELEASES[category]["dir"]
    remote = snapshot(HfApi(token=os.environ.get("HF_TOKEN") or None), HF_REPO, directory, revision)
    cached = {path.relative_to(root).as_posix() for path in (root / directory).glob("*.parquet")}
    extra = cached - remote.identities.keys()
    if extra:
        raise RuntimeError(f"{category} 목록에 없는 캐시 {len(extra)}개: 검증 전 사용 중단")
    needed = []
    for rel in remote.identities:
        try:
            verifyContent(root, remote, [rel])
        except (FileNotFoundError, RuntimeError):
            needed.append(rel)
    if needed:
        result = downloadCategoryFiles(category, needed, dataDir=dataDir, revision=revision)
        if result != (len(needed), 0):
            raise RuntimeError(f"{category} 고정 판본 다운로드 불완전")
        verifyContent(root, remote, needed)
    print(f"[prebuild] {category} revision={revision} verified={len(remote.identities)} refreshed={len(needed)}")


def _seedBaseInputs(dataDir: str, revision: str) -> None:
    """finance/report full inputs cache-first + scan known artifacts direct seed."""
    from dartlab.pipeline.seed import seedCategoriesFromHf

    localCounts = {cat: _categoryFileCount(dataDir, cat) for cat in ("finance", "report")}
    seedPlan = planBaseSeed(localCounts)
    for cat in seedPlan.cachedCategories:
        print(f"[prebuild] base seed {cat}: 로컬 {localCounts[cat]}개 (Actions cache 사용, HF listing skip)")

    categories = list(seedPlan.missingCategories)
    summary = seedCategoriesFromHf(categories, dataDir=dataDir) if categories else {}
    for cat, (total, new, mb) in summary.items():
        print(f"[prebuild] base seed {cat}: 로컬 {total}개 (신규 {new} / {mb:.1f}MB)")
    _seedKnownScanArtifacts(dataDir, revision)


def _seedKindAndCorpProfile(dataDir: str, revision: str) -> None:
    """KIND/dartList/corpProfile 메타를 HF 에서 로컬 캐시 위치로 seed (retryHfCall SSOT 경유).

    buildScan 이 KIND HTTP 호출 시 OfflineViolation 이므로 kindlist.yml 이 HF push 한 결과를
    오프라인 가드 아래 다운로드해 둔다. KIND와 dartList는 보강 source지만 corpProfile의
    v2 legal identity는 network 필수 입력이라 seed 직후 별도 strict gate가 검증한다.
    """
    from huggingface_hub import hf_hub_download

    from dartlab.core.dataConfig import HF_REPO

    root = Path(dataDir)
    profile = "dart/scan/corpProfile.parquet"
    seeds = [
        ("metadata/corpList.parquet", root / "kindList" / "corpList.parquet", False),
        ("metadata/dartList.parquet", root / "dartList" / "dartList.parquet", False),
        (profile, root / profile, True),
    ]
    token = os.environ.get("HF_TOKEN") or None
    for src, dst, required in seeds:
        try:
            cached = retryHfCall(
                hf_hub_download, repo_id=HF_REPO, repo_type="dataset", filename=src, token=token, revision=revision
            )
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(cached, dst)
            print(f"[prebuild] KIND seed: {src} -> {dst}")
        except Exception as exc:  # noqa: BLE001 — HF error를 local cache 보존 정책으로 변환
            if not required:
                dst.unlink(missing_ok=True)
            if required and not dst.exists():
                raise RuntimeError(f"필수 corpProfile seed 실패: {type(exc).__name__}: {exc}") from exc
            print(f"[prebuild] KIND seed skip ({src}): {type(exc).__name__}: {exc}")

    from huggingface_hub import HfApi

    # 개황은 기존 캐시를 사용하더라도 실제 파일이 이번 입력 판본과 일치해야 한다.
    entries = retryHfCall(
        HfApi(token=token).get_paths_info, HF_REPO, paths=[profile], repo_type="dataset", revision=revision
    )
    if len(entries) != 1 or entries[0].path != profile or not entries[0].lfs:
        raise RuntimeError("법인 개황 원본 판본 미확인")
    if fileDigest(root / profile) != entries[0].lfs.sha256:
        raise RuntimeError("법인 개황 입력 판본 불일치")


def _validateCorpProfileIdentity(dataDir: str) -> int:
    """Full panel seed 전에 v2 legal identity profile을 fail-fast 검증한다."""

    from dartlab.scan.builders.kr.corpProfile import _loadJurirStockMap

    profilePath = Path(dataDir) / "dart" / "scan" / "corpProfile.parquet"
    identities = _loadJurirStockMap(profilePath)
    print(f"[prebuild] corpProfile legal identity: {len(identities):,}개")
    return len(identities)


def _verifyPanelFiles(dataDir: str, expected: dict[str, int]) -> None:
    """빌더가 조회하는 입력 파일 집합과 크기를 원격 목록에 대조한다."""
    from dartlab.core.dataConfig import DATA_RELEASES

    root = Path(dataDir)
    folder = root / DATA_RELEASES["panel"]["dir"]
    actual = {p.relative_to(root).as_posix(): p.stat().st_size for p in folder.glob("*.parquet")}
    if not expected or actual != expected or any(size <= 0 for size in expected.values()):
        raise RuntimeError(f"panel 입력 불일치: 대상 {len(expected)}, 로컬 {len(actual)}")


def _verifiedBaseline(dataDir: str, revision: str) -> bool:
    """직전 발행의 갱신 기록과 증분 병합 대상이 일치할 때만 캐시를 재사용한다."""
    from dartlab.core.dataConfig import DATA_RELEASES
    from dartlab.pipeline.seed import downloadCategoryFiles
    from dartlab.scan.builders.kr.common import SCAN_BUILD_STATE_FILE

    prefix = DATA_RELEASES["scan"]["dir"]
    rel = f"{prefix}/_scanRelease.json"
    if downloadCategoryFiles("scan", [rel], dataDir=dataDir, revision=revision) != (1, 0):
        return False
    try:
        record = json.loads((Path(dataDir) / rel).read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        return False
    if not isinstance(record, dict):
        return False
    try:
        requireScanOutputs(record)
    except RuntimeError:
        return False
    if os.getenv("GITHUB_ACTIONS") == "true":
        from huggingface_hub import hf_hub_download

        from dartlab.core.dataConfig import HF_REPO

        raw = (Path(dataDir) / rel).read_bytes()
        published = publicationProof("dataPrebuild", raw)
        original = retryHfCall(hf_hub_download, repo_id=HF_REPO, repo_type="dataset", filename=rel, revision=published)
        if Path(original).read_bytes() != raw:
            raise RuntimeError("증분 기준과 독립 발행 판본 불일치")
    outputs = record["outputs"]
    for name in [SCAN_BUILD_STATE_FILE, *(name for name, _ in SCAN_OUTPUT_KEYS), AFFILIATE_DOCS_RELATIVE_PATH]:
        path = Path(dataDir) / prefix / name
        if not path.is_file() or fileDigest(path) != outputs.get(name):
            return False
    return True


def _panelSnapshot() -> PanelSnapshot:
    """발행과 공시 입력이 공유하는 저장소에서 하나의 원본 판본을 선택한다."""
    from huggingface_hub import HfApi

    from dartlab.core.dataConfig import DATA_RELEASES, HF_REPO, repoFor

    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    if repoFor("panel") != HF_REPO:
        raise RuntimeError("panel 전용 저장소는 별도 판본 확인 필요")
    revision = retryHfCall(api.dataset_info, HF_REPO, expand=["sha"]).sha
    return snapshot(api, HF_REPO, DATA_RELEASES["panel"]["dir"], revision)


def _downloadPanels(dataDir: str, panel: PanelSnapshot, paths: list[str]) -> None:
    """고정 판본에서 지정한 파일을 조회하고 파일명, 크기와 실제 내용을 모두 확인한다."""
    from dartlab.pipeline.seed import downloadCategoryFiles

    downloaded, skipped = downloadCategoryFiles("panel", paths, dataDir=dataDir, revision=panel.revision)
    if skipped or downloaded != len(paths):
        raise RuntimeError(f"panel 다운로드 불완전: 대상 {len(paths)}, 완료 {downloaded}, 404 {skipped}")
    _verifyPanelFiles(dataDir, {rel: panel.sizes[rel] for rel in paths})
    verifyContent(Path(dataDir), panel, paths)


def _prepareIncrementalPanel(dataDir: str, panel: PanelSnapshot) -> tuple[list[str], list[str], dict[str, int | str]]:
    """크기만 있는 구형 기록은 모든 항목을 재검증하고 완전한 판본만 반환한다."""
    from huggingface_hub import HfApi

    from dartlab.core.dataConfig import HF_REPO
    from dartlab.scan.builders.kr.common import loadScanBuildState

    prior = loadScanBuildState()
    if not panel.identities:
        raise RuntimeError("원격 panel 목록 미확인")
    plan = planPanelDelta(prior, panel.identities, cap=INCREMENTAL_DOWNLOAD_CAP)
    if plan.bootstrap or plan.capped:
        raise RuntimeError("panel 갱신 기준 부재 또는 증분 한도 초과: 전체 재구축 필요")
    if plan.removedRel:
        api = HfApi(token=os.environ.get("HF_TOKEN") or None)
        confirmRemovals(api, HF_REPO, panel, plan.removedRel)
    if plan.processRel:
        _downloadPanels(dataDir, panel, list(plan.processRel))
    return list(plan.changedCodes), list(plan.removedCodes), plan.newState


def _checkDataReady(dataDir: str) -> dict[str, int]:
    """INPUT_CATEGORIES 입력 캐시 존재 여부 확인. 카테고리별 파일 수 반환.

    증분 모드에서 panel 수 = '변경 종목 수' (0 허용)이다.
    """
    from dartlab.core.dataConfig import DATA_RELEASES

    counts = {}
    for cat in INPUT_CATEGORIES:
        catDir = Path(dataDir) / DATA_RELEASES[cat]["dir"]
        n = len(list(catDir.glob("*.parquet"))) if catDir.exists() else 0
        counts[cat] = n
    return counts


def _validateInputCoverage(counts: dict[str, int], *, incremental: bool) -> None:
    """prebuild 입력 coverage 검증.

    full 모드: panel 은 changes/sharesOutstanding/docsIndex 의 source 이자 회사 enum 이므로 필수.
    증분 모드: panel 로컬 수 = 변경 종목 수라 0 도 정상. finance/report 존재로 충분하며,
    finance 산출 검증은 빌드 후 _validateFinanceParquet 가 담당.
    """
    if all(v == 0 for v in counts.values()):
        print("[prebuild] ❌ 입력 데이터가 전부 0개 — base seed 실패 또는 빈 dataset")
        sys.exit(1)

    if incremental:
        return

    panelCount = counts.get("panel", 0)
    if panelCount <= 0:
        print("[prebuild] ❌ panel 입력 0개 — changes/sharesOutstanding/docsIndex 빌드 불가")
        sys.exit(1)

    sourceCount = max(counts.get("finance", 0), counts.get("report", 0))
    if sourceCount >= 100:
        minPanelCount = max(1, int(sourceCount * 0.5))
        if panelCount < minPanelCount:
            print(
                f"[prebuild] ❌ panel coverage 부족: panel={panelCount}, "
                f"finance/report 기준={sourceCount}, 최소={minPanelCount}"
            )
            sys.exit(1)


def _buildScan(
    dataDir: str,
    *,
    incremental: bool,
    changedCodes: list[str],
    removedCodes: list[str],
) -> dict[str, Path | list[Path] | None]:
    """scan 프리빌드 실행 (incremental=True 면 panel 빌더는 변경분만 재계산·머지)."""
    from dartlab.scan.builders.kr import buildScan

    return buildScan(
        sinceYear=2021,
        reportSinceYear=2016,
        verbose=True,
        incremental=incremental,
        changedCodes=changedCodes,
        removedCodes=removedCodes,
    )


def _buildDocsIndex(dataDir: str, *, incremental: bool) -> Path:
    """공시 색인을 생성한다. 실패하면 변경 이력 저장과 발행을 중단한다.

    Args:
        dataDir: 데이터 디렉토리.
        incremental: True 면 변경 종목 행을 기존 docsIndex 에 머지.

    Returns:
        산출 parquet 경로.

    Raises:
        FileNotFoundError: 입력 패널이 없는 경우.
        RuntimeError: 추출 결과가 없거나 메모리 한도를 초과한 경우.

    Example:
        >>> _buildDocsIndex("./data", incremental=False)  # doctest: +SKIP
    """
    from dartlab.scan.builders.kr.docs.index import buildDocsIndex

    return buildDocsIndex(sinceYear=2016, batchSize=100, verbose=True, incremental=incremental)


def _pruneRemovedCodes(removedCodes: list[str]) -> None:
    """상장폐지 등으로 사라진 종목 행을 scan 산출물에서 제거 (다운로드 불요)."""
    if not removedCodes:
        return
    from dartlab.scan.builders.kr.common import pruneScanCodes, scanDir

    sd = scanDir()
    for fname, key in SCAN_OUTPUT_KEYS:
        removed = pruneScanCodes(sd / fname, removedCodes, key=key)
        if removed:
            print(f"[prebuild] prune {fname}: {removed}행 제거 ({len(removedCodes)}종목 삭제)")


def _verifyReceiptCoverage(root: Path, panel: PanelSnapshot, changed: list[str]) -> None:
    """발행 전 종목 집합과 재처리한 종목별 접수번호·행 수를 원본과 양방향 대조한다."""
    import polars as pl

    from dartlab.core.dataConfig import DATA_RELEASES

    index = root / DATA_RELEASES["scan"]["dir"] / "docsIndex.parquet"
    counts = pl.scan_parquet(index).group_by("stockCode", "docId").len().collect(engine="streaming")
    expected = {Path(rel).stem for rel in panel.sizes}
    observed = set(counts["stockCode"].unique())
    if observed != expected:
        raise RuntimeError(f"색인 종목 누락 {len(expected - observed)}, 추가 {len(observed - expected)}")
    if not changed:
        return
    byCode = counts.partition_by("stockCode", as_dict=True)
    for code in changed:
        source = root / DATA_RELEASES["panel"]["dir"] / f"{code}.parquet"
        original = (
            pl.scan_parquet(source)
            .filter(pl.col("period").str.slice(0, 4).cast(pl.Int32, strict=False) >= 2016)
            .group_by("rceptNo")
            .len()
            .collect(engine="streaming")
        )
        indexed = byCode[(code,)].select("docId", "len")
        if dict(original.iter_rows()) != dict(indexed.iter_rows()):
            raise RuntimeError(f"색인 접수번호별 행 수 불일치: {code}")


def _publicationParent(api, repo: str, revision: str) -> str:
    """발행 전후에 다른 작업이 진행되면 입력과 산출물의 트리 전체를 대조한다."""
    from dartlab.core.dataConfig import DATA_RELEASES

    head = retryHfCall(api.dataset_info, repo, expand=["sha"]).sha
    if head == revision:
        return revision
    paths = ["metadata", *(DATA_RELEASES[key]["dir"] for key in ("panel", "finance", "report", "scan"))]

    def trees(ref):
        entries = retryHfCall(api.get_paths_info, repo, paths=paths, repo_type="dataset", revision=ref)
        ids = {entry.path: entry.tree_id for entry in entries}
        if set(ids) != set(paths) or len(entries) != len(paths) or not all(ids.values()):
            raise RuntimeError("발행 판본의 원본 목록 불완전")
        return ids

    def scanFiles(ref):
        root = DATA_RELEASES["scan"]["dir"]
        rows = retryHfCall(
            lambda: list(
                api.list_repo_tree(repo_id=repo, repo_type="dataset", path_in_repo=root, revision=ref, recursive=True)
            )
        )
        files = {row.path: row.blob_id for row in rows if hasattr(row, "blob_id")}
        if not files.get(f"{root}/_scanRelease.json") or not all(files.values()):
            raise RuntimeError("공시 파일 목록 불완전")
        return files

    if not head:
        raise RuntimeError("발행 기준 판본 미확인")
    before, after = trees(revision), trees(head)
    changed = {name for name in paths if before[name] != after[name]}
    if changed == {DATA_RELEASES["scan"]["dir"]}:
        original, current = scanFiles(revision), scanFiles(head)
        differences = {name for name in original.keys() | current.keys() if original.get(name) != current.get(name)}
        # 법인 개황은 입력이다. 독립된 가치평가 발행만 공시 계산과 무관하다.
        root = DATA_RELEASES["scan"]["dir"]
        allowed = {f"{root}/valuation.parquet", f"{root}/{receiptPath('valuation.parquet')}"}
        if differences and differences <= allowed and allowed <= current.keys():
            return head
    if changed:
        raise RuntimeError("원본 또는 scan 변경: 발행 판본 확인 필요")
    print(f"::notice::DART 원본과 scan 트리 일치 base={revision} head={head}")
    return head


def _uploadScan(dataDir: str, revision: str) -> None:
    """scan 결과를 HuggingFace에 업로드 (_scanBuildState.json 포함)."""
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise RuntimeError("scan 발행 권한을 확인할 수 없습니다.")
        print("[prebuild] HF_TOKEN 없음 → 업로드 스킵")
        return

    from huggingface_hub import HfApi

    from dartlab.core.dataConfig import DATA_RELEASES, HF_REPO

    scanDir = Path(dataDir) / DATA_RELEASES["scan"]["dir"]
    api = HfApi(token=token)
    dirPath = DATA_RELEASES["scan"]["dir"]
    expected = {Path(rel).relative_to(dirPath).as_posix() for rel in _knownScanRelPaths()}
    paths = {name: scanDir / name for name in sorted(expected)}
    if missing := [name for name, path in paths.items() if not path.is_file() or not path.stat().st_size]:
        raise RuntimeError(f"필수 발행 항목 누락: {missing}")

    run = os.environ.get("GITHUB_RUN_ID", "local") + "." + os.environ.get("GITHUB_RUN_ATTEMPT", "1")
    outputs = {name: fileDigest(path) for name, path in paths.items()}
    inputs = {"corpProfile.parquet": fileDigest(scanDir / "corpProfile.parquet")}
    manifest = scanDir / "_scanRelease.json"
    baseline = run if _isFullMode() else None
    if not baseline and manifest.exists():
        baseline = json.loads(manifest.read_text(encoding="utf-8")).get("fullRun")
    release = {
        "version": 2,
        "run": run,
        "revision": revision,
        "inputs": inputs,
        "outputs": outputs,
        "fullRun": baseline,
    }
    requireScanOutputs(release)
    record = json.dumps(release, sort_keys=True)
    manifest.write_text(record, encoding="utf-8")
    title = f"prebuild scan {run} {hashlib.sha256(record.encode()).hexdigest()}"
    parent = _publicationParent(api, HF_REPO, revision)
    published = publishOnce(
        api,
        HF_REPO,
        title,
        lambda: api.upload_folder(
            repo_id=HF_REPO,
            repo_type="dataset",
            folder_path=str(scanDir),
            allow_patterns=[*outputs, manifest.name],
            path_in_repo=dirPath,
            commit_message=title,
            parent_commit=parent,
        ),
    )

    print(f"[prebuild] HF 발행 확인: {published}")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::notice::DART 발행 run={run} full={baseline} source={revision} published={published}")
        print(f"::notice::DART scan run={run} digest={hashlib.sha256(record.encode()).hexdigest()}")
    _publicationParent(api, HF_REPO, published)


def _validateFinanceParquet(dataDir: str, sourceFileCount: int) -> None:
    """프리빌드 finance.parquet 품질 검증.

    원본 finance 파일 수 대비 프리빌드 종목 수가 50% 미만이면 에러로 빌드 실패 처리.
    """
    from dartlab.core.dataConfig import DATA_RELEASES

    scanDir = Path(dataDir) / DATA_RELEASES["scan"]["dir"]
    fp = scanDir / "finance.parquet"
    if not fp.exists():
        # 원본 finance 가 있었는데 프리빌드 산출이 없으면 = seed/빌드 실패(부분 scan 을 HF 에 올릴 위험).
        if sourceFileCount > 0:
            print(
                f"[prebuild] ❌ 원본 finance {sourceFileCount}종목인데 프리빌드 finance.parquet 미생성 — seed/빌드 실패"
            )
            sys.exit(1)
        print("[prebuild] finance.parquet 없음 (원본도 0) → 검증 스킵")
        return

    import polars as pl

    df = pl.read_parquet(str(fp))
    scCol = "stockCode" if "stockCode" in df.columns else "stock_code"
    prebuildStocks = df.select(scCol).unique().height
    ratio = prebuildStocks / sourceFileCount if sourceFileCount > 0 else 0

    print(f"[prebuild] 품질: 원본 {sourceFileCount}종목, 프리빌드 {prebuildStocks}종목 ({ratio:.0%})")

    if ratio < 0.5:
        print(f"[prebuild] ❌ 커버리지 {ratio:.0%} < 50% — 캐시가 stale한 것으로 판단")
        sys.exit(1)


def main():
    # prebuild = offline only. 외부 API 호출은 sync 단계 책임 — 가드로 강제.
    # HF dataset 다운로드는 default allow.
    from dartlab.core.dataConfig import DATA_RELEASES
    from dartlab.core.offlineGuard import enforceOffline
    from dartlab.scan.builders.kr.common import saveScanBuildState

    enforceOffline()

    if "DARTLAB_DATA_DIR" not in os.environ:
        os.environ["DARTLAB_DATA_DIR"] = os.path.join(os.getcwd(), "data")
    dataDir = os.environ["DARTLAB_DATA_DIR"]
    os.makedirs(dataDir, exist_ok=True)

    targets = os.environ.get("PREBUILD_TARGETS", "scan").split(",")
    fullMode = _isFullMode()
    incremental = not fullMode
    print(f"[prebuild] targets={targets} dataDir={dataDir} mode={'full' if fullMode else 'incremental'}")

    # panel 로컬 dir 보장 (증분 0-change 사이클에서도 빌더 glob 이 FileNotFoundError 안 나게)
    (Path(dataDir) / DATA_RELEASES["panel"]["dir"]).mkdir(parents=True, exist_ok=True)

    # 1단계: base seed (finance/report full + scan 직전 산출물/ledger) + KIND/corpProfile 메타
    panel = _panelSnapshot()
    for category in ("finance", "report"):
        _alignInputs(dataDir, category, panel.revision)
    _seedBaseInputs(dataDir, panel.revision)
    if _requiresAffiliateDocsBootstrap(dataDir, DATA_RELEASES["scan"]["dir"], incremental=incremental) or (
        incremental and not _verifiedBaseline(dataDir, panel.revision)
    ):
        fullMode = True
        incremental = False
        os.environ["PREBUILD_FULL"] = "1"
        print("[prebuild] 증분 기준 미확인: 전체 재구축 실행")
    _seedKindAndCorpProfile(dataDir, panel.revision)
    if "scan" in targets:
        _validateCorpProfileIdentity(dataDir)

    # 2단계: panel 변경 감지 (증분) 또는 전량 seed (full)
    if fullMode:
        from dartlab.scan.builders.kr.common import loadScanBuildState

        prior = loadScanBuildState()
        removed = tuple(sorted(prior.keys() - panel.identities.keys()))
        if removed:
            from huggingface_hub import HfApi

            from dartlab.core.dataConfig import HF_REPO

            confirmRemovals(HfApi(token=os.environ.get("HF_TOKEN") or None), HF_REPO, panel, removed)
        _downloadPanels(dataDir, panel, sorted(panel.identities))
        remoteState: dict[str, int | str] = dict(panel.identities)
        changedCodes, removedCodes = [], []
    else:
        changedCodes, removedCodes, remoteState = _prepareIncrementalPanel(dataDir, panel)
        print(f"[prebuild] 증분: 변경 {len(changedCodes)}종목 · 삭제 {len(removedCodes)}종목")

    counts = _checkDataReady(dataDir)
    print("[prebuild] 캐시: " + " ".join(f"{k}={v}" for k, v in counts.items()))
    _validateInputCoverage(counts, incremental=incremental)

    # 3단계: scan 프리빌드 (외부 API 호출 0)
    if "scan" in targets:
        start = time.time()
        results = _buildScan(
            dataDir,
            incremental=incremental,
            changedCodes=changedCodes,
            removedCodes=removedCodes,
        )
        elapsed = time.time() - start
        print(f"[prebuild] scan 빌드 완료: {elapsed:.0f}초")

        # 3.5단계: docsIndex (panel 섹션) — 증분이면 변경분 머지, full 이면 전체.
        #   증분 0-change 사이클은 panel 로컬 0 → buildDocsIndex 가 안전히 skip(직전 산출 보존).
        if fullMode or changedCodes:
            results["docsIndex"] = _buildDocsIndex(dataDir, incremental=incremental)

        # 3.6단계: 삭제 종목 prune (증분 전용)
        _pruneRemovedCodes(removedCodes)

        rebuilt = [Path(rel).stem for rel in panel.sizes] if fullMode else changedCodes
        _verifyReceiptCoverage(Path(dataDir), panel, rebuilt)
        # 재무 자료 검증 실패 시 다음 실행의 갱신 기준을 유지한다.
        _validateFinanceParquet(dataDir, counts["finance"])
        saveScanBuildState(remoteState)
        print(f"[prebuild] ledger 갱신: panel {len(remoteState)}개")

        # 4단계: HF 업로드
        _uploadScan(dataDir, panel.revision)
        _writeSummary(counts, results, elapsed, fullMode=fullMode)
    else:
        print("[prebuild] scan이 targets에 없음 → 스킵")
        _writeSummary(counts, None, 0, fullMode=fullMode)


def _writeSummary(
    counts: dict[str, int],
    results: dict | None,
    elapsed: float,
    *,
    fullMode: bool,
) -> None:
    """GitHub Actions step summary 작성."""
    summaryPath = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summaryPath:
        return

    dataDir = os.environ.get("DARTLAB_DATA_DIR", "./data")

    with open(summaryPath, "a", encoding="utf-8") as f:
        f.write("## Scan Prebuild\n\n")
        f.write(f"| 모드 | {'full' if fullMode else 'incremental'} |\n|------|----|\n")
        for cat, n in counts.items():
            label = f"{cat} 캐시" if cat != "panel" or fullMode else "panel 변경분"
            f.write(f"| {label} | {n}개 |\n")
        f.write(f"| 소요 시간 | {elapsed:.0f}초 |\n")

        if results:
            from dartlab.core.dataConfig import DATA_RELEASES

            scanDir = Path(dataDir) / DATA_RELEASES["scan"]["dir"]
            if scanDir.exists():
                totalMb = sum(p.stat().st_size for p in scanDir.rglob("*.parquet")) / 1024 / 1024
                fileCount = len(list(scanDir.rglob("*.parquet")))
                f.write(f"| scan 파일 | {fileCount}개 |\n")
                f.write(f"| scan 크기 | {totalMb:.1f}MB |\n")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # 외부 예외 메시지에는 서명된 주소가 포함될 수 있어 단계와 형식만 노출한다.
        import traceback

        frames = [frame.name for frame in traceback.extract_tb(exc.__traceback__) if frame.filename == __file__]
        status = getattr(getattr(exc, "response", None), "status_code", None)
        print(f"::error::DART 사전 계산 실패 {'/'.join(frames)} {type(exc).__name__} HTTP={status}", flush=True)
        raise
