"""tests/run.py 의 GATES dict 와 .github/workflows/ci-*.yml 의 matrix.gate 일치 검증.

# Capabilities
GATES ↔ YAML matrix drift 차단. 한쪽에만 게이트 추가 시 PR fail.

# Example
    pytest tests/audit/test_runEntrypoint.py -v

# Returns
모든 게이트가 tier 별로 정확히 한 YAML 의 matrix.gate 에 등장 → 통과.
"""

from __future__ import annotations

import os
import pathlib
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(REPO_ROOT / "tests"))

from run import (  # noqa: E402
    DOC_TARGETS,
    GATES,
    GATES_BLOCK_END,
    GATES_BLOCK_START,
    REALDATA_SHARDS,
    renderGatesBlock,
    resolveGateEnv,
)

WORKFLOWS = REPO_ROOT / ".github" / "workflows"


def _extractInvokedGates(yaml_path: Path) -> set[str]:
    """YAML 안의 모든 `tests/run.py gate <name>` 호출 + matrix.include 의 `gate: X` 캡쳐.

    실제 게이트 호출이 정의 (matrix include or 직접 run 라인) 중 어디에 있든
    잡는다. fan-out 구조 (realdata-plan / realdata-suite 등) 도 포함.
    """
    text = yaml_path.read_text(encoding="utf-8")
    out: set[str] = set()
    # 1) `python ... tests/run.py gate <name>` 직접 호출
    for m in re.finditer(r"tests/run\.py\s+gate\s+([A-Za-z0-9_-]+)", text):
        out.add(m.group(1))
    # 2) `matrix.include` 의 `- gate: X` 또는 `gate: X` 한 줄
    for line in text.splitlines():
        m = re.match(r"\s*-?\s*gate:\s*([A-Za-z0-9_-]+)\s*$", line)
        if m:
            out.add(m.group(1))
    return out


@pytest.mark.unit
def test_gatesDictNoDuplicates():
    names = [g.name for g in GATES.values()]
    assert len(names) == len(set(names)), f"중복 name: {names}"


@pytest.mark.unit
def test_gatesAllHaveCmd():
    empty = [g.name for g in GATES.values() if not g.cmd]
    assert not empty, f"cmd 비어있는 게이트: {empty}"


@pytest.mark.unit
def test_matrixParamPlaceholderPresent():
    """matrix_param 설정된 게이트는 cmd 안에 placeholder 필수."""
    for gate in GATES.values():
        if gate.matrix_param == "python":
            assert "{python}" in gate.cmd, f"{gate.name}: {{python}} 누락"
        elif gate.matrix_param == "test":
            assert "{test_file}" in gate.cmd, f"{gate.name}: {{test_file}} 누락"


@pytest.mark.unit
def test_resolveGateEnvSubstitutesGithubWorkspace():
    env = resolveGateEnv(
        {
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "STATIC": "value",
            "UNSUPPORTED": "${{ github.output }}",
        },
        {"GITHUB_WORKSPACE": "/tmp/work/repo"},
    )
    assert env == {
        "DARTLAB_DATA_DIR": "/tmp/work/repo/tests/fixtures",
        "STATIC": "value",
    }


@pytest.mark.unit
@pytest.mark.parametrize(
    "tier,filename",
    [
        ("fast", "ci-fast.yml"),
        ("full", "ci-full.yml"),
        ("nightly", "ci-nightly.yml"),
    ],
)
def test_gatesDictMatchesYamlMatrix(tier, filename):
    """GATES tier 별 → 대응 YAML 의 matrix.gate 와 정확히 일치."""
    yaml_path = WORKFLOWS / filename
    if not yaml_path.exists():
        pytest.skip(f"{filename} 미존재 (PR 머지 전 단계)")
    dict_gates = {g.name for g in GATES.values() if g.tier == tier}
    yaml_gates = _extractInvokedGates(yaml_path)
    if not yaml_gates:
        pytest.skip(f"{filename} 에 tests/run.py gate 호출 없음 — 신형 dispatch 미적용")
    only_dict = dict_gates - yaml_gates
    only_yaml = yaml_gates - dict_gates
    msg = []
    if only_dict:
        msg.append(f"GATES 에만 있음 ({tier}): {sorted(only_dict)}")
    if only_yaml:
        msg.append(f"YAML 에만 있음 ({filename}): {sorted(only_yaml)}")
    assert not msg, "\n".join(msg)


