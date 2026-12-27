"""기존 진단 수가 줄어도 다른 위치의 신규 문제를 검출한다."""

import json
from collections import Counter
from types import SimpleNamespace

import pytest

from tests.audit import checkDiagnostics as checks
from tests.audit import qualityGate

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("gate", ["typecheck", "deps-check", "security"])
def testNoDiagnosticCanReplaceOrCarryForwardAnIssue(tmp_path, monkeypatch, gate):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("DARTLAB_GATE_OUTPUT_DIR", str(tmp_path))
    repo = tmp_path / "repo"
    old = ("src/old.py", "rule", "old issue")
    new = ("src/new.py", "rule", "new issue")
    monkeypatch.setattr(checks, "_baseline", lambda *args: None)
    monkeypatch.setattr(checks, "_check", lambda path, *_: Counter([new] if path == repo else [old, old]))
    assert checks.check(gate, repo, tmp_path, "base") == 1
    monkeypatch.setattr(checks, "_check", lambda path, *_: Counter([old]))
    assert checks.check(gate, repo, tmp_path, "base") == 1
    monkeypatch.setattr(checks, "_check", lambda *args: Counter())
    assert checks.check(gate, repo, tmp_path, "base") == 0


@pytest.mark.parametrize("code,count", [(0, 1), (1, 0), (2, 0), (2, 1)])
def testDiagnosticsRequireCompleteResults(code, count):
    with pytest.raises(ValueError):
        checks._readToolResult(code, Counter({("issue",): count}), "sample")


def testTypecheckBlocksWarningsAndVerifiesCounts(tmp_path, monkeypatch):
    summary = {"filesAnalyzed": 1, "errorCount": 0, "warningCount": 1}
    item = {
        "file": str(tmp_path / "__init__.py"),
        "severity": "warning",
        "rule": "reportUnsupportedDunderAll",
        "message": "missing export",
    }

    def run(command, **kwargs):
        assert "--warnings" in command
        output = json.dumps({"summary": summary, "generalDiagnostics": [item]})
        return SimpleNamespace(returncode=1, stdout=output)

    monkeypatch.setattr(checks.subprocess, "run", run)
    expected = ("__init__.py", "warning", "reportUnsupportedDunderAll", "missing export")
    assert checks._static(tmp_path, tmp_path / "unused.json", "typecheck") == Counter([expected])
    summary.update(errorCount=1, warningCount=0)
    with pytest.raises(ValueError, match="error"):
        checks._static(tmp_path, tmp_path / "unused.json", "typecheck")


def testMachineReadableSecurityDiagnostics():
    deps = {"dependencies": [{"name": "lib", "vulns": [{"id": "known"}]}]}
    npm = {"vulnerabilities": {"widget": {"via": [{"url": "advisory"}], "severity": "high"}}}
    found = checks._advisories(
        [
            ("locked-python", 1, json.dumps(deps) + "\n1 issue"),
            ("npm-workspace", 1, json.dumps(npm)),
        ]
    )
    assert found == Counter([("locked-python", "lib", "known"), ("npm-workspace", "widget", "advisory", "high")])
    for failure in [("lock-export", 1, ""), ("npm-workspace", 1, '{"error":{}}'), ("locked-python", 1, "")]:
        with pytest.raises(ValueError):
            checks._advisories([failure])


def testInstalledVulnerabilityIsNotCancelledBySharedEnvironment(tmp_path, monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setenv("DARTLAB_GATE_OUTPUT_DIR", str(tmp_path))
    monkeypatch.setattr(checks, "_baseline", lambda *args: None)
    monkeypatch.setattr(checks, "_check", lambda *args: Counter([("installed-python", "tool", "issue")]))
    assert checks.check("security", tmp_path, tmp_path, "base") == 1
    assert "installed-python" in (tmp_path / "audit-report.txt").read_text(encoding="utf-8")


def testBrokenQualityToolsAreNotCleanResults(monkeypatch):
    result = SimpleNamespace(returncode=1, stdout="", stderr="tool failed")
    monkeypatch.setattr(qualityGate.subprocess, "run", lambda *args, **kwargs: result)
    for run in (qualityGate._runRadon, qualityGate._runVulture):
        with pytest.raises(RuntimeError):
            run(["src"])
    result.returncode = 3
    result.stdout = "unused"
    assert qualityGate._runVulture(["src"]) == ["unused"]


def testDeadCodeGateRejectsTheFirstFinding(monkeypatch):
    assert qualityGate._loadBaseline()["vulture_count"] == qualityGate._DEFAULT_BASELINE["vulture_count"] == 0
    monkeypatch.setattr(qualityGate, "_runVulture", lambda _: ["unreferenced"])
    assert any("unreferenced" in line for line in qualityGate._checkDeadCode(["src"]))
    monkeypatch.setattr(qualityGate, "_runVulture", lambda _: [])
    assert qualityGate._checkDeadCode(["src"]) == []
