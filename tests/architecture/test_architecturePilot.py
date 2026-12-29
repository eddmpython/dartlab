"""시범 구조 검사의 반례. 구현 위치와 평가 결과는 독립적으로 판정한다."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path.cwd()
sys.path.insert(0, str(ROOT / "tests/audit"))
from architecturePilot import boundaries, changes, checkModel, initialization  # noqa: E402

pytestmark = pytest.mark.unit


def testSingleOwnerAndResolvedEntry(tmp_path):
    (tmp_path / "engine.py").write_text("def value(): pass\ndef grid(): pass\n", encoding="utf-8")
    (tmp_path / "ui.py").write_text(
        "from engine import grid as values\nasync def show(): return values()\n", encoding="utf-8"
    )
    entries = {
        "engine": {"code": "engine.py", "entry": "value"},
        "analysis": {"implementedBy": "engine", "entry": "grid"},
        "ui": {"code": "ui.py", "entry": "show", "targetOwner": "engine", "targetEntry": "grid"},
    }

    def model(items):
        return {"views": {}, "elements": {k: {"metadata": v} for k, v in items.items()}}

    prior = model(entries)
    assert not checkModel(tmp_path, prior, prior)
    for key, override in [
        ("engine", {"code": "lost.py"}),
        ("engine", {"code": "ui.py"}),
        ("engine", {"implementedBy": "analysis", "code": ""}),
        ("analysis", {"implementedBy": "lost"}),
        ("analysis", {"entry": "missing"}),
        ("ui", {"targetEntry": "lost"}),
        ("ui", {"targetOwner": "analysis"}),
        ("ui", {"entry": "missing"}),
    ]:
        assert checkModel(tmp_path, model(entries | {key: entries[key] | override}), prior)
    assert checkModel(tmp_path, model({}), prior)
    (tmp_path / "ui.py").write_text("async def show(): pass  # grid()\n", encoding="utf-8")
    assert any("호출 누락" in message for message in checkModel(tmp_path, prior, prior))
    (tmp_path / "ui.py").write_text("from other import grid\nasync def show(): return grid()\n", encoding="utf-8")
    assert any("호출 누락" in message for message in checkModel(tmp_path, prior, prior))


def testLazyExceptionScope():
    path = "src/dartlab/gather/accessors.py"
    source = (ROOT / path).read_text(encoding="utf-8")
    prior = boundaries(path, source)
    assert prior == boundaries(path, "\n\n" + source)
    for statement in (
        "from dartlab.company import Company",
        "from ..company import Company",
        "from dartlab import scan",
        "from importlib import import_module\n    import_module('dartlab.scan')",
        "from importlib import import_module\n    import_module(target)",
    ):
        new = boundaries(path, source + "\n\ndef second(target):\n    " + statement + "\n") - prior
        assert len(new) == 1
        assert next(iter(new))[1] == "<module>.second"


def testDetectLaterRegression():
    actual = {1: 100, 2: 0, 3: 200, 4: 300, 5: 400}
    prior = {1: 100, 2: 200, 3: 300, 4: 400, 5: 412}
    for proposed, year, state in [
        (prior, 5, "잔여"),
        (prior | {5: 424}, 5, "악화"),
        (prior | {5: 410}, 5, "일부 개선"),
        (prior | {2: -200}, 2, "방향 변경"),
        (actual, 2, "해소"),
        (prior | {3: None}, 3, "미확인"),
    ]:
        assert changes(actual, prior, proposed)[year] == state
    assert changes(actual, actual, prior)[2] == "신규"


def testCurrentDirectedFlow(tmp_path):
    def model(source, target, kind="data", title="금액"):
        edge = {"source": {"model": source}, "target": {"model": target}, "kind": kind, "title": title}
        return {"elements": {}, "views": {}, "relations": {title: edge}}

    prior = model("filing", "report")
    assert not checkModel(tmp_path, model("filing", "report", title="관측 금액"), prior)
    for candidate in [
        dict(prior, relations={}),
        model("report", "filing"),
        model("filing", "report", "planned"),
    ]:
        assert any("filing -> report" in msg for msg in checkModel(tmp_path, candidate, prior))


def testModuleInitialization():
    graph = {f"dartlab.core{suffix}": set() for suffix in ("", ".a", ".b", ".c")}
    for name, source in [
        ("a", "from . import b\nif TYPE_CHECKING:\n    import dartlab.core.c"),
        ("b", "def later():\n    from .a import helper"),
        ("c", "class Client:\n    import dartlab.core.a"),
    ]:
        boundaries(f"src/dartlab/core/{name}.py", source, graph=graph)
    assert graph["dartlab.core.a"] == {"dartlab.core.b"}
    assert not initialization(graph, {"src/dartlab/core/b.py"})["cycles"]
    boundaries("src/dartlab/core/b.py", "from .a import helper", graph=graph)
    result = initialization(graph, {"src/dartlab/core/b.py"})
    assert result["cycles"] == [["dartlab.core.a", "dartlab.core.b"]]
    assert result["dependents"] == ["dartlab.core.a", "dartlab.core.c"]