@pytest.mark.unit
def testCiFullCoverageTimeoutCoversCanonicalGateBudget():
    """3.12 coverage 후처리가 정본 test-full 제한 밖에서 취소되지 않아야 한다."""
    text = (WORKFLOWS / "ci-full.yml").read_text(encoding="utf-8")
    match = re.search(r'- gate: test-full\s+python: "3\.12"\s+timeout: (\d+)', text)

    assert match, "ci-full.yml의 Python 3.12 test-full matrix를 찾을 수 없음"
    assert int(match.group(1)) >= GATES["test-full"].timeout_minutes


@pytest.mark.unit
def testPublishWorkflowUsesCanonicalCiFullGate():
    """릴리즈가 정식 CI 진입점을 우회해 tests/ 전수를 직접 실행하지 않는다."""
    text = (WORKFLOWS / "publish.yml").read_text(encoding="utf-8")

    assert "uses: ./.github/workflows/ci-full.yml" in text
    assert not re.search(r"(?m)^\s*run:\s*(?:python\s+-\S+\s+-m\s+)?pytest\s+tests/", text)
    import yaml

    jobs = yaml.safe_load(text)["jobs"]
    assert jobs["ci-full"]["needs"] == "release-policy"
    assert jobs["ci-nightly"]["needs"] == "release-policy"
    assert jobs["ci-nightly"]["uses"] == "./.github/workflows/ci-nightly.yml"
    assert set(jobs["wheel-smoke"]["needs"]) == {"ci-full", "ci-nightly"}
    assert set(jobs["build"]["needs"]) == {"ci-full", "ci-nightly", "wheel-smoke"}
    policy = jobs["release-policy"]["steps"]
    assert any("releasePolicy.py --tag" in step.get("run", "") for step in policy)


@pytest.mark.unit
def testPublishRealdataArtifactsAreIndependent():
    """동일한 배포 실행에서 각 실자료 검사는 자체 생성한 자료를 사용한다."""
    import yaml

    publish = yaml.safe_load((WORKFLOWS / "publish.yml").read_text(encoding="utf-8"))["jobs"]
    uploads = set()
    for gate in ("ci-full", "ci-nightly"):
        workflow = REPO_ROOT / publish[gate]["uses"]
        jobs = yaml.safe_load(workflow.read_text(encoding="utf-8"))["jobs"]
        steps = [s for name, job in jobs.items() if name.startswith("realdata-") for s in job["steps"]]
        written = [s["with"]["name"] for s in steps if s.get("uses", "").startswith("actions/upload-artifact@")]
        read = [s["with"]["name"] for s in steps if s.get("uses", "").startswith("actions/download-artifact@")]
        assert written and set(written) == set(read)
        assert uploads.isdisjoint(written), f"배포 실행에서 실자료 파일 이름 중복 {uploads.intersection(written)}"
        uploads.update(written)


@pytest.mark.unit
def testPublishPreservesDownloadedArtifactsAndRequiresReleaseAssets():
    """checkout 초기화가 검증된 배포 파일을 지우거나 빈 릴리즈를 성공으로 넘기지 않는다."""
    import yaml

    workflow = yaml.safe_load((WORKFLOWS / "publish.yml").read_text(encoding="utf-8"))
    steps = workflow["jobs"]["publish"]["steps"]
    checkouts = [index for index, step in enumerate(steps) if step.get("uses", "").startswith("actions/checkout@")]
    downloads = [
        index for index, step in enumerate(steps) if step.get("uses", "").startswith("actions/download-artifact@")
    ]
    assert checkouts and downloads
    assert max(checkouts) < min(downloads), "checkout이 내려받은 dist/SBOM을 지울 수 있음"
    release = next(step for step in steps if step.get("uses", "").startswith("softprops/action-gh-release@"))
    assert release["with"]["fail_on_unmatched_files"] is True
    assert set(release["with"]["files"].splitlines()) == {"dist/*.whl", "dist/*.tar.gz", "sbom/dartlab-sbom.json"}


