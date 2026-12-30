"""dartlab CI 단일 진입점 — 로컬·CI 가 동일 명령으로 전체 게이트 실행.

본 파일은 ci-fast + ci-full + ci-nightly 게이트의 SSOT (`GATES` dict).
.github/workflows/ci-*.yml 은 matrix 디스패치만 담당하고, 실제 deps·env·cmd 는
모두 GATES dict 에서 가져온다. dict ↔ matrix drift 는 tests/audit/
test_runEntrypoint.py 가 차단하고, 게이트 개수·tier 분포도 같은 파일이 동결한다.
추적하는 POLICY.md의 게이트 표는 손으로 적지 않고
`tests/run.py docs --write` 가 GATES 에서 렌더한 `gates:auto` 블록으로 채운다 —
숫자를 베껴 적던 27↔34 류 드리프트를 구조적으로 0 으로 만든다.

# Capabilities
1. `gate <name>` — 단일 게이트 실행 (CI matrix 호출용)
2. `tier <fast|full|nightly>` — 한 tier 의 blocking 게이트 전체
3. `preflight` — tier fast 의 blocking 만 (push 전 검증)
4. `list` — 전체 게이트 표 출력
5. `audit-self` — GATES 무결성 점검 (dup name · 미정의 tier · 모순)
6. `docs [--write]` — 사람용 문서의 게이트 표를 GATES 에서 렌더·동기화 (가드: test_runEntrypoint)
7. `impacted-pytest`: Guard Index 로 고른 영향 테스트 (ci-full test-full 용)
8. `push-check [--base origin/master]`: 검사용 브랜치(check/*) push 전 빠른 검사. 바뀐 .py 의
   ruff format·check 와 영향 받는 test-fast 테스트만 실행한다. 전체는 GitHub CI Fast 가 검사한다

# Args
서브명령마다 다름. `gate` 는 `--dry-run` 으로 명령 문자열만 출력 (실행 안 함).
matrix 인자 (`--python`, `--test`, `--os`, `--shard`) 는 해당 gate 만 사용.

# Example
    uv run python -X utf8 tests/run.py preflight
    uv run python -X utf8 tests/run.py gate format
    uv run python -X utf8 tests/run.py gate test-full --python 3.13
    uv run python -X utf8 tests/run.py gate realdata-suite --test test_ai.py
    uv run python -X utf8 tests/run.py gate test-fast --shard 3/8
    uv run python -X utf8 tests/run.py push-check
    uv run python -X utf8 tests/run.py audit-self

# Returns
exit code 0 = 모든 명령 0. blocking=False gate 는 fail 해도 0 유지.

# Guide
- 신규 게이트 추가: GATES dict 에 `Gate(...)` 한 줄 + 해당 tier 의 ci-*.yml
  matrix.gate 에 항목 한 줄. 둘 중 하나만 추가하면 audit-self fail.
- 기존 게이트 명령 변경: 본 파일만 수정. YAML 은 손대지 않음.
- blocking=False 게이트는 fail 해도 PR 차단 안 함 (정보 표시용).
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import tomllib
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

REPO_ROOT = Path(__file__).resolve().parent.parent

Tier = Literal["fast", "full", "nightly"]


@dataclass(frozen=True)
class Gate:
    """단일 CI 게이트 정의 — deps + setup + cmd + env 4 종 SSOT.

    matrix-driven 게이트 (test-full / cross-os-smoke / realdata-suite) 의 cmd
    는 `{python}` / `{os}` / `{test_file}` 같은 placeholder 를 가질 수 있고,
    --python / --os / --test 인자로 채워진다. test-fast 는 cmd 를 바꾸지 않고
    --shard I/N 을 환경변수 DARTLAB_TEST_SHARD 로 넘긴다(tests/shard.py).
    """

    name: str
    tier: Tier
    deps: tuple[str, ...] = ()
    install_pkg: Literal["editable", "non-editable", "none"] = "editable"
    setup: tuple[str, ...] = ()
    cmd: str = ""
    env: dict[str, str] = field(default_factory=dict)
    blocking: bool = True
    runner: str = "ubuntu-latest"
    fetch_depth: int = 1
    timeout_minutes: int = 20
    matrix_param: str | None = None  # "python" | "os" | "test" | "shard". None 이면 단일 잡
    # matrix_param="shard" 게이트를 CI 에서 나누는 러너 수. 로컬 tier 는 나누지 않고 한 번에 돈다.
    shards: int = 1


# 헬퍼 dep 묶음 — 반복 줄임.
PYTEST_CORE = ("pytest", "pytest-asyncio", "pytest-cov", "hypothesis")
PYTEST_PARALLEL = (*PYTEST_CORE, "pytest-xdist", "pytest-benchmark")
DEV_SCHEMA_SNAPSHOT = (
    "pandera[polars]>=0.29.0,!=0.32.0,<0.33",
    "vcrpy>=6.0.0",
    "syrupy>=4.7.0",
)  # <0.32: 0.32.0 isin 빌트인 회귀 (pyproject 주석 참조)
# pyproject 의 mcp 범위와 같게 둔다. 예전에는 <1.28.2 로 따로 묶여 있어 pyproject 가 mcp 2.x 를
# 허용한 동안 시험은 1.28 만 돌았고, PyPI 사용자가 받는 2.2.0 의 서버 시작 실패를 잡지 못했다.
MCP_PIN = ("mcp[cli]>=1.0,!=1.27.1,<2",)

# test-fast 가 고르는 테스트. 모듈 전체가 unit인 파일 안에서도 개별 테스트는 heavy를 추가할 수
# 있다. unit만 고르면 격리 venv와 wheel 의존성을 설치하는 heavy 테스트까지 들어와 fast job을
# 20분 이상 붙잡으므로 모든 비 fast 분류를 명시적으로 제외한다. push 전 빠른 검사도 같은 식을 쓴다.
TEST_FAST_MARKERS = "unit and not network and not requires_data and not heavy and not realData and not freshInstall"
TEST_FAST_IGNORES = (
    "tests/_attempts",
    "tests/test_fixture_analysis_real.py",
    "tests/test_fixture_credit_real.py",
    "tests/test_fixture_story_real.py",
    "tests/realData",
)
# push 전 빠른 검사에서 대상 파일이 이 수 이하이면 xdist 워커 없이 한 프로세스로 실행한다.
QUICK_SERIAL_TARGETS = 8
# pytest 종료 코드 5: 선택된 테스트가 하나도 없다(pytest.ExitCode.NO_TESTS_COLLECTED).
PYTEST_NO_TESTS_COLLECTED = 5

# Realdata 20 shard — ci-nightly.yml realdata-suite-full matrix 와 1:1.
REALDATA_SHARDS = (
    "test_ai.py",
    "test_analysis.py",
    "test_analysisAxes.py",
    "test_companyExhaustive.py",
    "test_companyFacade.py",
    "test_companyTopics.py",
    "test_credit.py",
    "test_creditAxes.py",
    "test_freshInstall.py",
    "test_gather.py",
    "test_gatherAxes.py",
    "test_industry.py",
    "test_macro.py",
    "test_macroAxes.py",
    "test_quant.py",
    "test_story.py",
    "test_scan.py",
    "test_scanAxes.py",
    "test_search.py",
    "test_topLevelApi.py",
)


# ──────────────────────────────────────────────────────────────────────────
# GATES — ci-*.yml matrix.gate 와 1:1. 개수·tier 분포·YAML 일치는 모두
# test_runEntrypoint.py 가 동결한다 (의도 없는 추가/삭제·드리프트 차단).
# ──────────────────────────────────────────────────────────────────────────


def _typecheckSetup() -> tuple[str, ...]:
    """선택 기능도 프로젝트의 실제 패키지 선언으로 검사한다."""
    with (REPO_ROOT / "pyproject.toml").open("rb") as stream:
        extras = tomllib.load(stream)["project"]["optional-dependencies"]
    # 뉴스 모델의 타입은 배포 wheel에 있다. 정적 검사에서는 GPU 런타임을 설치할 필요가 없다.
    models = extras["narrative"]
    optional = [item for group, items in extras.items() if group != "narrative" for item in items]
    return (
        "python -m pip install " + shlex.join(optional),
        'python -m pip install --no-deps --target "${DARTLAB_TYPE_DIR:?}" ' + shlex.join(models),
    )


GATES: dict[str, Gate] = {
    # ─ Tier 1 — Fast ──────────────────────────────────────────────────────
    "format": Gate(
        name="format",
        tier="fast",
        deps=("ruff==0.11.6",),
        install_pkg="none",
        cmd="ruff format --check src/dartlab/ tests/ --exclude tests/_attempts",
    ),
    "lint": Gate(
        name="lint",
        tier="fast",
        deps=("ruff==0.11.6", "pyyaml", "networkx", "import-linter"),
        install_pkg="editable",
        fetch_depth=2,
        cmd=(
            "ruff check src/dartlab/ tests/ --exclude tests/_attempts && "
            "python -X utf8 tests/audit/releasePolicy.py --ref HEAD && "
            "python -X utf8 tests/audit/noScriptsDir.py && "
            "python -X utf8 blog/_scripts/blogMediaGate.py --ref HEAD && "
            "python -X utf8 tests/audit/workspaceHygiene.py && "
            "python -X utf8 tests/audit/temporaryPlanBoundary.py && "
            "python -X utf8 tests/audit/checkSilentFail.py && "
            # checkSilentFail 은 "파일 부재 시 빈 값" 한 종류만 본다. 라이브러리에서
            # 실제로 지배적인 침묵은 광범위 catch 가 원인을 버리고 대체값을 돌려주는
            # 모양이라 별도로 센다. 통과 조건은 흐름 변경이 아니라 원인 한 줄 기록이다.
            "python -X utf8 tests/audit/silentSubstitute.py && "
            # 계약을 좁히면서 옛 이름을 부르던 소비처를 같이 안 고치면, 넓은 catch 가 그
            # AttributeError 를 지워 사용자 표면이 통째로 죽은 채 초록불이 된다. 2026-07-28
            # 하루에 열두 번 나왔다(보고서 백지 · 차트 다섯 · spec 생성기 일곱 · DCF 도구).
            "python -X utf8 tests/audit/deadCompanyAccessor.py && "
            "python tests/audit/stale_references.py && "
            "python -X utf8 tests/audit/lint_camelcase_ast.py --changed --strict && "
            # baseline 은 2-cycle 목록이다. 예전에는 개수만 적고 늘어나도 WARN 만 찍은
            # 뒤 0 을 돌려줬고, 게이트마저 실패를 삼켜 5 에서 10 으로 느는 동안 아무도
            # 몰랐다. 이제 baseline 밖 신규 cycle 이 생기면 여기서 멈춘다.
            "python -X utf8 tests/audit/cycleScan.py && "
            # import-linter 는 캐시 경로를 설정 파일에서 읽지 않는다. 루트 `.import_linter_cache/`
            # 대신 도구 캐시 폴더로 보낸다.
            "lint-imports --cache-dir .cache/import-linter && "
            # 키가 줄번호를 담던 동안에는 무관한 편집이 유령 위반을 만들어 strict 를
            # 걸 수 없었다. 키를 함수명 기반으로 바꾸고 사전 오류를 바로잡아 신규가
            # 0 이 된 지금은 조언이 아니라 차단으로 세운다.
            "python -X utf8 tests/audit/namingConsistency.py --strict && "
            "python -X utf8 tests/audit/checkEngineSpecSchema.py && "
            "python -X utf8 tests/audit/valuationPublishLint.py --strict && "
            "python -X utf8 tests/audit/dossierVerdictLint.py --strict && "
            "python -X utf8 tests/audit/deprecationAudit.py && "
            "python -X utf8 tests/audit/staleImports.py --check && "
            "python -X utf8 tests/audit/axisDeclaredCoverage.py --check --quiet && "
            "python -X utf8 tests/audit/workbenchPurity.py --check && "
            # 파일 크기 룰 3. 800 줄 초과 단일 파일 회귀를 차단한다. baseline 은 부채
            # 원장이라 baseline 밖 신규 위반만 fail 한다. 예전에는 providers 와 dataHub
            # 두 폴더만 걸려 있어 나머지 엔진이 무방비로 자랐다. 대상을 src/dartlab
            # 전역으로 올리고 baseline 을 그 superset 으로 잡아 기존 보장은 그대로 두면서
            # 어느 엔진에서든 새 위반이 들어오지 못하게 한다.
            "python -X utf8 tests/audit/folderSize.py src/dartlab "
            "--baseline tests/audit/_baselines/libSize.json && "
            # `__init__` 은 재export 파사드여야 하고 로직은 형제 모듈이 소유한다.
            # 대상을 전역으로 올려 어느 엔진에서든 새 위반이 들어오지 못하게 한다.
            "python -X utf8 tests/audit/initThin.py src/dartlab "
            "--baseline tests/audit/_baselines/libInitThin.json && "
            "python -X utf8 tests/audit/untrustedWrapAudit.py --strict && "
            "python -X utf8 tests/audit/checkAgentBoundary.py --strict && "
            # 색상 SSOT 가드 — 브랜드색(#ff3f6f/#fb923c/#ec4899/#ea4647) 토큰 우회 하드코딩 회귀 차단(baseline-ratchet).
            # node 는 CI 러너 기본 제공, 가드는 readdirSync 라 node 버전 무관.
            "node tests/audit/checkColorSsot.mjs"
        ),
    ),
    "architecture-pilot": Gate(
        name="architecture-pilot",
        tier="fast",
        fetch_depth=0,
        deps=(*PYTEST_PARALLEL, *MCP_PIN, "networkx", "pyyaml"),
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="python -X utf8 tests/audit/architecturePilot.py",
    ),
    "architecture-l0-l15": Gate(
        name="architecture-l0-l15",
        tier="fast",
        # cycleScan._findCycles 가 networkx 로 3+ 모듈 cycle 을 잡는다. lint 게이트에만
        # 선언돼 있어 이 게이트와 test-fast 에서 ModuleNotFoundError 로 죽고 있었다.
        deps=(*PYTEST_PARALLEL, "networkx"),
        install_pkg="editable",
        env={"DARTLAB_PROVIDER_SCOPE": "dart,edgar"},
        cmd="python -X utf8 tests/audit/dartlabGuard.py strict --scope l0-l15 --providers dart,edgar",
    ),
    "typecheck": Gate(
        name="typecheck",
        tier="fast",
        deps=("pyright==1.1.414",),
        setup=_typecheckSetup(),
        # 편집 설치의 .pth가 후보 src만 모듈 탐색 경로에 추가하면 같은 파일도 다르게 판정된다.
        install_pkg="non-editable",
        fetch_depth=0,
        cmd="python -X utf8 tests/audit/checkDiagnostics.py typecheck",
    ),
    "smoke": Gate(
        name="smoke",
        tier="fast",
        install_pkg="editable",
        cmd=(
            'python -c "import dartlab; '
            "missing=[n for n in dartlab.__all__ if not hasattr(dartlab,n)]; "
            "import sys; (sys.exit(f'public API missing: {missing}') if missing else None); "
            "from dartlab import Company; assert callable(Company); "
            "print(f'smoke OK — {len(dartlab.__all__)} symbols')\" && "
            "python -X utf8 tests/audit/publicApiCoverage.py && "
            "python -X utf8 tests/audit/memoryBudgetAudit.py && "
            "python -X utf8 tests/audit/productSmoke.py --suite quick --data-mode fixtures "
            '--import-mode source --json-out "${DARTLAB_GATE_OUTPUT_DIR:-.}/product-smoke-quick.json"'
        ),
    ),
    "test-fast": Gate(
        name="test-fast",
        tier="fast",
        # networkx: tests/architecture/test_cycleScan.py 와 test_no_cycles.py 가
        # cycleScan._findCycles 를 통해 요구한다.
        deps=(*PYTEST_PARALLEL, *DEV_SCHEMA_SNAPSHOT, *MCP_PIN, "networkx"),
        install_pkg="non-editable",
        env={
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "PYTEST_MEMORY_LIMIT_MB": "1900",
            "DARTLAB_TEST_LOCKED": "1",
            # Polars 네이티브 할당자가 놓은 페이지를 바로 OS 로 돌려주게 한다. 이 셋이
            # 없으면 워커가 파일을 이어 돌면서 RSS 가 단조 증가해 1900MB 가드에 걸려
            # 죽는다. 죽는 자리는 그때그때 다른 파일이라 결함처럼 보이지만 원인은 누적이다.
            # tests/test-lock.sh 가 같은 셋을 export 하는데 이 게이트는 그 스크립트를
            # 거치지 않아 못 받고 있었다.
            "MIMALLOC_PURGE_DELAY": "0",
            "MIMALLOC_PURGE_DECOMMITS": "1",
            "MALLOC_CONF": "dirty_decay_ms:0,muzzy_decay_ms:0",
        },
        cmd=(
            # DartLab import는 worker마다 Polars/Rust heap을 소유한다. auto는 운영자
            # Windows에서 16 worker를 띄워 무관한 callable import를 동시 OOM으로
            # 무너뜨렸다. CLAUDE.md 메모리 가드와 같은 상한을 CI 진입점에도 적용한다.
            "pytest tests/ -n 2 --dist loadfile --tb=short "
            f"-m '{TEST_FAST_MARKERS}' "
            + "".join(f"--ignore={path} " for path in TEST_FAST_IGNORES)
            + "--benchmark-disable --no-cov"
        ),
        # 묶음 하나의 제한이다. 한 러너에서 27~30분 걸리던 것을 ci-fast.yml matrix 의
        # shard 1/8~8/8 로 나눴다. 로컬 tier 는 나누지 않고 한 번에 돈다.
        timeout_minutes=15,
        matrix_param="shard",
        shards=8,
    ),
    "wheel-smoke": Gate(
        name="wheel-smoke",
        tier="fast",
        deps=("uv",),
        install_pkg="none",
        # 갓 구운 것만 남는 빈 폴더에 짓는다. 예전에는 `dist` 에 바로 굽고
        # `ls dist/*.whl | head -n1` 로 골랐다. CI 는 폴더가 비어 있어 문제가 없었지만
        # 로컬에는 옛 wheel 이 남아 있어 사전순 첫 파일, 즉 몇 버전 전 pyodide wheel 을
        # 검사했다. 릴리즈를 막아 서는 게이트가 낡은 산출물을 검사하고 통과시키면
        # 그것은 게이트가 아니다. 실제로 그 낡은 wheel 에는 없는 엔진이 있어 잡혔다.
        setup=(
            "rm -rf dist/wheelSmoke",
            "uv run --with build python -m build --wheel --outdir dist/wheelSmoke",
        ),
        cmd=(
            "WHL=$(ls dist/wheelSmoke/*.whl) && "
            'test "$(echo "$WHL" | wc -l)" -eq 1 && '
            'python -X utf8 .github/scripts/verifyWheel.py "$WHL"'
        ),
    ),
    "quality-gate": Gate(
        name="quality-gate",
        tier="fast",
        deps=("radon", "vulture"),
        install_pkg="none",
        cmd=("python tests/audit/qualityGate.py && python -X utf8 src/dartlab/skills/measureProgress.py"),
        # baseline 이 실재하는 자리를 가리키게 된 뒤 blocking 으로 올린다. 예전에는 금지된
        # `scripts/` 를 baseline 으로 봐서 늘 실패했고, non-blocking 이라 아무도 안 봤다.
        # 이제 복잡도와 죽은 코드는 줄어드는 방향으로만 갱신된다.
        blocking=True,
    ),
    "security": Gate(
        name="security",
        tier="fast",
        deps=("pip-audit", "uv"),
        # 출시 전 후보는 PyPI에 등록되지 않았다. 실제 설치 의존성 전체를 엄격 모드로 감사한다.
        install_pkg="none",
        setup=("python -m pip install --only-deps .",),
        # 새 설치판과 lockfile은 버전이 다를 수 있다. Python과 두 npm lock을 모두 검사한다.
        fetch_depth=0,
        cmd="python -X utf8 tests/audit/checkDiagnostics.py security",
    ),
    "deps-check": Gate(
        name="deps-check",
        tier="fast",
        deps=("deptry",),
        install_pkg="editable",
        fetch_depth=0,
        cmd="python -X utf8 tests/audit/checkDiagnostics.py deps-check",
    ),
    "notebooks": Gate(
        name="notebooks",
        tier="fast",
        # notebookContract 는 skill spec frontmatter 를 읽어 pyyaml 이 필요하다. dartlab 자체는
        # 설치하지 않는다(Company 1 개 = 수백 MB. 게이트는 소스를 ast 로만 읽는다).
        deps=("pyyaml",),
        install_pkg="none",
        # validateNotebooks 는 ast.parse(문법)만 본다. notebookContract 는 셀이 부르는 심볼이
        # 공개 계약(engines capabilityRefs + dartlab.__all__) 안인지 본다. 미등재 내부 메서드가
        # 공개 노트북으로 새어 나가던 구멍(2026-07-09 c.audit 사건)을 막는다.
        cmd=("python tests/audit/validateNotebooks.py && python -X utf8 tests/audit/notebookContract.py"),
    ),
    "snapshot-regression": Gate(
        name="snapshot-regression",
        tier="fast",
        deps=(*PYTEST_CORE, "syrupy"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="pytest tests/cli/test_output_snapshots.py -v --tb=short --no-cov",
        timeout_minutes=5,
    ),
    "schema-drift": Gate(
        name="schema-drift",
        tier="fast",
        deps=(*PYTEST_CORE, "pandera[polars]>=0.29.0,!=0.32.0,<0.33"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="pytest tests/gather/dart/test_schemas.py -v --tb=short --no-cov",
        timeout_minutes=5,
    ),
    "eval-rule": Gate(
        name="eval-rule",
        tier="fast",
        deps=("pytest", "pytest-asyncio", "pytest-cov"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="pytest tests/_evals/test_eval_smoke.py -v --tb=short --no-cov",
        timeout_minutes=5,
        blocking=True,
    ),
    # T11-2 — eval full (live judge) 는 nightly 로 분리. smoke 만 fast PR gate.
    "eval-full": Gate(
        name="eval-full",
        tier="nightly",
        deps=("pytest", "pytest-asyncio", "pytest-cov"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="pytest tests/_evals/test_eval_live.py -v --tb=short --no-cov",
        timeout_minutes=30,
        blocking=False,  # nightly — 실패 시 알람만, PR 차단 X
    ),
    "mutation-smoke": Gate(
        name="mutation-smoke",
        tier="fast",
        deps=("pytest", "pytest-asyncio", "hypothesis"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="python -X utf8 tests/audit/mutationSmoke.py",
        timeout_minutes=5,
    ),
    "test-coverage-gate": Gate(
        name="test-coverage-gate",
        tier="fast",
        install_pkg="none",
        fetch_depth=0,
        cmd=("python -X utf8 tests/audit/testCoverageGate.py --diff --fail-on-missing --limit 30"),
        timeout_minutes=5,
    ),
    # ─ Tier 2 — Full ──────────────────────────────────────────────────────
    "test-full": Gate(
        name="test-full",
        tier="full",
        matrix_param="python",
        # networkx: tests/architecture/test_cycleScan.py 와 test_no_cycles.py 가
        # cycleScan._findCycles 를 통해 요구한다.
        deps=(*PYTEST_PARALLEL, *DEV_SCHEMA_SNAPSHOT, *MCP_PIN, "networkx", "pytest-timeout"),
        install_pkg="non-editable",
        env={
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "PYTEST_MEMORY_LIMIT_MB": "1900",
            "DARTLAB_TEST_LOCKED": "1",
        },
        cmd="python -X utf8 tests/run.py impacted-pytest --python {python}",
        timeout_minutes=60,
    ),
    "fixture-integration": Gate(
        name="fixture-integration",
        tier="full",
        deps=("pytest", "pytest-asyncio", "hypothesis", "pytest-benchmark"),
        install_pkg="editable",
        env={
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "PYTEST_MEMORY_LIMIT_MB": "5000",
            "DARTLAB_TEST_LOCKED": "1",
        },
        cmd=(
            "for f in tests/_fixtures/test_analysis_real.py tests/_fixtures/test_credit_real.py "
            "tests/_fixtures/test_story_real.py; do "
            'echo "=== $f ==="; '
            'pytest "$f" --tb=short -q --benchmark-disable -p no:cacheprovider || exit 1; '
            "done"
        ),
        timeout_minutes=15,
    ),
    "cross-os-smoke": Gate(
        name="cross-os-smoke",
        tier="full",
        matrix_param="os",
        deps=("pytest", "pytest-asyncio", "hypothesis", "build", "pytest-cov", "pytest-benchmark"),
        install_pkg="editable",
        env={"PYTHONIOENCODING": "utf-8", "DARTLAB_TEST_LOCKED": "1"},
        cmd=(
            "python -X utf8 -m pytest tests/core/test_bundledResources.py "
            'tests/audit/test_wheelPackaging.py -m "unit and not heavy" --tb=short '
            "--no-cov --benchmark-disable && "
            "python -X utf8 tests/audit/checkSilentFail.py"
        ),
    ),
    "product-smoke-wheel": Gate(
        name="product-smoke-wheel",
        tier="full",
        deps=("uv",),
        install_pkg="none",
        env={"PYTHONUNBUFFERED": "1"},
        cmd="python -X utf8 tests/audit/runProductSmokeWheel.py",
        timeout_minutes=30,
    ),
    "realdata-plan": Gate(
        name="realdata-plan",
        tier="full",
        install_pkg="none",
        fetch_depth=0,
        env={"DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures"},
        cmd=(
            "python -X utf8 .github/scripts/ops/planRealdata.py > /tmp/tests.json && "
            "cat /tmp/tests.json && "
            "COUNT=$(python -c \"import json; print(len(json.load(open('/tmp/tests.json'))))\") && "
            'echo "tests=$(cat /tmp/tests.json)" >> "${GITHUB_OUTPUT:-/dev/null}" && '
            'if [ "$COUNT" -gt 0 ]; then '
            'echo hasAny=true >> "${GITHUB_OUTPUT:-/dev/null}"; '
            "python -m pip install --upgrade pip && "
            "pip install -e . && "
            "python -X utf8 .github/scripts/ops/prepareRealdataScanCache.py; "
            'else echo hasAny=false >> "${GITHUB_OUTPUT:-/dev/null}"; fi'
        ),
    ),
    "realdata-suite": Gate(
        name="realdata-suite",
        tier="full",
        matrix_param="test",
        deps=("pytest", "pytest-asyncio", "pytest-rerunfailures", "hypothesis"),
        install_pkg="editable",
        env={
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "PYTEST_MEMORY_LIMIT_MB": "6000",
            "DARTLAB_TEST_LOCKED": "1",
        },
        cmd="bash tests/test-realdata.sh tests/realData/{test_file} -v --tb=short",
        timeout_minutes=30,
    ),
    # ─ Tier 3 — Nightly ───────────────────────────────────────────────────
    "test-full-nightly": Gate(
        name="test-full-nightly",
        tier="nightly",
        deps=(*PYTEST_PARALLEL, *DEV_SCHEMA_SNAPSHOT, *MCP_PIN, "networkx", "pytest-timeout"),
        install_pkg="non-editable",
        env={
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "PYTEST_MEMORY_LIMIT_MB": "1900",
            "DARTLAB_TEST_LOCKED": "1",
        },
        cmd="python -X utf8 tests/run.py impacted-pytest --python 3.12 --force-full",
        timeout_minutes=60,
    ),
    "guard-full-census": Gate(
        name="guard-full-census",
        tier="nightly",
        deps=(*PYTEST_PARALLEL, "networkx"),  # tests/audit/cycleScan.py 가 cycle 탐지에 networkx 를 쓴다
        install_pkg="editable",
        env={"DARTLAB_PROVIDER_SCOPE": "dart,edgar"},
        fetch_depth=2,
        cmd=(
            "python -X utf8 tests/audit/dartlabGuard.py full --baseline tests/audit/_baselines/dartlabGuard.json"
            " && python -X utf8 tests/audit/architecturePilot.py --census"
        ),
        timeout_minutes=15,
    ),
    "realdata-suite-full": Gate(
        name="realdata-suite-full",
        tier="nightly",
        matrix_param="test",
        deps=("pytest", "pytest-asyncio", "pytest-rerunfailures", "hypothesis"),
        install_pkg="editable",
        env={
            "DARTLAB_DATA_DIR": "${{ github.workspace }}/tests/fixtures",
            "PYTEST_MEMORY_LIMIT_MB": "6000",
            "DARTLAB_TEST_LOCKED": "1",
        },
        cmd="bash tests/test-realdata.sh tests/realData/{test_file} -v --tb=short",
        timeout_minutes=30,
    ),
    "external-venv-smoke": Gate(
        name="external-venv-smoke",
        tier="nightly",
        deps=("uv",),
        install_pkg="none",
        setup=(
            "uv venv /tmp/smoke-venv --python 3.12",
            # Publish가 재사용하는 tag 검증은 아직 PyPI에 없는 후보 wheel을 검사한다.
            # 이전 PyPI 버전의 결함 때문에 그 결함을 고친 후보 발행까지 막으면 안 된다.
            'if [ "${GITHUB_REF_TYPE:-}" = "tag" ]; then '
            "uv build --wheel --out-dir /tmp/dartlab-candidate-wheel && "
            "uv pip install --python /tmp/smoke-venv /tmp/dartlab-candidate-wheel/*.whl; "
            "else uv pip install --python /tmp/smoke-venv dartlab; fi",
        ),
        env={"PYTHONUNBUFFERED": "1"},
        cmd=(
            "/tmp/smoke-venv/bin/python -X utf8 tests/audit/productSmoke.py "
            "--suite release --data-mode empty --import-mode installed "
            "--json-out product-smoke-pypi-release.json"
        ),
        timeout_minutes=45,
    ),
    "freshInstall": Gate(
        name="freshInstall",
        tier="nightly",
        deps=("pytest", "pytest-asyncio", "pytest-rerunfailures", "hypothesis"),
        install_pkg="editable",
        env={"PYTEST_MEMORY_LIMIT_MB": "6000", "DARTLAB_TEST_LOCKED": "1"},
        cmd="bash tests/test-realdata.sh tests/realData/test_freshInstall.py -v --tb=short",
        timeout_minutes=30,
    ),
    "mutation-testing": Gate(
        name="mutation-testing",
        tier="nightly",
        deps=(*PYTEST_CORE, "pytest-benchmark", "mutmut==3.8.0"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        setup=("rm -rf .mutmut-cache mutants/",),
        cmd=(
            "mutmut run --max-children 2 && mutmut results > mutation-results.txt 2>&1 && head -100 mutation-results.txt"
        ),
        blocking=False,
        timeout_minutes=90,
    ),
    "dart-panel-only": Gate(
        name="dart-panel-only",
        tier="fast",
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="python -X utf8 tests/audit/dartPanelOnly.py",
        blocking=True,
        timeout_minutes=5,
    ),
    # T3-2 — benchmark weekly gate. nightly tier blocking=False (baseline ±10% 회귀만 알람)
    "benchmark-weekly": Gate(
        name="benchmark-weekly",
        tier="nightly",
        deps=("pytest", "pytest-benchmark"),
        install_pkg="editable",
        env={"DARTLAB_TEST_LOCKED": "1"},
        cmd="pytest tests/benchmarks/_scenarios/ -m benchmark --benchmark-only --benchmark-json=benchmark-results.json -v --tb=short",
        blocking=False,
        timeout_minutes=30,
    ),
}


# ──────────────────────────────────────────────────────────────────────────
# 실행 헬퍼
# ──────────────────────────────────────────────────────────────────────────


def _windowsPosixBash() -> str | None:
    """실행 가능한 Windows용 GNU bash 경로를 찾는다.

    `C:\\Windows\\System32\\bash.exe`는 WSL 배포판이 없을 때도 PATH에 잡히는
    실행용 shim이다. 이름만 보고 선택하면 모든 로컬 게이트가 실패하므로 실제
    `--version` 성공과 GNU bash 서명을 확인한다. PATH 다음에는 Git for Windows의
    표준 설치 위치를 확인한다.
    """
    candidates: list[Path] = []
    pathBash = shutil.which("bash")
    if pathBash:
        candidates.append(Path(pathBash))

    git = shutil.which("git")
    if git:
        gitRoot = Path(git).resolve().parent.parent
        candidates.extend((gitRoot / "bin" / "bash.exe", gitRoot / "usr" / "bin" / "bash.exe"))

    for envName, suffix in (
        ("ProgramFiles", Path("Git/bin/bash.exe")),
        ("LOCALAPPDATA", Path("Programs/Git/bin/bash.exe")),
    ):
        base = os.environ.get(envName)
        if base:
            candidates.append(Path(base) / suffix)

    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate).casefold()
        if key in seen or not candidate.is_file():
            continue
        seen.add(key)
        try:
            probe = subprocess.run(
                [str(candidate), "--version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        if probe.returncode == 0 and "GNU bash" in f"{probe.stdout}\n{probe.stderr}":
            return str(candidate)
    return None


def _shellInvocation(shellCmd: str) -> tuple[list[str] | str, dict[str, object]]:
    """조합한 POSIX 명령을 실제로 POSIX shell 로 돌리게 만든다.

    게이트 명령은 CI 의 bash 를 전제로 쓰여 있다. 작은따옴표로 감싼 인자,
    `&&`, `$(...)`, 파이프가 그대로 들어 있다. 그런데 `shell=True` 는 Windows 에서
    `cmd.exe` 를 쓴다. `cmd.exe` 는 작은따옴표를 인용부호로 보지 않으므로 이런 일이 났다.

        pip install 'pandera[polars]>=0.29.0,<0.33'

    여기서 `>` 가 리다이렉션이 되어 repo 루트에 `0.29.0` 이라는 빈 파일이 생기고,
    pip 은 망가진 인자를 받는다. `pytest -m 'unit and not requires_data'` 도 마커
    표현식이 네 조각으로 쪼개져 죽는다. 그래서 이 도구가 로컬에서 늘 빨간불이었고,
    강행규칙이 가리키는 "CI 27 게이트 SSOT" 가 정작 운영자 기계에서 못 돌았다.

    Windows 에서는 bash 를 명시해 부른다. 그 밖에서는 `shell=True` 그대로다.

    Args:
        shellCmd: 조합된 POSIX shell 명령 한 줄.

    Returns:
        `subprocess.run` 에 넘길 (위치 인자 목록, 키워드 인자) 짝.
    """
    if os.name != "nt":
        return [shellCmd], {"shell": True}
    bash = _windowsPosixBash()
    if bash is None:
        raise SystemExit(
            "게이트 명령은 POSIX shell 을 전제로 한다. bash 를 못 찾았다. Git for Windows 의 bash 를 PATH 에 넣어라."
        )
    return [[bash, "-c", shellCmd]], {}


def _skipPkgInstall() -> bool:
    """로컬 실행에서 dartlab 패키지 (재)설치 세그먼트를 생략할지 판정한다.

    CI(GITHUB_ACTIONS)는 게이트마다 fresh runner 라 항상 설치한다 (스킵 불가).
    로컬 공유 .venv 에서는 매 게이트의 `pip install -e .`/`pip install .` 이
    (a) 이미 editable 로 준비된 환경을 반복 파괴·재구성하는 낭비이고
    (b) 장시간 게이트(test-fast) 와 타 프로세스(uv sync 등)가 겹치면 import 가
    도중에 걷어내지는 경합원이다 (2026-08-04 preflight 4회 오탐 실측).
    preflight 가 로컬에서 DARTLAB_SKIP_PKG_INSTALL=1 을 기본 설정하며,
    DARTLAB_GATE_INSTALL=1 로 언제든 원문 동작을 강제 복원할 수 있다.
    """
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return False
    if os.environ.get("DARTLAB_GATE_INSTALL") == "1":
        return False
    return os.environ.get("DARTLAB_SKIP_PKG_INSTALL") == "1"


def buildShellCommand(gate: Gate, mp: dict[str, str]) -> str:
    """deps + setup + cmd 를 단일 shell 명령으로 조합. CI 와 로컬 동일.

    mp: matrix param 치환용. python=3.13 / test_file=test_ai.py / os=ubuntu 등.
    """
    parts: list[str] = []

    # 1. deps install
    if gate.deps:
        parts.append("python -m pip install --upgrade pip")
        deps_quoted = " ".join(shlex.quote(d) for d in gate.deps)
        parts.append(f"pip install {deps_quoted}")

    # 2. package install. dartlab 은 single base install SSOT (extras 그룹 금지).
    #    로컬 preflight 는 준비된 venv 를 신뢰하고 생략한다 (_skipPkgInstall docstring).
    if not _skipPkgInstall():
        if gate.install_pkg == "editable":
            parts.append("pip install -e .")
        elif gate.install_pkg == "non-editable":
            parts.append("pip install .")
    # "none" → 설치 안 함

    # 3. setup (wheel build · venv 생성 등)
    parts.extend(gate.setup)

    # 4. main cmd — placeholder 치환
    cmd = gate.cmd
    if gate.matrix_param == "python":
        py = mp.get("python", "3.12")
        cmd = cmd.format(python=py)
    elif gate.matrix_param == "test":
        cmd = cmd.format(test_file=mp.get("test", REALDATA_SHARDS[0]))
    # os 는 cmd 자체 변형 없음 (runner 만 다름)
    parts.append(cmd)

    return " && ".join(p for p in parts if p)


def resolveGateEnv(raw: dict[str, str], base: dict[str, str] | None = None) -> dict[str, str]:
    """GATES env 값을 현재 실행 환경에 맞게 해석한다.

    GitHub Actions expression 은 workflow YAML 안에서만 평가된다. ``tests/run.py`` 의
    GATES dict 값은 Python 런타임 문자열이므로, CI 에서는 ``GITHUB_WORKSPACE`` 로 직접
    치환해야 한다.
    """
    base_env = base or os.environ
    workspace = base_env.get("GITHUB_WORKSPACE")
    out: dict[str, str] = {}
    for key, value in raw.items():
        if "${{ github.workspace }}" in value:
            if not workspace:
                continue
            out[key] = value.replace("${{ github.workspace }}", workspace)
            continue
        if "${{" in value:
            continue
        out[key] = value
    return out


def shardProblem(gate: Gate, shard: str) -> str | None:
    """--shard I/N 값이 이 게이트에 맞지 않으면 이유를, 맞으면 None 을 돌려준다.

    N 은 GATES 의 shards 와 같아야 한다. ci-fast.yml matrix 의 shard 목록과 GATES 가
    어긋나면 일부 파일이 어느 러너에서도 돌지 않으므로 실행 전에 멈춘다.
    """
    if gate.matrix_param != "shard":
        return f"{gate.name}: --shard 는 matrix_param=shard 게이트만 받는다"
    head, sep, tail = shard.partition("/")
    if not sep or not head.isdigit() or not tail.isdigit():
        return f"{gate.name}: --shard 는 I/N 형식이어야 한다: {shard!r}"
    index, total = int(head), int(tail)
    if total != gate.shards or not 1 <= index <= total:
        return f"{gate.name}: --shard {shard} 는 1/{gate.shards}~{gate.shards}/{gate.shards} 범위여야 한다"
    return None


def runGate(name: str, *, dry_run: bool, mp: dict[str, str], strict: bool = False) -> int:
    """단일 게이트 실행. strict 검증에서는 정보용 게이트도 실제 실패 코드를 반환한다."""
    if name not in GATES:
        print(f"[run.py] unknown gate: {name}", file=sys.stderr)
        print(f"  available: {', '.join(sorted(GATES))}", file=sys.stderr)
        return 2
    gate = GATES[name]

    # GITHUB_OUTPUT-style placeholder 는 로컬에선 의미 없으니 빼고 보여줌.
    # 단, GITHUB_WORKSPACE 는 tests/run.py 내부에서 직접 치환한다.
    env_local = resolveGateEnv(gate.env)
    shard = (mp.get("shard") or "").strip()
    if shard:
        problem = shardProblem(gate, shard)
        if problem:
            print(f"[run.py] {problem}", file=sys.stderr)
            return 2
        env_local["DARTLAB_TEST_SHARD"] = shard
    if env_local:
        env_str = " ".join(f"{k}={shlex.quote(v)}" for k, v in env_local.items())
    else:
        env_str = ""

    shell_cmd = buildShellCommand(gate, mp)

    print(f"\n━━━ gate: {gate.name}  (tier={gate.tier}, blocking={gate.blocking}) ━━━")
    if env_str:
        print(f"env: {env_str}")
    print(f"cmd: {shell_cmd}\n")

    if dry_run:
        return 0

    full_env = os.environ.copy()
    # 상위 Python의 -X utf8은 pytest.exe 등 하위 인터프리터에 전달되지 않는다.
    # Windows CP949가 한글 훅 출력을 해독하지 못하는 회귀를 막는다.
    full_env["PYTHONUTF8"] = "1"
    full_env.update(env_local)
    runArgs, runKwargs = _shellInvocation(shell_cmd)
    # 뉴스 모델의 타입 검사 전용 wheel은 실행 환경에 설치하지 않는다.
    with tempfile.TemporaryDirectory(prefix="dartlabTypes-") if name == "typecheck" else nullcontext() as typeDir:
        if typeDir:
            full_env["DARTLAB_TYPE_DIR"] = typeDir
            full_env["PYTHONPATH"] = os.pathsep.join(filter(None, (typeDir, full_env.get("PYTHONPATH"))))
        proc = subprocess.run(  # noqa: S603 - CI dispatcher; cmd 는 본 파일 내부 dict 에서만 옴
            *runArgs, env=full_env, cwd=REPO_ROOT, **runKwargs
        )
    if proc.returncode != 0 and not gate.blocking and not strict:
        print(
            f"[run.py] {gate.name} FAILED (non-blocking, exit={proc.returncode}); 필수 게이트 차단만 생략",
            file=sys.stderr,
        )
        return 0
    return proc.returncode


def _changedFilesForImpact(base: str) -> list[str] | None:
    """base부터 HEAD까지의 변경 파일을 반환하고, 기준이 불명확하면 None을 반환한다."""
    base = base.strip()
    if not base or set(base) == {"0"}:
        return None
    valid = subprocess.run(
        ["git", "rev-parse", "--verify", f"{base}^{{commit}}"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if valid.returncode != 0:
        return None
    diff = subprocess.run(
        ["git", "diff", "--no-renames", "--name-only", "-z", f"{base}...HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if diff.returncode != 0:
        return None
    return [path for path in diff.stdout.split("\0") if path]


def runImpactedPytest(*, pythonVersion: str, base: str | None, forceFull: bool, quick: bool = False) -> int:
    """Guard Index 역방향 closure로 push 테스트를 고르고 pytest를 실행한다.

    quick=True 는 검사용 브랜치 push 전 빠른 검사다. test-fast 와 같은 마커식만 고르고,
    계획이 전수(full)로 나오면 로컬 실행을 생략한다(GitHub 의 분할 test-fast 가 전수를 실행한다).
    계획 파일을 저장소 루트에 쓰지 않고, coverage 와 timeout 플러그인을 요구하지 않는다.
    """
    changedFiles = None if forceFull else _changedFilesForImpact(base or os.environ.get("DARTLAB_TEST_BASE", ""))
    if changedFiles is None:
        plan = {
            "mode": "full",
            "targets": ["tests/"],
            "changedFiles": [],
            "changedModules": [],
            "impactedModules": [],
            "reason": "forcedOrUnknownBase",
        }
    else:
        auditRoot = REPO_ROOT / "tests" / "audit"
        sys.path.insert(0, str(auditRoot))
        from guard.indexer import selectImpactedTestTargets

        plan = selectImpactedTestTargets(REPO_ROOT, changedFiles)
    if not quick:
        (REPO_ROOT / "impact-test-plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print("[impacted-pytest] " + json.dumps(plan, ensure_ascii=False, sort_keys=True), flush=True)
    if plan["mode"] == "skip":
        print("[impacted-pytest] 실행할 Python 테스트가 없다")
        return 0
    if quick:
        if plan["mode"] == "full":
            print(
                "[impacted-pytest] 전수 실행이 필요한 변경이다. 로컬은 생략하고 GitHub 의 분할 test-fast 가 전체를 실행한다"
            )
            return 0
        targets = plan["targets"]
        quickArgs = [
            sys.executable,
            "-X",
            "utf8",
            "-m",
            "pytest",
            *targets,
            # 대상 파일이 적으면 워커를 띄우는 시간이 테스트 시간보다 길다.
            "-n",
            "2" if len(targets) > QUICK_SERIAL_TARGETS or "tests" in targets else "0",
            "--dist",
            "loadfile",
            "--tb=short",
            "-q",
            "-m",
            TEST_FAST_MARKERS,
            *(f"--ignore={path}" for path in TEST_FAST_IGNORES),
            "--benchmark-disable",
            "--no-cov",
        ]
        # CI 의 test-fast 와 같은 데이터 폴더(fixtures)·메모리 한계·할당자 설정으로 실행한다.
        quickEnv = os.environ.copy()
        quickEnv["PYTHONUTF8"] = "1"
        workspace = quickEnv.get("GITHUB_WORKSPACE") or str(REPO_ROOT)
        quickEnv.update(resolveGateEnv(GATES["test-fast"].env, {"GITHUB_WORKSPACE": workspace}))
        rc = subprocess.run(quickArgs, cwd=REPO_ROOT, env=quickEnv, check=False).returncode
        if rc == PYTEST_NO_TESTS_COLLECTED:
            # 영향 테스트가 모두 test-fast 마커 밖(integration 등)이면 로컬에서 실행할 것이 없다.
            print("[impacted-pytest] 영향 테스트 가운데 test-fast 마커에 해당하는 것이 없다")
            return 0
        return rc

    args = [
        sys.executable,
        "-X",
        "utf8",
        "-m",
        "pytest",
        *plan["targets"],
        "-n",
        "2",
        "--dist",
        "loadfile",
        "--tb=short",
        "--timeout=300",
        "-m",
        "not requires_data and not heavy and not realData and not freshInstall",
        "--ignore=tests/_attempts",
        "--ignore=tests/_fixtures/test_analysis_real.py",
        "--ignore=tests/_fixtures/test_credit_real.py",
        "--ignore=tests/_fixtures/test_story_real.py",
        "--ignore=tests/realData",
        "--benchmark-disable",
    ]
    if plan["mode"] == "full" and pythonVersion == "3.12":
        args.extend(
            [
                "--cov=dartlab",
                "--cov-report=term-missing",
                "--cov-report=html",
                "--cov-report=xml",
                "--cov-fail-under=40",
            ]
        )
    else:
        args.append("--no-cov")
    return subprocess.run(args, cwd=REPO_ROOT, check=False).returncode


def _pushCheckPythonFiles(changedFiles: list[str]) -> list[str]:
    """format·lint 게이트가 보는 범위(src/dartlab, tests) 안에서 아직 남아 있는 .py 파일."""
    out: list[str] = []
    for path in changedFiles:
        if not path.endswith(".py") or path.startswith("tests/_attempts/"):
            continue
        if not (path.startswith("src/dartlab/") or path.startswith("tests/")):
            continue
        if (REPO_ROOT / path).is_file():
            out.append(path)
    return out


def runPushCheck(*, base: str) -> int:
    """검사용 브랜치(check/*) push 전 빠른 검사. 전체 검사는 GitHub 의 ci-fast 가 한다.

    base 와 HEAD 사이에 바뀐 파이썬 파일만 ruff format·check 로 보고, 바뀐 파일이 영향을
    주는 test-fast 테스트만 실행한다. 비교 기준을 찾지 못하면 통과로 넘기지 않고 멈춘다.
    """
    changedFiles = _changedFilesForImpact(base)
    if changedFiles is None:
        print(
            f"[push-check] 비교 기준 {base} 를 찾지 못했다. git fetch origin master 다음 다시 실행한다", file=sys.stderr
        )
        return 2
    print(f"[push-check] {base}...HEAD 변경 파일 {len(changedFiles)}개", flush=True)
    pyFiles = _pushCheckPythonFiles(changedFiles)
    if pyFiles:
        for ruffArgs in (["format", "--check"], ["check"]):
            rc = subprocess.run(
                [sys.executable, "-m", "ruff", *ruffArgs, *pyFiles], cwd=REPO_ROOT, check=False
            ).returncode
            if rc != 0:
                print(f"[push-check] ruff {' '.join(ruffArgs)} 실패", file=sys.stderr)
                return rc
    return runImpactedPytest(pythonVersion="3.12", base=base, forceFull=False, quick=True)


def runTier(tier: Tier, *, blocking_only: bool, dry_run: bool) -> int:
    """로컬 tier의 모든 shard를 실행하며 선택한 검사 실패를 성공으로 바꾸지 않는다."""
    gates = [g for g in GATES.values() if g.tier == tier]
    if blocking_only:
        gates = [g for g in gates if g.blocking]
    failed: list[str] = []
    executions = 0
    print(f"[run.py] local Python={sys.version.split()[0]}, OS={sys.platform}; 다른 Python/OS는 CI matrix에서 검증")
    for gate in gates:
        matrix = [{}]
        if gate.matrix_param == "test":
            matrix = [{"test": shard} for shard in REALDATA_SHARDS]
        elif gate.matrix_param == "python":
            matrix = [{"python": f"{sys.version_info.major}.{sys.version_info.minor}"}]
        for mp in matrix:
            executions += 1
            rc = runGate(gate.name, dry_run=dry_run, mp=mp, strict=True)
            if rc != 0:
                failed.append(f"{gate.name}{mp or ''}")
    if failed:
        print(f"\n[run.py] FAILED: {', '.join(failed)}", file=sys.stderr)
        return 1
    result = "PLANNED (실행하지 않음)" if dry_run else "PASSED"
    print(f"\n[run.py] local tier {tier} ({len(gates)} gates, {executions} executions) {result}")
    return 0


def cmdList() -> int:
    """전체 게이트 표 출력."""
    print(f"{'name':<26} {'tier':<8} {'block':<6} {'matrix':<8} {'runner'}")
    print("─" * 70)
    for gate in GATES.values():
        print(
            f"{gate.name:<26} {gate.tier:<8} "
            f"{'Y' if gate.blocking else 'N':<6} "
            f"{(gate.matrix_param or '-'):<8} {gate.runner}"
        )
    print(
        f"\ntotal: {len(GATES)} gates "
        f"(fast={sum(1 for g in GATES.values() if g.tier == 'fast')}, "
        f"full={sum(1 for g in GATES.values() if g.tier == 'full')}, "
        f"nightly={sum(1 for g in GATES.values() if g.tier == 'nightly')})"
    )
    return 0


def cmdAuditSelf() -> int:
    """GATES 무결성 검사 — 중복 name · 비어있는 cmd · matrix placeholder 누락."""
    errors: list[str] = []
    names = [g.name for g in GATES.values()]
    if len(names) != len(set(names)):
        errors.append("GATES 에 중복 name 존재")
    for gate in GATES.values():
        if not gate.cmd:
            errors.append(f"{gate.name}: cmd 비어있음")
        if gate.matrix_param == "python" and "{python}" not in gate.cmd:
            errors.append(f"{gate.name}: matrix_param=python 인데 {{python}} placeholder 없음")
        if gate.matrix_param == "test" and "{test_file}" not in gate.cmd:
            errors.append(f"{gate.name}: matrix_param=test 인데 {{test_file}} placeholder 없음")
        if (gate.matrix_param == "shard") != (gate.shards > 1):
            errors.append(f"{gate.name}: matrix_param=shard 와 shards>1 은 함께 써야 한다 (shards={gate.shards})")
        if gate.tier not in ("fast", "full", "nightly"):
            errors.append(f"{gate.name}: 알 수 없는 tier {gate.tier}")
    if errors:
        for e in errors:
            print(f"[audit-self] {e}", file=sys.stderr)
        return 1
    print(f"[audit-self] OK — {len(GATES)} gates 무결성 확인")
    return 0


# ──────────────────────────────────────────────────────────────────────────
# 사람용 문서 동기화 — GATES → gates:auto 블록 (드리프트 0)
# ──────────────────────────────────────────────────────────────────────────

# 사람용 문서가 호스팅하는 자동 블록 경계. 본 마커 쌍 사이는 손으로 적지 않고
# `tests/run.py docs --write` 가 GATES 에서 렌더한 표로 덮어쓴다.
GATES_BLOCK_START = "<!-- gates:auto:start — `tests/run.py docs --write` 가 생성. 손으로 편집 금지 -->"
GATES_BLOCK_END = "<!-- gates:auto:end -->"

# 자동 블록을 품는 문서 (REPO_ROOT 기준 상대경로). 새 문서 추가 시 한 줄 + 마커 삽입.
DOC_TARGETS: tuple[str, ...] = ("tests/POLICY.md",)


def renderGatesBlock() -> str:
    """GATES → 마크다운 게이트 표 (결정적). 문서 gates:auto 블록 내용 SSOT.

    test_runEntrypoint.py 가 각 DOC_TARGETS 의 블록이 본 렌더와 바이트 동일한지
    검사한다. 출력은 GATES insertion order 유지 → 안정적 diff.
    """
    fast = [g for g in GATES.values() if g.tier == "fast"]
    full = [g for g in GATES.values() if g.tier == "full"]
    nightly = [g for g in GATES.values() if g.tier == "nightly"]
    fastBlocking = sum(1 for g in fast if g.blocking)
    lines = [
        f"**합계 {len(GATES)} 게이트: fast {len(fast)} · full {len(full)} · nightly {len(nightly)}. "
        f"push 전 `preflight` 차단 게이트(fast·blocking) {fastBlocking}.**",
        "",
        "| 게이트 | tier | 차단 | matrix | timeout |",
        "|---|---|---|---|---|",
    ]
    for g in GATES.values():
        lines.append(
            f"| `{g.name}` | {g.tier} | {'✅' if g.blocking else '-'} "
            f"| {g.matrix_param or '-'} | {g.timeout_minutes}m |"
        )
    return "\n".join(lines)


def _syncDocBlock(text: str, block: str) -> tuple[str, bool]:
    """문서 text 의 gates:auto 블록을 block 으로 교체. (새 text, 마커 존재 여부)."""
    start = text.find(GATES_BLOCK_START)
    end = text.find(GATES_BLOCK_END)
    if start == -1 or end == -1 or end < start:
        return text, False
    new_text = text[:start] + GATES_BLOCK_START + "\n" + block + "\n" + text[end:]
    return new_text, True


def cmdDocs(*, write: bool) -> int:
    """DOC_TARGETS 의 gates:auto 블록을 GATES 렌더와 동기화(--write) 또는 검사."""
    block = renderGatesBlock()
    drift: list[str] = []
    for rel in DOC_TARGETS:
        path = REPO_ROOT / rel
        if not path.exists():
            print(f"[docs] {rel}: 파일 없음", file=sys.stderr)
            drift.append(rel)
            continue
        text = path.read_text(encoding="utf-8")
        new_text, found = _syncDocBlock(text, block)
        if not found:
            print(f"[docs] {rel}: gates:auto 마커 쌍 없음 — 마커 삽입 필요", file=sys.stderr)
            drift.append(rel)
            continue
        if new_text == text:
            print(f"[docs] {rel}: in sync")
        elif write:
            path.write_text(new_text, encoding="utf-8")
            print(f"[docs] {rel}: 갱신")
        else:
            print(f"[docs] {rel}: OUT OF SYNC — `tests/run.py docs --write` 필요", file=sys.stderr)
            drift.append(rel)
    if write:
        return 0
    return 1 if drift else 0


# ──────────────────────────────────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="tests/run.py", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    p_gate = sub.add_parser("gate", help="단일 게이트 실행 (CI matrix 호출용)")
    p_gate.add_argument("name", help="게이트 이름 (list 로 확인)")
    p_gate.add_argument("--python", default="3.12", help="test-full matrix python 버전")
    p_gate.add_argument("--test", default=REALDATA_SHARDS[0], help="realdata-suite matrix 파일명")
    p_gate.add_argument("--os", default="ubuntu-latest", help="cross-os-smoke matrix OS")
    p_gate.add_argument("--shard", default="", help="test-fast 를 나눈 I/N 묶음 (CI matrix 호출용)")
    p_gate.add_argument("--dry-run", action="store_true", help="명령 문자열만 출력")

    p_tier = sub.add_parser("tier", help="tier 전체 실행")
    p_tier.add_argument("name", choices=["fast", "full", "nightly"])
    p_tier.add_argument("--blocking-only", action="store_true")
    p_tier.add_argument("--dry-run", action="store_true")

    sub.add_parser("preflight", help="tier fast 의 blocking 만 (push 전 검증)")
    sub.add_parser("list", help="전체 게이트 표")
    sub.add_parser("audit-self", help="GATES 무결성 점검")
    p_docs = sub.add_parser("docs", help="사람용 문서 게이트 표 동기화/검사")
    p_docs.add_argument("--write", action="store_true", help="문서에 렌더 블록 덮어쓰기 (없으면 검사만)")
    p_impact = sub.add_parser("impacted-pytest", help="변경 영향 pytest target 실행")
    p_impact.add_argument("--python", default="3.12", help="coverage 정책용 Python 버전")
    p_impact.add_argument("--base", default=None, help="비교할 git commit")
    p_impact.add_argument("--force-full", action="store_true", help="영향 선택 없이 전수 실행")
    p_push = sub.add_parser("push-check", help="검사용 브랜치 push 전 빠른 검사 (바뀐 파일의 ruff, 영향 테스트)")
    p_push.add_argument("--base", default="origin/master", help="비교할 git ref")

    args = parser.parse_args(argv)

    if args.command == "gate":
        mp = {"python": args.python, "test": args.test, "os": args.os, "shard": args.shard}
        return runGate(args.name, dry_run=args.dry_run, mp=mp)
    if args.command == "tier":
        return runTier(args.name, blocking_only=args.blocking_only, dry_run=args.dry_run)
    if args.command == "preflight":
        # 로컬 preflight 는 준비된 venv 를 신뢰: dartlab 재설치 세그먼트 기본 생략.
        # CI(GITHUB_ACTIONS)는 _skipPkgInstall 이 무조건 False 라 영향 없음.
        os.environ.setdefault("DARTLAB_SKIP_PKG_INSTALL", "1")
        executionRoot = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local/share"))) / "dev-workspace"
        executionRoot.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="dartlabPreflight-", dir=executionRoot) as output:
            previousOutput = os.environ.get("DARTLAB_GATE_OUTPUT_DIR")
            os.environ["DARTLAB_GATE_OUTPUT_DIR"] = output.replace("\\", "/")
            try:
                return runTier("fast", blocking_only=True, dry_run=False)
            finally:
                if previousOutput is None:
                    os.environ.pop("DARTLAB_GATE_OUTPUT_DIR", None)
                else:
                    os.environ["DARTLAB_GATE_OUTPUT_DIR"] = previousOutput
    if args.command == "list":
        return cmdList()
    if args.command == "audit-self":
        return cmdAuditSelf()
    if args.command == "docs":
        return cmdDocs(write=args.write)
    if args.command == "impacted-pytest":
        return runImpactedPytest(pythonVersion=args.python, base=args.base, forceFull=args.force_full)
    if args.command == "push-check":
        return runPushCheck(base=args.base)
    return 2


if __name__ == "__main__":
    sys.exit(main())
