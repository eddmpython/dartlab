"""테스트 강제 게이트 — Track 6 (src/ 새 함수 vs tests/ 참조).

본 게이트 SSOT — [tests/POLICY.md](../../tests/POLICY.md) §5 Track 5.

변경된 모듈의 공개 함수 이름을 테스트 소스와 대조한다. 실제 실행 범위는 별도 측정한다.
비교 기준이나 소스가 유효하지 않으면 검사 실패로 보고한다.

사용:
    # 변경된 파일만 검사 (PR 모드)
    uv run python -X utf8 tests/audit/testCoverageGate.py --diff origin/master

    # 전체 검사 (nightly 모드)
    uv run python -X utf8 tests/audit/testCoverageGate.py --all

    # warning 만 (default) — fail 차단 트리거 옵션
    uv run python -X utf8 tests/audit/testCoverageGate.py --diff origin/master --fail-on-missing

예외 원장 (debt-honesty P1-8 — 통째 carve-out → 명시 원장 + 점진 해제):
    면제 prefix 는 ``_EXEMPT_PATH_PREFIXES`` 에 **[PERMANENT]/[REVIEW] 등급 + 간접 커버
    메커니즘**과 함께 박제한다. PERMANENT(openapi=VCR · viz=snapshot · mcp=contract ·
    ai/audit=dev) 는 직접 unit 대신 구조적 커버가 정본이라 해제 불필요. REVIEW(cli ·
    server/api·web · channel · ai/providers)는 간접 커버 *주장* 이 미검증이라 점진 해제 후보 —
    실제 e2e/realData/mock 존재를 확인하거나 unit 을 추가해 면제에서 뺀다. (통째 면제 = "회귀
    가드 0" 오인 방지). ``_private`` · ``__init__.py`` · ``_reference/`` · ``_backup/`` 도 면제.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

_REPO = Path(__file__).resolve().parents[2]
_SRC = _REPO / "src" / "dartlab"
_TESTS = _REPO / "tests"

# ── 면제 원장 (debt-honesty P1-8: 통째 carve-out → 명시 원장 + 점진 해제 계획) ──
# 각 면제는 *간접 커버 메커니즘* 과 *영구/검토* 등급을 명시한다. 통째 면제는 "회귀 가드 0"
# 으로 보일 수 있으나 대부분 다른 방식으로 커버된다 — 그 메커니즘을 박제해 검증 가능하게 한다.
#
# [PERMANENT] 직접 unit 대신 구조적 간접 커버가 정본 (해제 불필요):
#   providers/*/openapi/  → VCR 카세트 (네트워크 호출)
#   viz/charts·display·generators·plotly·network  → syrupy snapshot
#   mcp/                  → 별도 contract test (tests/mcp/)
#   ai/audit/             → 개발자 전용 tooling (제품 커버 불요)
#   __init__.py / _reference/ / _backup/  → re-export·격리 (별도 _isExempt)
#
# [REVIEW] 간접 커버 주장이 미검증 — 점진 해제 후보 (실제 e2e/realData 존재 확인 또는 unit 추가):
#   cli/*                 → e2e 간접 *주장* (tests/cli/ 실측 필요)
#   server/api/·web.py    → realData 간접 *주장* (tests/server/ 실측 필요)
#   channel/adapters·devtunnel  → 커버 메커니즘 불명 (우선 검토)
#   ai/providers/         → 외부 모델 라우팅 (mock 커버 확인)
_EXEMPT_PATH_PREFIXES = (
    # [REVIEW]
    "cli/main.py",
    "cli/parser.py",
    "cli/rendering.py",
    "cli/services/",
    "cli/commands/",
    "server/api/",
    "server/web.py",
    "channel/adapters/",
    "channel/devtunnel.py",
    "ai/providers/",
    # [PERMANENT]
    "providers/dart/openapi/",
    "providers/edgar/openapi/",
    "providers/edinet/openapi/",
    "viz/charts/",
    "viz/display/",
    "viz/generators.py",
    "viz/plotly.py",
    "viz/network.py",
    "mcp/",
    "ai/audit/",
)


@dataclass
class MissingCoverage:
    src_path: str
    func_name: str
    line: int


@dataclass
class Report:
    checked_files: int = 0
    total_public_funcs: int = 0
    missing: list[MissingCoverage] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "checked_files": self.checked_files,
            "total_public_funcs": self.total_public_funcs,
            "missing_count": len(self.missing),
            "missing": [{"path": m.src_path, "func": m.func_name, "line": m.line} for m in self.missing],
        }


def _isExempt(rel_path: str) -> bool:
    """exempt 경로 확인."""
    if rel_path.endswith("__init__.py"):
        return True
    if rel_path.endswith("/_reference/") or "/_reference/" in rel_path:
        return True
    if "/_backup/" in rel_path:
        return True
    for prefix in _EXEMPT_PATH_PREFIXES:
        if rel_path.startswith(prefix):
            return True
    return False


def _extractPublicFunctions(src_file: Path) -> list[tuple[str, int]]:
    """src/dartlab/X.py 의 top-level + class-level public def 목록 (name, lineno)."""
    tree = ast.parse(src_file.read_text(encoding="utf-8-sig"), filename=str(src_file))

    out: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            name = node.name
            # private (언더스코어) 제외
            if name.startswith("_"):
                continue
            # Protocol method / abstract — 함수 본문이 ellipsis/pass 만이면 제외
            if len(node.body) == 1:
                stmt = node.body[0]
                if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                    if stmt.value.value is Ellipsis:
                        continue
                if isinstance(stmt, ast.Pass):
                    continue
            # abstractmethod / Protocol 데코레이터 제외
            decorators = {
                d.attr if isinstance(d, ast.Attribute) else (d.id if isinstance(d, ast.Name) else "")
                for d in node.decorator_list
            }
            if "abstractmethod" in decorators or "overload" in decorators:
                continue
            out.append((name, node.lineno))
    return out


def _changedSrcFiles(diff_ref: str) -> list[Path]:
    """명시된 기준과 비교한다. Git 오류와 실제 변경 0건을 구별한다."""
    result = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            "-z",
            "--diff-filter=ACMRT",
            "--end-of-options",
            f"{diff_ref}...HEAD",
            "--",
            "src/dartlab/",
        ],
        cwd=_REPO,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return [_REPO / name for name in result.stdout.split("\0") if name.endswith(".py")]


def _allSrcFiles() -> list[Path]:
    return sorted(_SRC.rglob("*.py"))


def runGate(files: list[Path]) -> Report:
    report = Report()
    references = None
    for src_file in files:
        rel = str(src_file.relative_to(_SRC)).replace("\\", "/")
        if _isExempt(rel):
            continue
        funcs = _extractPublicFunctions(src_file)
        if not funcs:
            continue
        report.checked_files += 1
        report.total_public_funcs += len(funcs)
        # 함수마다 같은 테스트 디렉터리를 다시 읽지 않는다. 파일 경계에서 이름이 합쳐지지 않게 한다.
        if references is None:
            references = "\0".join(p.read_text(encoding="utf-8") for p in _TESTS.rglob("test_*.py"))
        for name, line in funcs:
            if name not in references:
                report.missing.append(MissingCoverage(src_path=rel, func_name=name, line=line))
    return report


def _loadBaseline(baseline_path: Path) -> set[tuple[str, str]]:
    """baseline JSON 에서 (path, func_name) 집합 추출 — 기존 부채.

    PowerShell `Out-File -Encoding utf8` 는 BOM 을 붙이므로 utf-8-sig 로 읽어 흡수.
    """
    if not baseline_path.exists():
        return set()
    data = json.loads(baseline_path.read_text(encoding="utf-8-sig"))
    return {(m["path"], m["func"]) for m in data.get("missing", [])}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--diff",
        nargs="?",
        const=os.environ.get("DARTLAB_ARCH_BASE", "origin/master"),
        metavar="REF",
        help="기본값은 CI 기준 커밋 또는 로컬 origin/master",
    )
    parser.add_argument("--report", type=Path, default=os.environ.get("DARTLAB_COVERAGE_REPORT") or None)
    group.add_argument("--all", action="store_true", help="src/dartlab 전체 검사 (nightly 모드)")
    parser.add_argument(
        "--fail-on-missing",
        action="store_true",
        help="누락 발견 시 exit 1 (default: warning-only, Phase 2 도입 시 활성)",
    )
    parser.add_argument(
        "--baseline",
        type=Path,
        default=_REPO / "tests" / "audit" / "_baselines" / "testCoverage.json",
        help="baseline JSON 경로. 기존 누락은 면제, 신규만 fail (default 첨부 파일).",
    )
    parser.add_argument(
        "--no-baseline",
        action="store_true",
        help="baseline 무시 — 모든 누락 보고 (전체 부채 ledger 갱신용)",
    )
    parser.add_argument("--json", action="store_true", help="JSON 결과 출력")
    parser.add_argument("--limit", type=int, default=20, help="missing 출력 limit (default 20)")
    args = parser.parse_args(argv)

    try:
        files = _changedSrcFiles(args.diff) if args.diff is not None else _allSrcFiles()
        report = runGate(files)
    except (subprocess.CalledProcessError, OSError, SyntaxError, UnicodeError) as exc:
        error = getattr(exc, "stderr", None) or str(exc)
        print(f"테스트 참조 검사 실패 ({args.diff}): {error}", file=sys.stderr)
        if args.report:
            args.report.write_text(
                json.dumps({"base": args.diff, "error": error}, ensure_ascii=False), encoding="utf-8"
            )
        return 2

    # Baseline diff — 기존 누락 면제, 신규만 fail 대상
    baseline = set() if args.no_baseline else _loadBaseline(args.baseline)
    new_missing = [m for m in report.missing if (m.src_path, m.func_name) not in baseline]
    grandfathered = [m for m in report.missing if (m.src_path, m.func_name) in baseline]

    if args.json or args.report:
        out = report.to_dict()
        out.update(base=args.diff, source_count=len(files))
        out["baseline_count"] = len(baseline)
        out["grandfathered_count"] = len(grandfathered)
        out["new_missing_count"] = len(new_missing)
        out["new_missing"] = [{"path": m.src_path, "func": m.func_name, "line": m.line} for m in new_missing]
        payload = json.dumps(out, ensure_ascii=False, indent=2)
        if args.report:
            args.report.write_text(payload + "\n", encoding="utf-8")
        if args.json:
            print(payload)
    if not args.json:
        print(f"검사 파일: {report.checked_files}")
        print(f"공개 함수: {report.total_public_funcs}")
        print(f"테스트 누락 (전체): {len(report.missing)}")
        print(f"  - baseline grandfathered: {len(grandfathered)}")
        print(f"  - 신규 누락: {len(new_missing)}")
        if new_missing:
            print("\n신규 누락 상위 (본 PR 차단 대상):")
            for m in new_missing[: args.limit]:
                print(f"  - {m.src_path}:{m.line}  {m.func_name}")
            if len(new_missing) > args.limit:
                print(f"  ... 외 {len(new_missing) - args.limit} 종 더")

    # 신규 누락만 fail 대상 (baseline 부채는 별도 quota 트랙)
    if new_missing and args.fail_on_missing:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
