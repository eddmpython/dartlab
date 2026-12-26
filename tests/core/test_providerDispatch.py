"""수집·빌드의 정적 호출 목록을 core 계약의 모든 위임과 대조한다."""

from __future__ import annotations

import ast
import importlib
import inspect
from unittest.mock import Mock

import pytest

from dartlab.core import dartClient, edgarBuild, edgarClient
from dartlab.gather.dart.client import _DartFetchProvider
from dartlab.gather.edgar.client import _EdgarFetchProvider
from dartlab.providers.edgar.buildSeam import _EdgarBuildProvider

pytestmark = pytest.mark.unit


def testDartHtmlUsesViewerParser():
    html = "<p><span>매출</span> <span>&lt;</span> <span>영업이익</span></p>"
    assert dartClient.dartHtmlToText(html) == "매출 < 영업이익"
    with pytest.raises(ValueError):
        _DartFetchProvider().call("collector", "_htmlToText", html)


@pytest.mark.parametrize(
    ("contract", "package", "provider"),
    [
        (dartClient, "dartlab.gather.dart", _DartFetchProvider()),
        (edgarClient, "dartlab.gather.edgar", _EdgarFetchProvider()),
        (edgarBuild, "dartlab.providers.edgar", _EdgarBuildProvider()),
    ],
)
def testDeclaredDispatch(contract, package, provider, monkeypatch):
    """위임되는 전 경로가 실재하며 요청 인자를 변경 없이 전달해야 한다."""
    calls = {
        (ast.literal_eval(node.args[0]), ast.literal_eval(node.args[1]))
        for node in ast.walk(ast.parse(inspect.getsource(contract)))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_call"
    }
    assert calls
    for moduleName, funcName in sorted(calls):
        target = importlib.import_module(f"{package}.{moduleName}")
        assert callable(getattr(target, funcName))
        with monkeypatch.context() as patch:
            delegate = Mock()
            patch.setattr(target, funcName, delegate)
            assert provider.call(moduleName, funcName, "value", option=True) is delegate.return_value
            delegate.assert_called_once_with("value", option=True)
        with pytest.raises(ValueError):
            provider.call(moduleName, "__getattribute__")
        with pytest.raises(ValueError):
            provider.call(f"other.{moduleName}", funcName)
