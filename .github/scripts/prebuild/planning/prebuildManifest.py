"""발행 담당별 출력 목록과 단일 커밋 확인 절차."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

SCAN_BASE_ARTIFACTS: tuple[str, ...] = (
    "changes.parquet",
    "finance.parquet",
    "finance-lite.parquet",
    "sharesOutstanding.parquet",
    "network/affiliateDocs.parquet",
    "salesByProduct.parquet",
    "narrativeMetrics.parquet",
    "docsIndex.parquet",
    "_scanBuildState.json",
)


def categoryFileCount(dataDir: str, category: str, dataReleases: Mapping[str, Mapping[str, str]]) -> int:
    """Return local file count for a released data category."""
    catDir = Path(dataDir) / dataReleases[category]["dir"]
    return sum(1 for p in catDir.rglob("*") if p.is_file()) if catDir.exists() else 0


def scanArtifactRelPaths(scanDir: str, reportApiTypes: Sequence[str], noteConcepts: Sequence[str] = ()) -> list[str]:
    """Return fixed scan artifact paths without opening HF tree listing.

    note/{concept}.parquet 도 base-seed 대상에 포함해 incremental 사이클이 주석 횡단면을 HF 에서
    직접 seed 하게 한다 (note 축이 조용히 DARK 로 회귀하는 것을 방지). 404 는 seed 단계가 관대 처리.
    """
    rels = [f"{scanDir}/{name}" for name in SCAN_BASE_ARTIFACTS]
    rels.extend(f"{scanDir}/report/{apiType}.parquet" for apiType in reportApiTypes)
    rels.extend(f"{scanDir}/note/{concept}.parquet" for concept in noteConcepts)
    return rels


INDEPENDENT = {
    "valuation.parquet": "valuationSnapshot",
    "corpProfile.parquet": "kindlist",
}


def receiptPath(name: str) -> str:
    return f"_{INDEPENDENT[name]}Release.json"


def requireScanOutputs(record: dict) -> None:
    """검증 기준은 생산자가 제출한 목록과 독립적이다. 구형 기록은 발행 당시 기준을 적용한다."""
    outputs = record.get("outputs")
    required = set(SCAN_BASE_ARTIFACTS)
    if record.get("version") == 2:
        inputs = record.get("inputs", {})
        if not isinstance(inputs, dict) or not inputs.get("corpProfile.parquet"):
            raise RuntimeError("법인 개황 입력 근거 누락")
        if not isinstance(outputs, dict) or outputs.keys() & INDEPENDENT.keys():
            raise RuntimeError("발행 담당 범위 불일치")
    elif "version" in record:
        raise RuntimeError("발행 규격 미확인")
    else:
        required.update(INDEPENDENT)
    if not isinstance(outputs, dict) or not required <= outputs.keys() or not all(outputs.values()):
        raise RuntimeError("필수 발행 항목 누락")


def _repoApi(path: str):
    return json.loads(subprocess.check_output(["gh", "api", "repos/eddmpython/dartlab/" + path], timeout=25))


def publicationProof(owner: str, raw: bytes, api=_repoApi) -> str:
    """데이터 저장소와 별도로 해당 워크플로 시도의 발행 판본과 기록 원문을 확인한다."""
    record = json.loads(raw)
    identity = record.get("run", "")
    if not re.fullmatch(r"[1-9][0-9]*\.[1-9][0-9]*", identity):
        raise RuntimeError("발행 실행 번호 불일치")
    number, attempt = identity.split(".")
    resource = f"actions/runs/{number}/attempts/{attempt}"
    run = api(resource)
    if (
        run["repository"]["full_name"] != "eddmpython/dartlab"
        or run["head_branch"] != "master"
        or run["event"] not in {"workflow_dispatch", "schedule", "workflow_run"}
        or run["path"] != f".github/workflows/{owner}.yml"
        or (str(run["id"]), str(run["run_attempt"])) != (number, attempt)
    ):
        raise RuntimeError("발행 작업 또는 시도 번호 불일치")
    notices = []
    response = api(resource + "/jobs?per_page=100")
    if response["total_count"] != len(response["jobs"]):
        raise RuntimeError("발행 작업 목록 불완전")
    for job in response["jobs"]:
        if job["conclusion"] == "skipped":
            continue
        notes = api(f"check-runs/{int(job['id'])}/annotations?per_page=100")
        if len(notes) >= 100:
            raise RuntimeError("발행 기록 목록 불완전")
        notices.extend(n["message"] for n in notes if n["annotation_level"] == "notice")
    digest = hashlib.sha256(raw).hexdigest()
    if owner == "dataPrebuild":
        prefix = f"DART 발행 run={identity} full={record.get('fullRun')} source={record['revision']} published="
        if record.get("version") == 2 and notices.count(f"DART scan run={identity} digest={digest}") != 1:
            raise RuntimeError("공시 발행 기록 불일치")
    else:
        prefix = f"DART snapshot owner={owner} run={identity} digest={digest} published="
    matches = [note.removeprefix(prefix) for note in notices if note.startswith(prefix)]
    if len(matches) != 1 or not re.fullmatch("[0-9a-f]{40}", matches[0]):
        raise RuntimeError("독립 발행 근거 미확인")
    return matches[0]


def fileDigest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def publishOnce(api, repo: str, title: str, submit) -> str:
    """응답 유실 시 이력이 고유한 경우에만 발행을 인정한다. 제출을 반복하지 않는다."""
    from dartlab.core.hfRetry import retryHfCall

    try:
        published = submit().oid
    except Exception:
        history = retryHfCall(api.list_repo_commits, repo, repo_type="dataset")
        matches = [item.commit_id for item in history if item.title == title]
        if len(matches) != 1:
            raise
        published = matches[0]
    if not published:
        raise RuntimeError("발행 판본 부재: 현재 작업의 캐시 승격 중단")
    return published


def publishSnapshot(path: Path, revision: str) -> None:
    """독립 작업의 결과와 판본 기록을 같은 커밋으로 발행한다."""
    import polars as pl
    from huggingface_hub import CommitOperationAdd, HfApi

    from dartlab.core.dataConfig import DATA_RELEASES, HF_REPO

    owner = INDEPENDENT[path.name]
    if not path.stat().st_size or not re.fullmatch("[0-9a-f]{40}", revision):
        raise RuntimeError("발행 후보 또는 기준 판본 미확인")
    api = HfApi(token=os.environ["HF_TOKEN"])
    root = DATA_RELEASES["scan"]["dir"]
    run = os.environ["GITHUB_RUN_ID"] + "." + os.environ["GITHUB_RUN_ATTEMPT"]
    code = "stockCode" if owner == "valuationSnapshot" else "corp_code"
    columns = [code, "snapshotAt"] if owner == "valuationSnapshot" else [code]
    rows = pl.read_parquet(path, columns=columns)
    codes = rows[code]
    if rows.is_empty() or codes.null_count() or codes.n_unique() != rows.height or "" in codes:
        raise RuntimeError("발행 대상 기업 식별 불가")
    receipt = {
        "version": 1,
        "owner": owner,
        "companies": rows.height,
        "run": run,
        "revision": revision,
        "outputs": {path.name: fileDigest(path)},
    }
    if owner == "valuationSnapshot":
        times = rows["snapshotAt"]
        if times.null_count() or times.n_unique() != 1:
            raise RuntimeError("가치평가 조회 시각 불일치")
        receipt["snapshotAt"] = times[0].isoformat()
    record = json.dumps(receipt, sort_keys=True).encode()
    digest = hashlib.sha256(record).hexdigest()
    title = f"snapshot {owner} {run} {digest}"
    operations = [
        CommitOperationAdd(path_in_repo=f"{root}/{path.name}", path_or_fileobj=str(path)),
        CommitOperationAdd(path_in_repo=f"{root}/{receiptPath(path.name)}", path_or_fileobj=record),
    ]
    published = publishOnce(
        api,
        HF_REPO,
        title,
        lambda: api.create_commit(
            repo_id=HF_REPO, repo_type="dataset", operations=operations, parent_commit=revision, commit_message=title
        ),
    )
    print(f"::notice::DART snapshot owner={owner} run={run} digest={digest} published={published}")