@pytest.mark.unit
def testTierRunsEveryRealdataShardAndReportsFailure(monkeypatch, capsys):
    from tests import run as entrypoint

    calls = []

    def fakeGate(name, *, dry_run, mp, strict=False):
        calls.append((name, mp, strict))
        return 1 if mp.get("test") == "test_gatherAxes.py" else 0

    monkeypatch.setattr(entrypoint, "runGate", fakeGate)
    assert entrypoint.runTier("nightly", blocking_only=True, dry_run=False) == 1
    shards = [mp["test"] for name, mp, strict in calls if name == "realdata-suite-full"]
    assert shards == list(REALDATA_SHARDS)
    assert all(strict for _, _, strict in calls)
    assert "test_gatherAxes.py" in capsys.readouterr().err


@pytest.mark.unit
def testDryRunDoesNotClaimPassed(monkeypatch, capsys):
    from tests import run as entrypoint

    monkeypatch.setattr(entrypoint, "runGate", lambda *args, **kwargs: 0)
    assert entrypoint.runTier("fast", blocking_only=True, dry_run=True) == 0
    output = capsys.readouterr().out
    assert "PLANNED" in output
    assert "PASSED" not in output


@pytest.mark.unit
def testStrictGatePreservesNonBlockingFailure(monkeypatch, capsys):
    from types import SimpleNamespace

    from tests import run as entrypoint

    monkeypatch.setattr(entrypoint, "_shellInvocation", lambda command: ((["test-gate"],), {}))
    monkeypatch.setattr(entrypoint.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=23))
    for name in ("typecheck", "security", "deps-check", "test-coverage-gate"):
        assert entrypoint.runGate(name, dry_run=False, mp={}) == 23
    assert entrypoint.runGate("eval-full", dry_run=False, mp={}, strict=True) == 23
    assert entrypoint.runGate("eval-full", dry_run=False, mp={}) == 0
    assert "FAILED (non-blocking, exit=23)" in capsys.readouterr().err


@pytest.mark.unit
def testComparisonGatesHaveHistoryAndShareThePinnedBase():
    import yaml

    workflow = yaml.safe_load((WORKFLOWS / "ci-fast.yml").read_text(encoding="utf-8"))
    job = workflow["jobs"]["gate"]
    entries = {item["gate"]: item for item in job["strategy"]["matrix"]["include"]}
    for name in ("typecheck", "deps-check", "security", "architecture-pilot", "test-coverage-gate"):
        assert GATES[name].blocking
        # 수치 0은 checkout의 fallback 표현식에서 1로 대체된다.
        assert entries[name]["fetch-depth"] == "0"
    env = next(step["env"] for step in job["steps"] if "DARTLAB_ARCH_BASE" in step.get("env", {}))
    assert "needs.baseline.outputs.sha" in env["DARTLAB_ARCH_BASE"]
    assert "matrix.artifact_path" in env["DARTLAB_COVERAGE_REPORT"]


@pytest.mark.unit
def testMutationGatePreservesErrorsAndUsesListConfiguration():
    import tomllib

    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    assert "tests_dir" not in config
    assert isinstance(config["pytest_add_cli_args_test_selection"], list)
    assert "runner" not in config
    assert "|| true" not in GATES["mutation-testing"].cmd


