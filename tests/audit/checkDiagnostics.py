"""같은 도구로 기준 커밋과 후보를 검사한다. 진단 위치 이동과 신규 진단을 구별한다."""

from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from pathlib import Path

if __package__:
    from . import securityAudit
else:
    import securityAudit

_ROOT = Path(__file__).resolve().parents[2]
_DIAGNOSTICS = Counter[tuple[str, ...]]


def _baseline(root: Path, target: Path, ref: str, gate: str) -> None:
    """Git에서 비교에 필요한 입력만 추출한다. 작업 트리와 설치 환경을 변경하지 않는다."""
    paths = ["pyproject.toml"]
    if gate == "security":
        paths.extend(
            [
                "uv.lock",
                "package.json",
                "package-lock.json",
                ":(glob)landing/package.json",
                ":(glob)ui/**/package.json",
                "infra/workers/pushHub/package.json",
                "infra/workers/pushHub/package-lock.json",
            ]
        )
    else:
        paths.extend(["src/dartlab", ".gitignore"])
    sha = subprocess.check_output(
        ["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"], cwd=root, text=True
    ).strip()
    print(f"비교 기준 {sha}")
    archive = subprocess.check_output(["git", "archive", "--format=tar", sha, "--", *paths], cwd=root)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        for entry in source:
            if entry.isfile():
                source.extract(entry, target, filter="data")
    if not (target / "pyproject.toml").is_file():
        raise ValueError("기준 커밋에 설치 설정이 없습니다.")


def _readToolResult(code: int, diagnostics: _DIAGNOSTICS, name: str) -> _DIAGNOSTICS:
    if code not in (0, 1) or bool(code) != bool(diagnostics.total()):
        raise ValueError(f"{name} 실행 상태({code})와 진단 결과({diagnostics.total()})를 확인하세요.")
    return diagnostics


def _static(repo: Path, output: Path, gate: str) -> _DIAGNOSTICS:
    isType = gate == "typecheck"
    if isType:
        command = ["pyright", "--warnings", "--outputjson", "--pythonpath", sys.executable]
    else:
        command = [
            "deptry",
            "src/dartlab/",
            "--known-first-party",
            "dartlab",
            "--ignore",
            "DEP002,DEP003",
            "--extend-exclude",
            "_reference",
            "--json-output",
            str(output),
        ]
    result = subprocess.run(command, cwd=repo, capture_output=True, text=True, encoding="utf-8", timeout=480)
    if result.returncode not in (0, 1) or (not isType and not output.is_file()):
        raise RuntimeError(f"{gate} 실행 실패: {result.stderr[-800:]}")
    found: _DIAGNOSTICS = Counter()
    if isType:
        data = json.loads(result.stdout)
        if data["summary"]["filesAnalyzed"] < 1:
            raise ValueError("타입 검사 대상이 없습니다.")
        reported = Counter()
        for item in data["generalDiagnostics"]:
            severity = item["severity"]
            if severity not in ("error", "warning"):
                continue
            reported[severity] += 1
            relative = Path(item["file"]).resolve().relative_to(repo.resolve()).as_posix()
            message = item["message"].replace(str(repo), ".")
            found[(relative, severity, item.get("rule", severity), message)] += 1
        for severity in ("error", "warning"):
            if reported[severity] != data["summary"][f"{severity}Count"]:
                raise ValueError(f"타입 검사 {severity} 수가 일치하지 않습니다.")
    else:
        for item in json.loads(output.read_text(encoding="utf-8")):
            found[(item["location"]["file"], item["error"]["code"], item["module"])] += 1
    return _readToolResult(result.returncode, found, gate)


def _advisories(results: list[tuple[str, int, str]]) -> _DIAGNOSTICS:
    findings: _DIAGNOSTICS = Counter()
    for label, code, text in results:
        if label == "lock-export":
            if code:
                raise ValueError("Python 잠금 파일 검증에 실패했습니다.")
            continue
        # 감사 도구가 구조화된 표준 출력 다음에 요약을 표준 오류로 출력할 수 있다.
        data, _ = json.JSONDecoder().raw_decode(text.lstrip())
        if "error" in data:
            raise ValueError(f"{label} 감사 실패")
        items: _DIAGNOSTICS = Counter()
        if label.startswith("npm-"):
            for package, record in data["vulnerabilities"].items():
                for cause in record["via"]:
                    issue = cause if isinstance(cause, str) else cause["url"]
                    items[(label, package, issue, record["severity"])] += 1
        else:
            for dep in data["dependencies"]:
                for advisory in dep["vulns"]:
                    items[(label, dep["name"], advisory["id"])] += 1
        findings.update(_readToolResult(code, items, label))
    return findings


def _check(repo: Path, scratch: Path, gate: str) -> _DIAGNOSTICS:
    scratch.mkdir()
    if gate != "security":
        return _static(repo, scratch / "result.json", gate)
    results = securityAudit.runAudits(repo, scratch)
    return _advisories(results)


def check(gate: str, root: Path, directory: Path, ref: str) -> int:
    """기준과 비교해 신규 건수를 표시하고 현재 진단이 하나라도 있으면 차단한다."""
    base = directory / "base"
    _baseline(root, base, ref, gate)
    current = _check(root, directory / "candidate", gate)
    original = _check(base, directory / "reference", gate) if current else Counter()
    # 설치된 Python 환경은 후보 한 개뿐이다. 잠금 파일과 달리 기준과 공유해 상쇄할 수 없다.
    original = Counter({key: count for key, count in original.items() if key[0] != "installed-python"})
    added = current - original
    summary = f"{gate} 전체 {current.total()}건, 신규 {added.total()}건"
    lines = [summary]
    for key, count in current.items():
        lines.append(f"전체 {count}, 신규 {added[key]} " + " ".join(key))
    report = "\n".join(lines)
    print(report)
    if gate == "security":
        dest = (
            root
            if os.environ.get("GITHUB_ACTIONS") == "true"
            else Path(os.environ.get("DARTLAB_GATE_OUTPUT_DIR", directory))
        )
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "audit-report.txt").write_text(report + "\n", encoding="utf-8")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as stream:
            stream.write(summary + "\n")
    return int(bool(current))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gate", choices=("typecheck", "deps-check", "security"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="dartlabChecks-") as temp:
        return check(args.gate, _ROOT, Path(temp), os.environ.get("DARTLAB_ARCH_BASE", "origin/master"))


if __name__ == "__main__":
    raise SystemExit(main())
