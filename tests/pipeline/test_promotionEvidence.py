"""CI Fast 증거 및 실제 일반 push의 경쟁 상황을 외부 통신 없이 검증한다."""

from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

pytestmark = pytest.mark.unit
# 기준판 시험도 후보 저장소에서 실행한다.
ROOT = Path.cwd()
OPS = ".github/scripts/ops"
VERIFIER = f"{OPS}/promotionEvidence.py"
WORKFLOW = ".github/workflows/ci-fast.yml"
REPO = "local/dartlab"


def _module():
    spec = importlib.util.spec_from_file_location("promotionEvidence", ROOT / VERIFIER)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _evidence(base, candidate, automatic, gates):
    passed = {"status": "completed", "conclusion": "success"}
    running = {"status": "in_progress", "conclusion": None} if automatic else passed
    run = {
        **running,
        "id": 42,
        "event": "push",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "path": WORKFLOW,
        "head_sha": candidate,
        "head_branch": f"check/{candidate[:12]}",
        "run_attempt": 2,
    }
    common = {"run_id": 42, "run_attempt": 2, "head_sha": candidate}
    jobs = [{**common, **passed, "name": "baseline"}, {**common, **running, "name": "advance"}]
    for gate in gates:
        step = {**passed, "name": f"Run {gate} @ {base}"}
        jobs.append({**common, **passed, "name": f"gate ({gate})", "steps": [step]})
    return run, {"jobs": jobs, "total_count": len(jobs)}


@pytest.mark.parametrize("automatic", [True, False])
def testOnlyCompleteSameAttemptCanPromote(automatic):
    module = _module()
    gates = {"test-fast 1/2", "test-fast 2/2", "architecture-pilot"}
    params = dict(repo=REPO, runId=42, attempt=2, base="a", candidate="c", automatic=automatic, gates=gates)
    run, results = _evidence("a", "c", automatic, gates)
    module.verifyEvidence(run, results, **params)
    for key, value in [
        ("id", 43),
        ("event", "pull_request"),
        ("head_sha", "b"),
        ("head_branch", "master"),
        ("head_repository", {"full_name": "fork/dartlab"}),
        ("path", ".github/workflows/ci-full.yml"),
        ("run_attempt", 1),
        ("status", "queued"),
    ]:
        with pytest.raises(ValueError):
            module.verifyEvidence({**run, key: value}, results, **params)
    for bad in [
        {"run_attempt": 1},
        {"run_id": 41},
        {"head_sha": "b"},
        {"conclusion": "skipped"},
        {"steps": []},
        {"steps": [{**results["jobs"][-1]["steps"][0], "conclusion": "skipped"}]},
        {"steps": results["jobs"][-2]["steps"]},
    ]:
        jobs = [*results["jobs"][:-1], {**results["jobs"][-1], **bad}]
        with pytest.raises(ValueError):
            module.verifyEvidence(run, {**results, "jobs": jobs}, **params)
    with pytest.raises(ValueError):
        module.verifyEvidence(run, {**results, "total_count": 100}, **params)
    with pytest.raises(ValueError):
        module.verifyEvidence(run, {**results, "jobs": results["jobs"][:-1], "total_count": 4}, **params)


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")
    path.chmod(0o755)


def testRepoNameReadsRestWhenGraphqlIsRefused(monkeypatch):
    """gh repo view 가 거절된 세션에서도 같은 저장소 이름을 REST로 읽는다."""
    module = _module()

    def read(*args):
        if args[1] == "repo":
            raise subprocess.CalledProcessError(1, args)
        assert args[:3] == ("gh", "api", "repos/:owner/:repo")
        return REPO

    monkeypatch.setattr(module, "_read", read)
    assert module._repoName() == REPO


# Python의 gh 요청은 실행 JSON으로 대체한다. 전송 도중 사례에서만 별도 정상 push를 먼저 완료한다.
FAKE_API = """
import os, subprocess
from pathlib import Path
original = subprocess.check_output
def read(args, **kwargs):
    if args[0] != "gh":
        return original(args, **kwargs)
    if args[1] == "repo":
        return "local/dartlab"
    assert args[2].startswith("repos/local/dartlab/actions/runs/42")
    if os.getenv("OTHER"):
        env = os.environ.copy()
        other = env.pop("OTHER")
        env.update(APPROVED="other", GITHUB_SHA=other)
        subprocess.run(["git", "push", "origin", other + ":refs/heads/master"], env=env, check=True)
        os.environ.pop("OTHER")
    name = "jobs" if "/attempts/2/jobs?" in args[2] else "run"
    return (Path(os.environ["FAKE_BIN"]) / (os.environ["APPROVED"] + name)).read_text()
subprocess.check_output = read
"""