@pytest.mark.unit
def testMutationIncludesPackageContextAndExistingTargets():
    import tomllib

    from packaging.requirements import Requirement

    config = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["mutmut"]
    roots = [(REPO_ROOT / path).resolve() for path in config["source_paths"]]
    for dependency in ("src/dartlab/__init__.py", "src/dartlab/core/dataLoader.py", "src/dartlab/core/memory.py"):
        assert any((REPO_ROOT / dependency).resolve().is_relative_to(root) for root in roots)
    assert config["only_mutate"]
    assert all((REPO_ROOT / target).is_file() for target in config["only_mutate"])
    for target in config["pytest_add_cli_args_test_selection"]:
        if target.startswith("tests/"):
            assert (REPO_ROOT / target).exists()
    plugins = {Requirement(dependency).name for dependency in GATES["mutation-testing"].deps}
    assert {"pytest-cov", "pytest-benchmark"} <= plugins
    assert config["process_isolation"] == "forkserver"
    assert config["forkserver_warmup"] == "none"


@pytest.mark.unit
def testModelTypesAreIsolatedEvenWhenTheGateFails(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from tests import run as entrypoint

    captured = []
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setenv("DARTLAB_SKIP_PKG_INSTALL", "1")
    monkeypatch.setattr(entrypoint, "_shellInvocation", lambda command: ([command], {}))

    def run(command, *, env, cwd):
        target = Path(env["DARTLAB_TYPE_DIR"])
        assert target.is_dir()
        assert env["PYTHONPATH"].split(os.pathsep) == [str(target), str(tmp_path)]
        assert '--no-deps --target "${DARTLAB_TYPE_DIR:?}"' in command
        captured.append(target)
        return SimpleNamespace(returncode=1)

    monkeypatch.setattr(entrypoint.subprocess, "run", run)
    assert entrypoint.runGate("typecheck", dry_run=False, mp={}, strict=True) == 1
    assert not captured[0].exists()
    assert os.environ["PYTHONPATH"] == str(tmp_path)


@pytest.mark.unit
def testGatePropagatesUtf8ToChildPython(monkeypatch):
    from tests import run as entrypoint

    monkeypatch.setenv("PYTHONUTF8", "0")
    gate = entrypoint.Gate(
        name="utf8-probe",
        tier="fast",
        install_pkg="none",
        cmd='python -c "import sys; sys.exit(0 if sys.flags.utf8_mode else 23)"',
    )
    monkeypatch.setitem(entrypoint.GATES, gate.name, gate)
    assert entrypoint.runGate(gate.name, dry_run=False, mp={}, strict=True) == 0


@pytest.mark.unit
def testPreflightIsolatesOutputsAndRestoresEnvironment(monkeypatch, tmp_path):
    from tests import run as entrypoint

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("DARTLAB_GATE_OUTPUT_DIR", "existing-output")
    created = []

    def failingTier(*args, **kwargs):
        output = Path(os.environ["DARTLAB_GATE_OUTPUT_DIR"])
        assert output.is_dir()
        assert output.parent == tmp_path / "dev-workspace"
        (output / "product-smoke-quick.json").write_text("task-owned", encoding="utf-8")
        created.append(output)
        raise RuntimeError("failed gate")

    monkeypatch.setattr(entrypoint, "runTier", failingTier)
    with pytest.raises(RuntimeError, match="failed gate"):
        entrypoint.main(["preflight"])
    assert os.environ["DARTLAB_GATE_OUTPUT_DIR"] == "existing-output"
    assert created and not created[0].exists()


@pytest.mark.unit
def test_realdataShardsMatchNightlyMatrix():
    """REALDATA_SHARDS 상수 ↔ ci-nightly.yml realdata-suite-full matrix 일치."""
    yaml_path = WORKFLOWS / "ci-nightly.yml"
    if not yaml_path.exists():
        pytest.skip("ci-nightly.yml 미존재")
    text = yaml_path.read_text(encoding="utf-8")
    # test_file 블록 추출 — multi-line `-` items
    in_block = False
    yaml_shards: set[str] = set()
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("test_file:"):
            in_block = True
            continue
        if in_block:
            m = re.match(r"-\s*([\w.]+\.py)", s)
            if m:
                yaml_shards.add(m.group(1))
            elif s and not s.startswith("-") and not s.startswith("#"):
                in_block = False
    if not yaml_shards:
        pytest.skip("realdata-suite-full matrix 미발견 (신형 dispatch 적용 전)")
    diff_dict = set(REALDATA_SHARDS) - yaml_shards
    diff_yaml = yaml_shards - set(REALDATA_SHARDS)
    assert not diff_dict and not diff_yaml, f"REALDATA_SHARDS 에만: {sorted(diff_dict)}\nYAML 에만: {sorted(diff_yaml)}"


@pytest.mark.unit
def testTestFastShardMatrixMatchesGates():
    """ci-fast.yml 의 test-fast shard 목록이 GATES 의 shards 와 같아야 모든 파일이 어느 러너에서든 돈다."""
    gate = GATES["test-fast"]
    text = (WORKFLOWS / "ci-fast.yml").read_text(encoding="utf-8")
    shards = re.findall(r"- gate: test-fast\s+shard: (\d+)/(\d+)", text)

    assert gate.matrix_param == "shard" and gate.shards > 1
    assert sorted(int(index) for index, _ in shards) == list(range(1, gate.shards + 1))
    assert {int(total) for _, total in shards} == {gate.shards}
    assert "format('--shard {0}', matrix.shard)" in text


@pytest.mark.unit
def testShardProblemRejectsMismatchedShard():
    from run import shardProblem

    gate = GATES["test-fast"]
    assert shardProblem(gate, f"1/{gate.shards}") is None
    assert shardProblem(gate, f"{gate.shards}/{gate.shards}") is None
    assert shardProblem(gate, f"1/{gate.shards + 1}") is not None
    assert shardProblem(gate, f"0/{gate.shards}") is not None
    assert shardProblem(gate, "abc") is not None
    assert shardProblem(GATES["format"], "1/2") is not None


@pytest.mark.unit
def testShardedGateRunPassesShardEnvironment(monkeypatch):
    """--shard 값은 cmd 를 바꾸지 않고 DARTLAB_TEST_SHARD 로 pytest 에 간다."""
    import run

    seen = {}

    def fakeRun(*args, env=None, **kwargs):
        seen["env"] = env

        class Done:
            returncode = 0

        return Done()

    monkeypatch.setattr(run, "_shellInvocation", lambda cmd: (([cmd],), {}))
    monkeypatch.setattr(run.subprocess, "run", fakeRun)
    assert run.runGate("test-fast", dry_run=False, mp={"shard": f"2/{GATES['test-fast'].shards}"}) == 0
    assert seen["env"]["DARTLAB_TEST_SHARD"] == f"2/{GATES['test-fast'].shards}"
    assert run.runGate("test-fast", dry_run=False, mp={"shard": "2/99"}) == 2


@pytest.mark.unit
def testPushCheckPythonFilesStayInsideLintScope(tmp_path, monkeypatch):
    import run

    monkeypatch.setattr(run, "REPO_ROOT", tmp_path)
    for rel in ("src/dartlab/a.py", "tests/b.py", "tests/_attempts/c.py", "blog/d.py"):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")
    changed = ["src/dartlab/a.py", "tests/b.py", "tests/_attempts/c.py", "blog/d.py", "tests/gone.py", "README.md"]

    assert run._pushCheckPythonFiles(changed) == ["src/dartlab/a.py", "tests/b.py"]


@pytest.mark.unit
def testQuickImpactedPytestTreatsNoMatchingMarkerAsPass(monkeypatch):
    """영향 테스트가 모두 test-fast 마커 밖이면 pytest 는 5 를 내지만 push 전 검사는 통과다."""
    import types
    from types import SimpleNamespace

    import run

    fakeIndexer = types.ModuleType("guard.indexer")
    fakeIndexer.selectImpactedTestTargets = lambda root, changed: {
        "mode": "selected",
        "targets": ["tests/fakeTarget"],
    }
    monkeypatch.setitem(sys.modules, "guard.indexer", fakeIndexer)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(run, "_changedFilesForImpact", lambda base: ["src/dartlab/x.py"])
    codes = iter([run.PYTEST_NO_TESTS_COLLECTED, 1])
    monkeypatch.setattr(run.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=next(codes)))

    assert run.runImpactedPytest(pythonVersion="3.12", base="origin/master", forceFull=False, quick=True) == 0
    assert run.runImpactedPytest(pythonVersion="3.12", base="origin/master", forceFull=False, quick=True) == 1


