"""실제 pre-push 입력과 CI Fast 실행 회차의 증거를 대조한다. 외부 파일을 import하지 않는다."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml

WORKFLOW = ".github/workflows/ci-fast.yml"
VERIFIER = ".github/scripts/ops/promotionEvidence.py"
MASTER = "refs/heads/master"


def _require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def _read(*args: str) -> str:
    return subprocess.check_output(args, encoding="utf-8").strip()


def _repoName() -> str:
    """저장소 이름을 읽는다. gh repo view 는 GraphQL이므로 거절되면 같은 값을 REST로 읽는다."""
    try:
        return _read("gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner")
    except subprocess.CalledProcessError:
        return _read("gh", "api", "repos/:owner/:repo", "--jq", ".full_name")


def _gates(commit: str) -> set[str]:
    jobs = yaml.safe_load(_read("git", "show", f"{commit}:{WORKFLOW}"))["jobs"]
    matrix = jobs["gate"]["strategy"]["matrix"]["include"]
    gates = {f"{row['gate']} {row.get('shard', '')}".strip() for row in matrix}
    _require(bool(gates) and len(gates) == len(matrix), "필수 검사 목록 누락 또는 중복")
    return gates


def _passed(item: dict[str, Any]) -> bool:
    return item.get("status") == "completed" and item.get("conclusion") == "success"


def verifyEvidence(
    run: dict[str, Any],
    results: dict[str, Any],
    *,
    repo: str,
    runId: int,
    attempt: int,
    base: str,
    candidate: str,
    automatic: bool,
    gates: set[str],
) -> None:
    """실행 출처와 회차, 필수 작업 및 해당 명령 단계의 성공을 모두 요구한다."""
    branch = f"check/{candidate[:12]}"
    _require(
        run["repository"]["full_name"] == run["head_repository"]["full_name"] == repo
        and run["id"] == runId
        and run["run_attempt"] == attempt
        and run["event"] == "push"
        and run["path"] == WORKFLOW
        and run["head_branch"] == branch
        and run["head_sha"] == candidate,
        "저장소·브랜치·후보·실행 회차 불일치",
    )
    _require(run["status"] == "in_progress" if automatic else _passed(run), "유효한 CI 실행 상태가 아님")
    jobs = results["jobs"]
    _require(len(jobs) == results["total_count"], "검사 결과 일부 누락")
    required = {f"Run {gate} @ {base}" for gate in gates}
    found = []
    for job in jobs:
        _require(
            job["run_id"] == runId and job["run_attempt"] == attempt and job["head_sha"] == candidate,
            "다른 실행 회차 또는 후보의 결과",
        )
        if job["name"] == "advance" and automatic:
            _require(job["status"] == "in_progress", "자동 반영 작업이 실행 중이 아님")
            continue
        _require(_passed(job), f"검사 실패·생략 {job['name']}")
        if job["name"].startswith("gate ("):
            steps = [step["name"] for step in job["steps"] if step["name"] in required and _passed(step)]
            _require(len(steps) == 1, f"기준 {base} 또는 필수 검사 불일치 {job['name']}")
            found.extend(steps)
    _require({job["name"] for job in jobs} >= {"baseline", "advance"}, "기준 수집 또는 반영 작업 누락")
    _require(set(found) == required and len(found) == len(required), "필수 검사 누락 또는 중복")


def _verify(base: str, candidate: str, runId: int, attempt: int, automatic: bool) -> None:
    repo = _repoName()
    if automatic:
        _require(
            os.environ.get("GITHUB_JOB") == "advance"
            and os.environ.get("GITHUB_REPOSITORY") == repo
            and os.environ.get("GITHUB_SHA") == candidate
            and os.environ.get("GITHUB_RUN_ID") == str(runId)
            and os.environ.get("GITHUB_RUN_ATTEMPT") == str(attempt),
            "현재 자동 반영 작업과 불일치",
        )
    path = f"repos/{repo}/actions/runs/{runId}"
    results = json.loads(_read("gh", "api", f"{path}/attempts/{attempt}/jobs?per_page=100"))
    run = json.loads(_read("gh", "api", path))
    gates = _gates(base) | _gates(candidate)
    _require("architecture-pilot" in gates, "구조 대조 검사 누락")
    verifyEvidence(
        run,
        results,
        repo=repo,
        runId=runId,
        attempt=attempt,
        base=base,
        candidate=candidate,
        automatic=automatic,
        gates=gates,
    )
    print(f"[pre-push] {repo} {MASTER} {base} -> {candidate} CI Fast {runId}/{attempt} 필수 검사 {len(gates)}개")


def main() -> int:
    remote, url, refs, runId, attempt, mode = sys.argv[1:]
    _require(remote == "origin" and url == _read("git", "remote", "get-url", "origin"), "대상 저장소 불일치")
    _, candidate, ref, base = refs.split()
    _require(ref == MASTER and all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (base, candidate)), "잘못된 전송 대상")
    _read("git", "merge-base", "--is-ancestor", base, candidate)
    if __file__ != "<stdin>":
        # 기준판에 검증기가 없는 최초 도입 때만 후보판을 허용한다.
        source = base
        if not _read("git", "ls-tree", "--name-only", base, "--", VERIFIER):
            _require("architecture-pilot" not in _gates(base), "기준판 검증기 누락")
            source = candidate
        verifier = _read("git", "show", f"{source}:{VERIFIER}")
        _require(bool(verifier), "빈 검증기")
        if verifier != Path(__file__).read_text(encoding="utf-8").strip():
            return subprocess.run(
                [sys.executable, "-X", "utf8", "-", *sys.argv[1:]], input=verifier, encoding="utf-8", check=False
            ).returncode
    _verify(base, candidate, int(runId), int(attempt), mode == "automatic")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, TypeError, ValueError, subprocess.CalledProcessError) as exc:
        print(f"[pre-push] CI Fast 증거 확인 실패 {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
