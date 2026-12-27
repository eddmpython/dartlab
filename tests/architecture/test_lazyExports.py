"""공개 지연 로딩의 타입 선언, 실행 대상과 초기 적재 범위를 대조한다."""

from __future__ import annotations

import ast
import inspect
import subprocess
import sys
from collections import OrderedDict
from importlib import import_module
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.unit


def test_coldProviderAccess():
    """다른 시험의 import 순서와 무관하게 공급자 조회와 지연 적재를 확인한다."""
    program = """
import sys
import dartlab.providers as providers

assert "dartlab.providers.edgar" not in sys.modules
edgar = providers.edgar
assert edgar is sys.modules["dartlab.providers.edgar"]
assert providers.dart is sys.modules["dartlab.providers.dart"]
assert not hasattr(providers, "unknown")
import dartlab.providers.dart.openapi
import dartlab.providers.edgar.openapi
import dartlab.providers.edgar.search
for name in ("dartlab._aiEntries", "dartlab.gather.dart.dart", "dartlab.gather.edgar.edgar",
             "dartlab.gather.edgar.docs.fetch", "dartlab.gather.edgar.search"):
    assert name not in sys.modules, name
"""
    subprocess.run([sys.executable, "-X", "utf8", "-c", program], check=True, timeout=180)


def _typeBody(module):
    tree = ast.parse(inspect.getsource(module))
    return next(
        node.body for node in tree.body if isinstance(node, ast.If) and ast.unparse(node.test) == "TYPE_CHECKING"
    )


def test_rootTypesFollowRuntimeOwners():
    """타입 전용 import도 현재 등록된 호출체와 같은 구현을 참조해야 한다."""
    import dartlab

    body = _typeBody(dartlab)
    imports = {
        alias.asname or alias.name: (node.module, alias.name)
        for node in body
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
    }
    for node in body:
        if isinstance(node, ast.AnnAssign):
            imports[node.target.id] = imports[node.annotation.id]
    for name in dartlab.__all__:
        value = getattr(dartlab, name)
        assert value is not None, name
        engine = dartlab._ENGINE_ALIASES.get(name, name)
        if engine in dartlab._CONTRACT_ENGINES:
            assert imports[name] == dartlab._CONTRACT_ENGINES[engine][:2]
            assert callable(value)
        elif name == "Company":
            module, attribute = imports[name]
            factory = getattr(import_module(module), attribute)
            assert inspect.signature(value).parameters == inspect.signature(factory).parameters
        elif name in ("OpenDart", "OpenEdgar"):
            # 동일한 메서드를 선언해도 별개의 클래스이면 두 경로의 인자를 혼용할 수 없다.
            regulator = name.removeprefix("Open").lower()
            facade = f"dartlab.providers.{regulator}.openapi"
            assert imports[name] == (facade, name)
            module, attribute = dartlab._LAZY_ATTRS[name]
            assert value is getattr(import_module(facade), name) is getattr(import_module(module), attribute)
        elif name in dartlab._LAZY_ATTRS:
            assert imports[name] == dartlab._LAZY_ATTRS[name]
        elif name in imports:
            module, attribute = imports[name]
            assert value is getattr(import_module(module), attribute)


def test_listingAndChartUseRegisteredCompany(monkeypatch):
    """목록 조회와 차트 캐시가 공개 팩토리의 교체를 같은 방식으로 반영한다."""
    import dartlab
    from dartlab.quant.signal import momentum
    from dartlab.viz.display import adapters
    from dartlab.viz.display.finance import _cache

    company = SimpleNamespace(filings=lambda: None, topicSummaries=lambda: {"BS": "재무상태표"})
    calls = []

    def factory(stockCode):
        calls.append(stockCode)
        return company

    monkeypatch.setattr(dartlab, "Company", factory)
    monkeypatch.setattr(_cache, "_CACHE", OrderedDict())
    monkeypatch.setattr(adapters, "_BACKTEST_CACHE", {})
    monkeypatch.setattr(momentum, "fetchOhlcv", lambda code: None)
    assert dartlab.listing("filings", corp="005930").columns == ["id", "date", "url"]
    assert dartlab.listing("topics", corp="005930").rows() == [("BS", "재무상태표")]
    assert _cache.getCompany(" 005930 ") is company
    assert _cache.getCompany("005930") is company
    assert calls == ["005930"] * 3
    assert adapters._backtestAllStyles("000660") is None
    assert calls[-1] == "000660"


def _publicMethods(cls):
    """생성자, 호출 연산, 속성, 정적 메서드와 공개 메서드의 인자 및 반환형."""
    return {
        node.name: (
            tuple(ast.unparse(decorator) for decorator in node.decorator_list),
            ast.unparse(node.args),
            ast.unparse(node.returns) if node.returns else "None",
        )
        for node in cls.body
        if isinstance(node, ast.FunctionDef)
        and (not node.name.startswith("_") or node.name in ("__init__", "__call__"))
    }


@pytest.mark.parametrize("regulator", ["dart", "edgar"])
def test_openApiCompatibilityTypes(regulator):
    """L1 간 직접 import 없이 선언한 호환 타입을 실제 등록 클래스와 대조한다."""
    facade = import_module(f"dartlab.providers.{regulator}.openapi")
    owner = import_module(f"dartlab.gather.{regulator}.{regulator}")
    contracts = import_module(f"dartlab.core.{regulator}Client")
    declared = {node.name: node for node in _typeBody(contracts) if isinstance(node, ast.ClassDef)}
    for name in facade.__all__:
        value = getattr(facade, name)
        if name in ("DartClient", "DartApiError"):
            assert value is getattr(contracts, name)
        elif name == "korColumns":
            assert value is import_module("dartlab.providers.dart.build.saver").korColumns
        else:
            assert value is getattr(owner, name)
            actual = ast.parse(inspect.getsource(value)).body[0]
            assert _publicMethods(declared[value.__name__]) == _publicMethods(actual)


@pytest.mark.parametrize("key, owner", [("search", "search"), ("docs", "docs.fetch")])
def test_edgarFunctionIdentity(key, owner):
    """자료 접속 없이 문서와 검색 호환 함수의 동일성을 확인한다."""
    facade = import_module(f"dartlab.providers.edgar.{key}")
    source = import_module(f"dartlab.gather.edgar.{owner}")
    for name in facade.__all__:
        value = getattr(facade, name)
        if name != "sections":
            assert value is getattr(source, name)
    with pytest.raises(AttributeError):
        getattr(facade, "missing")