@pytest.mark.unit
def testQuickRootUsesParallelWorkersAndLocalFixtures(monkeypatch):
    """시험 루트가 단일 대상으로 선택돼도 전체 시험 부하와 자료 경로를 반영한다."""
    from types import ModuleType, SimpleNamespace

    import run

    indexer = ModuleType("guard.indexer")
    indexer.selectImpactedTestTargets = lambda root, changed: {"mode": "selected", "targets": ["tests"]}
    monkeypatch.setitem(sys.modules, "guard.indexer", indexer)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(run, "_changedFilesForImpact", lambda base: ["src/dartlab/x.py"])
    monkeypatch.delenv("GITHUB_WORKSPACE", raising=False)
    monkeypatch.delenv("DARTLAB_DATA_DIR", raising=False)

    def check(args, *, env, **kwargs):
        assert args[args.index("-n") + 1] == "2"
        assert run.Path(env["DARTLAB_DATA_DIR"]) == run.REPO_ROOT / "tests" / "fixtures"
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(run.subprocess, "run", check)
    assert run.runImpactedPytest(pythonVersion="3.12", base="origin/master", forceFull=False, quick=True) == 0


@pytest.mark.unit
def test_totalGateCountFrozen():
    """32 게이트 동결. 의도 없는 추가와 삭제를 방지한다."""
    assert len(GATES) == 32, f"게이트 수 변경: {len(GATES)} (의도된 변경이면 본 테스트도 수정)"


