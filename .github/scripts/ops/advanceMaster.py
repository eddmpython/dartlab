"""검사용 브랜치(check/*)가 CI Fast 를 통과하면 master 를 그 커밋으로 fast-forward 한다.

tests/push.sh 가 커밋을 `check/<sha>` 로 올리고, ci-fast.yml 의 advance job 이 모든 게이트가
통과한 다음 이 스크립트를 실행한다. 실패한 커밋은 master 에 들어가지 않는다.

# Capabilities
1. master 가 그 커밋의 조상일 때만 강제 없이 push 한다(fast-forward). 이미 들어간 커밋이면
   아무것도 하지 않는다. 그 사이 master 가 다른 커밋으로 이동했으면 실패로 끝낸다.
2. `.github/workflows/` 를 변경한 커밋은 GITHUB_TOKEN 으로 push 할 수 없다(workflows 권한).
   경고를 남기고 master 를 그대로 둔다. tests/push.sh --wait 가 로컬에서 master 로 push 한다.
3. GITHUB_TOKEN 으로 한 push 는 다른 워크플로를 깨우지 않는다. master push 에 걸려 있던
   워크플로 가운데 이번 변경 파일이 paths 조건에 맞는 것만 `gh workflow run --ref master` 로
   실행하고, `before` 입력을 선언한 워크플로에는 이동 전 master sha 를 넘긴다.
4. 끝나면 검사용 브랜치를 삭제한다.

# Example
    python -X utf8 .github/scripts/ops/advanceMaster.py --sha <sha> --branch check/<sha12>
    python -X utf8 .github/scripts/ops/advanceMaster.py --sha <sha> --branch check/<sha12> --dry-run

# Returns
exit 0 = master 이동(또는 이미 포함, 또는 워크플로 변경이라 건너뜀). exit 1 = fast-forward 불가·push 실패.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]
WORKFLOWS_DIR = ".github/workflows"
TARGET_BRANCH = "master"
CHECK_PREFIX = "check/"
# 검사용 브랜치에서 이미 같은 커밋으로 돌았으므로 다시 실행하지 않는다.
SELF_WORKFLOW = "ci-fast.yml"


@lru_cache(maxsize=256)
def _globRegex(pattern: str) -> re.Pattern[str]:
    """GitHub Actions 필터 glob 을 정규식으로 옮긴다.

    `*` 는 `/` 를 넘지 않고, `**` 는 넘는다. `**/` 는 디렉터리 0개 이상이라
    `blog/**/index.md` 가 `blog/index.md` 에도 맞는다. `[0-9]` 는 문자 범위다.
    """
    out: list[str] = []
    i = 0
    while i < len(pattern):
        close = pattern.find("]", i + 2) if pattern[i] == "[" else -1
        if close != -1:
            out.append("[" + pattern[i + 1 : close].replace("\\", "\\\\") + "]")
            i = close + 1
        elif pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return re.compile("".join(out) + r"\Z")


def globMatch(pattern: str, value: str) -> bool:
    """GitHub 필터 glob 한 줄이 value 전체에 맞는지."""
    return _globRegex(pattern).match(value) is not None


def _filterMatches(patterns: list[str], value: str) -> bool:
    """순서대로 보며 `!` 로 시작하는 줄은 앞의 일치를 취소한다(GitHub 필터 규칙)."""
    matched = False
    for raw in patterns:
        pattern = str(raw)
        if pattern.startswith("!"):
            if globMatch(pattern[1:], value):
                matched = False
        elif globMatch(pattern, value):
            matched = True
    return matched


def _triggers(workflow: dict[str, Any]) -> dict[str, Any]:
    """PyYAML 은 `on:` 키를 True 로 읽는다. 문자열·목록 형식은 이벤트 이름 dict 로 맞춘다."""
    raw = workflow.get("on", workflow.get(True))
    if isinstance(raw, str):
        return {raw: None}
    if isinstance(raw, list):
        return {str(name): None for name in raw}
    if isinstance(raw, dict):
        return raw
    return {}


def pushBranchMatches(push: dict[str, Any], branch: str) -> bool:
    """push 이벤트의 branches·branches-ignore·tags 조건이 branch 를 받는지."""
    if "branches" in push:
        return _filterMatches(list(push.get("branches") or []), branch)
    if "branches-ignore" in push:
        return not _filterMatches(list(push.get("branches-ignore") or []), branch)
    # tags 만 둔 워크플로는 브랜치 push 로 실행되지 않는다.
    return "tags" not in push and "tags-ignore" not in push


def pushPathsMatch(push: dict[str, Any], changedFiles: list[str]) -> bool:
    """push 이벤트의 paths·paths-ignore 조건이 변경 파일 가운데 하나라도 받는지."""
    if "paths" in push:
        patterns = list(push.get("paths") or [])
        return any(_filterMatches(patterns, path) for path in changedFiles)
    if "paths-ignore" in push:
        ignores = list(push.get("paths-ignore") or [])
        return any(not _filterMatches(ignores, path) for path in changedFiles)
    return True


def pushTriggered(triggers: dict[str, Any], branch: str, changedFiles: list[str]) -> bool:
    """branch 로의 push 가 이 워크플로를 실행하는지 GitHub 의 branches·paths 규칙으로 판정한다."""
    if "push" not in triggers:
        return False
    push = triggers.get("push") or {}
    if not isinstance(push, dict):
        return True
    return pushBranchMatches(push, branch) and pushPathsMatch(push, changedFiles)


def dispatchInputs(triggers: dict[str, Any]) -> set[str] | None:
    """workflow_dispatch 가 없으면 None, 있으면 선언한 입력 이름 집합."""
    if "workflow_dispatch" not in triggers:
        return None
    spec = triggers.get("workflow_dispatch") or {}
    inputs = spec.get("inputs") if isinstance(spec, dict) else None
    return set(inputs or {})


def planDispatch(
    workflows: dict[str, dict[str, Any]], changedFiles: list[str], before: str
) -> tuple[list[list[str]], list[str]]:
    """master push 에 걸려 있던 워크플로마다 실행할 gh 인자 목록과, dispatch 진입점이 없어 못 깨우는 파일."""
    commands: list[list[str]] = []
    missing: list[str] = []
    for name in sorted(workflows):
        if name == SELF_WORKFLOW:
            continue
        triggers = _triggers(workflows[name])
        if not pushTriggered(triggers, TARGET_BRANCH, changedFiles):
            continue
        inputs = dispatchInputs(triggers)
        if inputs is None:
            missing.append(name)
            continue
        cmd = ["gh", "workflow", "run", name, "--ref", TARGET_BRANCH]
        if "before" in inputs:
            cmd += ["-f", f"before={before}"]
        commands.append(cmd)
    return commands, missing


def touchesWorkflows(changedFiles: list[str]) -> bool:
    """GITHUB_TOKEN 이 push 하지 못하는 워크플로 파일 변경이 있는지."""
    return any(path.startswith(WORKFLOWS_DIR + "/") for path in changedFiles)


def loadWorkflows(root: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for path in sorted((root / WORKFLOWS_DIR).glob("*.yml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            out[path.name] = data
    return out


def _git(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True, check=check)


def _isAncestor(older: str, newer: str) -> bool:
    return _git("merge-base", "--is-ancestor", older, newer, check=False).returncode == 0


def _fetchMaster() -> str:
    _git("fetch", "--no-tags", "origin", f"+refs/heads/{TARGET_BRANCH}:refs/remotes/origin/{TARGET_BRANCH}")
    return _git("rev-parse", f"origin/{TARGET_BRANCH}").stdout.strip()


def _push(sha: str) -> subprocess.CompletedProcess[str]:
    # 새 CI checkout에도 로컬과 같은 훅을 적용한다. Git의 일반 push가 전송 중 원격 변경을 거부한다.
    if not os.access(REPO_ROOT / ".githooks/pre-push", os.X_OK):
        raise RuntimeError("pre-push 훅 누락")
    return subprocess.run(
        ["git", "-c", "core.hooksPath=.githooks", "push", "origin", f"{sha}:refs/heads/{TARGET_BRANCH}"],
        cwd=REPO_ROOT,
        env={
            **os.environ,
            "DARTLAB_PROMOTION_MODE": "automatic",
            "DARTLAB_PROMOTION_RUN": os.environ["GITHUB_RUN_ID"],
            "DARTLAB_PROMOTION_ATTEMPT": os.environ["GITHUB_RUN_ATTEMPT"],
        },
        capture_output=True,
        text=True,
        check=False,
    )


def _deleteBranch(branch: str, dryRun: bool) -> None:
    if not branch.startswith(CHECK_PREFIX):
        return
    if dryRun:
        print(f"[advance] (dry-run) git push origin --delete {branch}")
        return
    result = _git("push", "origin", "--delete", branch, check=False)
    if result.returncode != 0:
        print(f"::warning::검사용 브랜치 {branch} 삭제 실패: {result.stderr.strip()}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sha", required=True, help="CI 를 통과한 커밋")
    parser.add_argument("--branch", required=True, help="검사용 브랜치 이름 (check/...)")
    parser.add_argument("--dry-run", action="store_true", help="push·dispatch·삭제 없이 계획만 출력")
    args = parser.parse_args(argv)

    if not args.branch.startswith(CHECK_PREFIX):
        print(f"[advance] {args.branch} 는 검사용 브랜치가 아니다", file=sys.stderr)
        return 1
    old = _fetchMaster()
    sha = _git("rev-parse", f"{args.sha}^{{commit}}").stdout.strip()
    if args.branch != f"{CHECK_PREFIX}{sha[:12]}":
        print("::error::검사용 브랜치와 후보 불일치")
        return 1

    if _isAncestor(sha, old):
        print(f"[advance] {sha[:12]} 는 이미 {TARGET_BRANCH} 에 들어 있다")
        _deleteBranch(args.branch, args.dry_run)
        return 0
    if not _isAncestor(old, sha):
        print(
            f"::error::{TARGET_BRANCH}({old[:12]}) 가 {sha[:12]} 의 조상이 아니다. "
            "그 사이 다른 커밋이 들어갔으니 rebase 한 다음 tests/push.sh 로 다시 올린다"
        )
        return 1

    changedFiles = [line for line in _git("diff", "--name-only", old, sha).stdout.splitlines() if line.strip()]
    if touchesWorkflows(changedFiles):
        print(
            f"::warning::{sha[:12]} 는 {WORKFLOWS_DIR} 를 변경해 GITHUB_TOKEN 으로 {TARGET_BRANCH} 에 올릴 수 없다. "
            "로컬에서 bash tests/push.sh --wait 로 반영한다"
        )
        return 0

    if args.dry_run:
        print(f"[advance] (dry-run) git push origin {sha}:refs/heads/{TARGET_BRANCH}")
    else:
        pushed = _push(sha)
        print(pushed.stderr.strip())
        current = _fetchMaster()
        if not _isAncestor(sha, current):
            print(f"::error::{TARGET_BRANCH}({current}) 반영 실패. 기준을 재확인하고 CI Fast 전체를 다시 실행한다")
            return 1
        if pushed.returncode or "Everything up-to-date" in pushed.stderr:
            print(f"[advance] {sha} 는 이미 반영되어 후속 작업을 중복 실행하지 않는다")
            return 0
    print(f"[advance] {TARGET_BRANCH} {old[:12]} -> {sha[:12]} (변경 파일 {len(changedFiles)}개)")

    commands, missing = planDispatch(loadWorkflows(REPO_ROOT), changedFiles, old)
    for name in missing:
        print(f"::warning::{name} 은 master push 에 걸리지만 workflow_dispatch 가 없어 실행하지 못했다")
    failed = 0
    for cmd in commands:
        print("[advance] " + " ".join(cmd))
        if args.dry_run:
            continue
        result = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True, check=False)
        if result.returncode != 0:
            failed += 1
            print(f"::warning::{cmd[3]} 실행 요청 실패: {result.stderr.strip()}")
    _deleteBranch(args.branch, args.dry_run)
    # master 는 이미 이동했다. dispatch 실패는 경고로 남기고 job 을 실패로 만들지 않는다.
    if failed:
        print(f"[advance] 워크플로 실행 요청 {failed}개 실패")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
