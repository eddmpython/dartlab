"""공개 함수의 도구 스키마와 소유자별 호출 대상 검증."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from dartlab.ai.tools import _autogen
from dartlab.reference.capability import dataProducts

pytestmark = pytest.mark.unit


def test_schema_respects_exports_and_distinguishes_duplicate_names(monkeypatch):
    def metric(symbol: str, count: int = 2):
        """회사 지표 조회."""

    owner = SimpleNamespace(__all__=["metric", "missing", "value"], metric=metric, other=metric, value=1)
    second = SimpleNamespace(metric=metric, _internal=metric)
    loader = Mock(side_effect=[owner, ImportError(), second] * 2)
    monkeypatch.setattr(_autogen, "importlib", SimpleNamespace(import_module=loader))
    monkeypatch.setattr(_autogen, "_TARGET_NAMESPACES", ("dartlab.analysis", "dartlab.scan", "dartlab.credit"))
    tools = _autogen.generateToolSchemas()
    assert [tool["name"] for tool in tools] == ["metric", "credit_metric"]
    assert tools[0]["description"] == "회사 지표 조회."
    assert tools[0]["parameters"]["required"] == ["symbol"]
    assert tools[0]["parameters"]["properties"]["count"]["type"] == "integer"
    assert _autogen.countAutoGenTools() == len(tools)


def test_schema_rejects_unowned_module_before_import(monkeypatch):
    loader = Mock()
    monkeypatch.setattr(_autogen, "importlib", SimpleNamespace(import_module=loader))
    monkeypatch.setattr(_autogen, "_TARGET_NAMESPACES", ("dartlab_extra.provider",))
    with pytest.raises(ValueError):
        _autogen.generateToolSchemas()
    loader.assert_not_called()


def test_callable_targets_follow_owner_descriptors(monkeypatch):
    providers = (
        {"owner": "credit", "callable": {"module": "dartlab.credit", "attribute": "evaluate"}},
        {"owner": "analysis", "callable": {"module": "dartlab.analysis"}},
        {"owner": "dataOnly"},
    )
    monkeypatch.setattr(dataProducts, "discoverDataProductProviders", lambda: (providers, ()))
    assert dataProducts.callableModuleTargets() == {
        "credit": ("dartlab.credit", "evaluate"),
        "analysis": ("dartlab.analysis", None),
    }