@pytest.mark.unit
def test_tierDistributionFrozen():
    from collections import Counter

    c = Counter(g.tier for g in GATES.values())
    assert dict(c) == {"fast": 18, "full": 6, "nightly": 8}, f"tier 분포 변경: {dict(c)}"


@pytest.mark.unit
def test_productSmokeDataModesKeepCiAndExternalSeparated():
    """Blocking CI product smoke must not depend on live HF availability."""
    run_product_wheel = (REPO_ROOT / "tests" / "audit" / "runProductSmokeWheel.py").read_text(encoding="utf-8")
    verify_wheel = (REPO_ROOT / ".github" / "scripts" / "verifyWheel.py").read_text(encoding="utf-8")

    assert "--data-mode fixtures" in GATES["smoke"].cmd
    assert '"fixtures"' in run_product_wheel
    assert '"fixtures"' in verify_wheel
    assert "--data-mode empty" in GATES["external-venv-smoke"].cmd


@pytest.mark.unit
def testReleaseExternalSmokeInstallsCandidateInsteadOfPreviousPypi():
    setup = " && ".join(GATES["external-venv-smoke"].setup)
    assert '"${GITHUB_REF_TYPE:-}" = "tag"' in setup
    assert "uv build --wheel --out-dir /tmp/dartlab-candidate-wheel" in setup
    assert "uv pip install --python /tmp/smoke-venv /tmp/dartlab-candidate-wheel/*.whl" in setup
    assert "else uv pip install --python /tmp/smoke-venv dartlab; fi" in setup


