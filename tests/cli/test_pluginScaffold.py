"""플러그인 생성 명령의 이름 검증, 메타데이터와 등록 함수를 검사한다."""

from __future__ import annotations

import runpy
import tomllib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from dartlab.cli.commands.plugin import run
from dartlab.cli.services.errors import CLIError

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(("kind", "method"), [("data", "addDataEntry"), ("engine", "addEngine"), ("tool", "addTool")])
def testPluginScaffoldRegistersByKind(kind, method, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    description = '설명 "문자열"\n두 번째 줄'
    args = SimpleNamespace(plugin_command="create", name="sample-name", type=kind, description=description)
    assert run(args) == 0
    root = tmp_path / "dartlab-plugin-sample-name"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["description"] == description
    assert project["entry-points"]["dartlab.plugins"]["sample-name"] == "dartlab_plugin_sample_name:register"
    module = runpy.run_path(str(root / "dartlab_plugin_sample_name" / "__init__.py"))
    ctx = MagicMock()
    module["register"](ctx)
    getattr(ctx, method).assert_called_once()
    with pytest.raises(CLIError, match="이미 있는"):
        run(args)


def testPluginScaffoldConfinesPackageName(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    existing = set(tmp_path.iterdir())
    args = SimpleNamespace(plugin_command="create", name="../invalid", type="tool", description="")
    with pytest.raises(CLIError):
        run(args)
    assert set(tmp_path.iterdir()) == existing
