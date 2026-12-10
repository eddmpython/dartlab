"""검사용 브랜치 통과 후 master 를 이동하는 advanceMaster.py 의 판정을 검증한다.

GITHUB_TOKEN 으로 한 push 는 워크플로를 깨우지 않으므로, master push 에 걸려 있던 워크플로를
같은 paths 규칙으로 골라 dispatch 해야 한다. 규칙이 어긋나면 배포·알림이 조용히 빠진다.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT = REPO_ROOT / ".github" / "scripts" / "ops" / "advanceMaster.py"


def _module():
    spec = importlib.util.spec_from_file_location("advanceMaster", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.unit
@pytest.mark.parametrize(
    "pattern,value,expected",
    [
        ("blog/**", "blog/a/b/index.md", True),
        ("blog/**/index.md", "blog/index.md", True),
        ("blog/**/index.md", "blog/2026/x/index.md", True),
        ("blog/**/index.md", "blog/2026/x/other.md", False),
        ("blog/_issues/**/cards.plan.json", "blog/_issues/01/cards.plan.json", True),
        ("landing/*.json", "landing/package.json", True),
        ("landing/*.json", "landing/sub/package.json", False),
        (".gitignore", ".gitignore", True),
        (".gitignore", "x.gitignore", False),
        ("v[0-9]*", "v1.2.3", True),
        ("v[0-9]*", "va", False),
        ("master", "master", True),
        ("check/**", "check/abc123", True),
    ],
)
def testGlobMatchFollowsGithubFilterRules(pattern, value, expected):
    assert _module().globMatch(pattern, value) is expected


@pytest.mark.unit
def testPushTriggeredHonorsBranchesPathsAndNegation():
    module = _module()
    triggers = {"push": {"branches": ["master"], "paths": ["landing/**", "!landing/docs/**"]}}

    assert module.pushTriggered(triggers, "master", ["landing/src/app.ts"])
    assert not module.pushTriggered(triggers, "master", ["landing/docs/readme.md"])
    assert not module.pushTriggered(triggers, "dev", ["landing/src/app.ts"])
    assert not module.pushTriggered({"push": {"tags": ["v*"]}}, "master", ["a.py"])
    assert module.pushTriggered({"push": {"paths-ignore": ["docs/**"]}}, "master", ["docs/a.md", "src/a.py"])
    assert not module.pushTriggered({"push": {"paths-ignore": ["docs/**"]}}, "master", ["docs/a.md"])
    assert not module.pushTriggered({"schedule": [{"cron": "0 0 * * *"}]}, "master", ["a.py"])


@pytest.mark.unit
def testPlanDispatchPassesBeforeOnlyToDeclaredInputs():
    module = _module()
    workflows = {
        "ci-fast.yml": {True: {"push": {"branches": ["master"]}, "workflow_dispatch": None}},
        "ci-full.yml": {True: {"push": {"branches": ["master"]}, "workflow_dispatch": {"inputs": {"before": {}}}}},
        "codeql.yml": {True: {"push": {"branches": ["master"]}, "workflow_dispatch": None}},
        "blog.yml": {True: {"push": {"branches": ["master"], "paths": ["blog/**"]}, "workflow_dispatch": {}}},
        "nodispatch.yml": {True: {"push": {"branches": ["master"]}}},
    }

    commands, missing = module.planDispatch(workflows, ["src/dartlab/a.py"], "abc")

    assert commands == [
        ["gh", "workflow", "run", "ci-full.yml", "--ref", "master", "-f", "before=abc"],
        ["gh", "workflow", "run", "codeql.yml", "--ref", "master"],
    ]
    assert missing == ["nodispatch.yml"]


@pytest.mark.unit
def testTouchesWorkflowsOnlyForWorkflowDirectory():
    module = _module()

    assert module.touchesWorkflows(["src/a.py", ".github/workflows/ci-fast.yml"])
    assert not module.touchesWorkflows([".github/scripts/ops/advanceMaster.py", "src/a.py"])


@pytest.mark.unit
def testEveryMasterPushWorkflowCanBeDispatched():
    """master push 에 걸린 워크플로는 모두 workflow_dispatch 진입점이 있어야 자동 이동 다음에도 돈다."""
    module = _module()
    workflows = module.loadWorkflows(REPO_ROOT)
    missing = []
    for name, workflow in workflows.items():
        triggers = module._triggers(workflow)
        if "push" not in triggers or name == module.SELF_WORKFLOW:
            continue
        push = triggers.get("push") or {}
        if isinstance(push, dict) and not module.pushBranchMatches(push, "master"):
            continue
        if module.dispatchInputs(triggers) is None:
            missing.append(name)
    assert not missing, f"workflow_dispatch 없음: {missing}"


@pytest.mark.unit
def testPushContextWorkflowsDeclareBeforeInput():
    """github.event.before 를 쓰는 master push 워크플로는 dispatch 입력 before 로 같은 값을 받는다."""
    module = _module()
    workflows = module.loadWorkflows(REPO_ROOT)
    lacking = []
    for name in workflows:
        text = (REPO_ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
        triggers = module._triggers(workflows[name])
        if "push" not in triggers or "github.event.before" not in text:
            continue
        inputs = module.dispatchInputs(triggers) or set()
        if "before" not in inputs or "inputs.before" not in text:
            lacking.append(name)
    assert not lacking, f"before 입력 없음: {lacking}"


@pytest.mark.unit
def testCiFastAdvanceJobRunsOnlyForCheckBranches():
    text = (REPO_ROOT / ".github" / "workflows" / "ci-fast.yml").read_text(encoding="utf-8")

    assert '"check/**"' in text
    assert "startsWith(github.ref, 'refs/heads/check/')" in text
    assert "needs: gate" in text
    assert "advanceMaster.py" in text
    assert "cancel-in-progress: false" in text