@pytest.mark.unit
@pytest.mark.parametrize("rel", DOC_TARGETS)
def test_docsGatesBlockInSync(rel):
    """사람용 문서의 gates:auto 블록 == GATES 렌더 (드리프트 차단).

    게이트 개수를 손으로 베껴 적어 어긋나는 회귀를 영구 차단.
    out of sync 시: `uv run python -X utf8 tests/run.py docs --write`.
    """
    path = REPO_ROOT / rel
    if not path.exists():
        pytest.skip(f"{rel} 미존재 (PR 머지 전 단계)")
    text = path.read_text(encoding="utf-8")
    start = text.find(GATES_BLOCK_START)
    end = text.find(GATES_BLOCK_END)
    assert start != -1 and end != -1 and start < end, (
        f"{rel}: gates:auto 마커 쌍 없음 — 마커 삽입 후 `tests/run.py docs --write`"
    )
    inner = text[start + len(GATES_BLOCK_START) : end].strip("\n")
    assert inner == renderGatesBlock(), f"{rel}: gates:auto 블록이 GATES 와 어긋남 — `tests/run.py docs --write` 실행"


@pytest.mark.unit
def testGateCommandsRunUnderPosixShell():
    """게이트 명령은 반드시 POSIX shell 로 돌아야 한다.

    명령 문자열은 CI 의 bash 를 전제로 쓰여 있다. 작은따옴표로 감싼 인자, `&&`,
    `$(...)`, 파이프가 그대로 들어 있다. 그런데 `subprocess.run(shell=True)` 는
    Windows 에서 `cmd.exe` 를 쓴다. `cmd.exe` 는 작은따옴표를 인용부호로 보지 않으므로

        pip install 'pandera[polars]>=0.29.0,<0.33'

    의 `>` 가 리다이렉션이 되어 repo 루트에 `0.29.0` 이라는 빈 파일이 생기고,
    `pytest -m 'unit and not requires_data'` 는 마커 표현식이 네 조각으로 쪼개져 죽는다.
    그래서 이 도구가 운영자 기계에서 늘 빨간불이었다. 강행규칙이 가리키는 "CI 게이트
    SSOT" 가 정작 로컬에서 못 도는 상태였고, 그 침묵이 회귀를 CI 까지 흘려보냈다.

    여기 고정하는 것은 Windows 에서 bash 를 명시해 부른다는 것 하나다.
    """
    import runpy

    module = runpy.run_path(str(REPO_ROOT / "tests" / "run.py"))
    invocation = module["_shellInvocation"]

    args, kwargs = invocation("echo hi")

    if os.name == "nt":
        assert kwargs == {}, "Windows 에서는 shell=True 를 쓰지 않는다"
        assert isinstance(args[0], list) and args[0][0].lower().endswith(("bash", "bash.exe")), (
            f"POSIX shell 이 아니다: {args[0]!r}"
        )
        assert args[0][1] == "-c"
    else:
        assert kwargs.get("shell") is True


@pytest.mark.unit
def testQuotedGateArgsSurviveTheShell():
    """따옴표 안의 부등호가 리다이렉션으로 새지 않는지 실제로 돌려서 본다."""
    import runpy
    import subprocess
    import tempfile

    module = runpy.run_path(str(REPO_ROOT / "tests" / "run.py"))
    invocation = module["_shellInvocation"]

    with tempfile.TemporaryDirectory() as work:
        args, kwargs = invocation("python -c \"import sys; print(sys.argv[1])\" 'pkg>=1.2,<3'")
        proc = subprocess.run(*args, cwd=work, capture_output=True, text=True, **kwargs)

        assert proc.returncode == 0, proc.stderr
        assert proc.stdout.strip() == "pkg>=1.2,<3", proc.stdout
        assert not list(pathlib.Path(work).iterdir()), "리다이렉션으로 잔재 파일이 생겼다"