def _prepare(work, fakeBin, automatic):
    for file in (".githooks/pre-push", "tests/push.sh", f"{OPS}/advanceMaster.py", WORKFLOW):
        _write(work / file, (ROOT / file).read_text(encoding="utf-8"))
    _write(fakeBin / "sitecustomize.py", FAKE_API)
    _write(
        fakeBin / "python3",
        """#!/bin/sh
case "$3" in
  tests/audit/releasePolicy.py|tests/audit/commitPolicy.py|blog/_scripts/blogMediaGate.py) exit 0 ;;
esac
exec "$PYTHON_EXE" "$@"
""",
    )
    _write(
        fakeBin / "uv",
        '#!/bin/sh\ntest "$*" = "run --no-sync python -X utf8 tests/run.py push-check --base origin/master"\n',
    )
    _write(
        fakeBin / "gh",
        """#!/bin/sh
case "$1 $2" in
  'run list') echo 42 ;;
  'run view') echo fixture ;;
  'run watch') exit 0 ;;
  'api repos/:owner/:repo/actions/runs/42') echo 2 ;;
  *) exit 1 ;;
esac
""",
    )
    workflow = (ROOT / WORKFLOW).read_text(encoding="utf-8")
    if automatic:
        _write(work / VERIFIER, (ROOT / VERIFIER).read_text(encoding="utf-8"))
    else:
        # 최초 적용 전의 기준판에 신규 검증기와 게이트가 없다.
        _write(
            work / WORKFLOW,
            workflow.replace("          - gate: architecture-pilot\n            fetch-depth: '0'\n", ""),
        )
    matrix = yaml.safe_load(workflow)["jobs"]["gate"]["strategy"]["matrix"]["include"]
    return {f"{row['gate']} {row.get('shard', '')}".strip() for row in matrix}


@pytest.mark.parametrize("automatic", [True, False], ids=["advance", "local"])
@pytest.mark.parametrize("case", ["before", "candidate", "preview"])
def testStaleEvidenceBeforeTransmission(automatic, case):
    """전송 직전 실제 쌍 B→C, A→다른 후보, 미리보기와 A→C 승인을 대조한다."""
    module = _module()
    gates = {"architecture-pilot"}
    run, results = _evidence("a", "c", automatic, gates)
    if case == "preview":
        results["jobs"][-1]["steps"][0]["name"] = "Preview only"
    with pytest.raises(ValueError):
        module.verifyEvidence(
            run,
            results,
            repo=REPO,
            runId=42,
            attempt=2,
            base="b" if case == "before" else "a",
            candidate="d" if case == "candidate" else "c",
            automatic=automatic,
            gates=gates,
        )


@pytest.mark.parametrize("automatic", [True, False], ids=["advance", "local"])
@pytest.mark.parametrize("case", ["ok", "during"])
def testPromotionAgainstLocalRemote(tmp_path_factory, automatic, case):
    bash = shutil.which("bash")
    if not bash:
        pytest.skip("Git Bash 또는 bash 필요")
    root = tmp_path_factory.mktemp("ci")
    work, remote, fakeBin = root / "work", root / "remote.git", root / "bin"
    gates = _prepare(work, fakeBin, automatic)
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "GITHUB_", "DARTLAB_"))},
        "PATH": str(fakeBin) + os.pathsep + os.environ["PATH"],
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "PYTHONPATH": str(fakeBin),
        "PYTHON_EXE": Path(sys.executable).as_posix(),
        "FAKE_BIN": str(fakeBin),
        "GITHUB_JOB": "advance",
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_RUN_ID": "42",
        "GITHUB_RUN_ATTEMPT": "2",
        "APPROVED": "candidate",
    }

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=work, env=env, encoding="utf-8").strip()

    def commit(text):
        _write(work / "value", text)
        git("add", ".")
        git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.org", "commit", "-qm", text)
        return git("rev-parse", "HEAD")

    git("init", "-q", "-b", "master")
    git("init", "-q", "--bare", "-b", "master", remote.as_posix())
    git("remote", "add", "origin", remote.as_posix())
    a = commit("old")
    git("push", "-q", "origin", "master")
    if not automatic:
        for file in (VERIFIER, WORKFLOW):
            _write(work / file, (ROOT / file).read_text(encoding="utf-8"))
    b = commit("fixed")
    if not automatic:
        git("config", "core.hooksPath", ".githooks")
    c = commit("old")
    env["GITHUB_SHA"] = c
    if case == "during":
        env["OTHER"] = b
    for key, sha in (("other", b), ("candidate", c)):
        run, results = _evidence(a, sha, automatic, gates)
        _write(fakeBin / f"{key}run", json.dumps(run))
        _write(fakeBin / f"{key}jobs", json.dumps(results))
    command = [sys.executable, f"{OPS}/advanceMaster.py", "--sha", c, "--branch", f"check/{c[:12]}"]
    if not automatic:
        if case == "ok":
            command = [bash, "tests/push.sh", "--wait"]
        else:
            env.update(DARTLAB_PROMOTION_MODE="local", DARTLAB_PROMOTION_RUN="42", DARTLAB_PROMOTION_ATTEMPT="2")
            command = ["git", "push", "origin", f"{c}:refs/heads/master"]
    # Windows의 Git과 셸 메시지는 인코딩이 다를 수 있다. 전송 판정은 원격 커밋과 종료 코드로 한다.
    result = subprocess.run(command, cwd=work, env=env, capture_output=True, check=False, timeout=240)
    logs = (result.stdout + result.stderr).decode("utf-8", errors="replace")
    expected = c if case == "ok" else b
    assert git("--git-dir", remote.as_posix(), "rev-parse", "master") == expected, logs
    assert (result.returncode == 0) == (case == "ok"), logs