@pytest.mark.unit
def testWheelSmokeVerifiesOnlyTheFreshlyBuiltWheel():
    """wheel 검증 게이트가 낡은 산출물을 검사하지 못하게 못 박는다.

    예전 명령은 `dist` 에 바로 굽고 사전순 첫 파일을 골랐다. CI 는 폴더가 비어 있어 늘
    갓 구운 것을 집었지만, 로컬에는 옛 wheel 이 남아 있어 몇 버전 전 pyodide wheel 을
    검사했다. 그 낡은 wheel 에는 이후 추가된 엔진이 없어 공개 표면 검사가 실패했고,
    그제서야 게이트가 엉뚱한 파일을 보고 있었음이 드러났다.

    릴리즈를 막아 서는 게이트가 낡은 산출물을 통과시키면 그것은 게이트가 아니다.
    빈 폴더에 굽고, 거기 wheel 이 정확히 하나임을 확인한 뒤 그것만 검사한다.
    """
    gate = GATES["wheel-smoke"]
    setup = " ".join(gate.setup)

    assert "--outdir dist/wheelSmoke" in setup, "전용 폴더에 굽지 않는다"
    assert "dist/wheelSmoke" in setup.split("&&")[0] or setup.startswith("rm"), "굽기 전에 폴더를 비우지 않는다"
    assert "head -n1" not in gate.cmd, "사전순 첫 파일을 집으면 낡은 산출물을 검사한다"
    assert "wc -l" in gate.cmd and "-eq 1" in gate.cmd, "wheel 이 정확히 하나인지 확인하지 않는다"


@pytest.mark.unit
def test_buildShellCommandSkipsPkgInstallLocallyWhenEnvSet(monkeypatch):
    """로컬 skip env 가 켜지면 dartlab 재설치 세그먼트만 빠지고 deps 설치는 유지된다."""
    from tests.run import GATES, buildShellCommand

    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("DARTLAB_GATE_INSTALL", raising=False)
    monkeypatch.setenv("DARTLAB_SKIP_PKG_INSTALL", "1")

    lint = buildShellCommand(GATES["lint"], {})
    assert "pip install -e ." not in lint
    assert "pip install --upgrade pip" in lint or "python -m pip install" in lint

    testFast = buildShellCommand(GATES["test-fast"], {})
    assert " && pip install . && " not in f" {testFast} "
    assert "pytest tests/" in testFast


@pytest.mark.unit
def test_buildShellCommandNeverSkipsInstallOnCi(monkeypatch):
    """CI(GITHUB_ACTIONS)에서는 skip env 가 있어도 설치 세그먼트가 반드시 유지된다."""
    from tests.run import GATES, buildShellCommand

    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("DARTLAB_SKIP_PKG_INSTALL", "1")

    lint = buildShellCommand(GATES["lint"], {})
    assert "pip install -e ." in lint

    testFast = buildShellCommand(GATES["test-fast"], {})
    assert "pip install ." in testFast


@pytest.mark.unit
def testFastGateExcludesHeavyAndExternalTestClasses():
    """fast unit 선택이 모듈 수준 unit에 겹친 heavy 테스트를 실행하지 않는다."""
    command = GATES["test-fast"].cmd

    assert "and not network" in command
    assert "not requires_data" in command
    assert "and not heavy" in command
    assert "and not realData" in command
    assert "and not freshInstall" in command


@pytest.mark.unit
def testUnitTierEnforcesOfflineBeforeFixtureSetup() -> None:
    """Regression for #105: unit tier에는 strict socket guard가 항상 켜져 있다."""
    import os

    from dartlab.core.offlineGuard import isOfflineEnforced

    assert isOfflineEnforced()
    assert os.environ["DARTLAB_NO_HF_DOWNLOAD"] == "1"


@pytest.mark.unit
def test_buildShellCommandDefaultKeepsInstallWithoutEnv(monkeypatch):
    """env 미설정(수동 gate/tier 호출)이면 종전 동작 그대로 설치한다."""
    from tests.run import GATES, buildShellCommand

    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.delenv("DARTLAB_SKIP_PKG_INSTALL", raising=False)
    monkeypatch.delenv("DARTLAB_GATE_INSTALL", raising=False)

    lint = buildShellCommand(GATES["lint"], {})
    assert "pip install -e ." in lint
