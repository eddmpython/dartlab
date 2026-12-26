"""등록된 공개 엔진·자료 공급자만 실행할 수 있는지 검증한다."""

from __future__ import annotations

import sys

import pytest

from dartlab.dataHub.catalog.targets import PRODUCT_LAYERS, assetModule
from dartlab.dataHub.engineAccess import resolveEngine
from dartlab.reference.capability.dataProducts import discoverDataProductProviders
from dartlab.reference.capability.sources import getSources

pytestmark = pytest.mark.unit


def testInstalledProductDeclarationsAgreeWithLayers():
    """소유자가 선언한 계층과 실제 모듈·등록 쌍 모두 검증한다."""
    sys.path.insert(0, "tests/audit")
    from guard.indexer import LAYER_OF

    products, errors = discoverDataProductProviders(layers=PRODUCT_LAYERS)
    assert products and not errors
    for product in products:
        owner = product["owner"]
        assert product["layer"] == f"L{LAYER_OF[owner]:g}"
        for spec in product.get("registries", ()):
            module = assetModule(owner, spec["module"], spec["attribute"])
            assert hasattr(module, spec["attribute"])
        for item in product.get("assets", ()):
            executor = item["executor"]
            module = assetModule(owner, executor["module"], executor["attribute"])
            assert callable(getattr(module, executor["attribute"]))
            for name in item.get("sourceModules", ()):
                assert assetModule(owner, name, None).__name__ == name


def testRejectsUndeclaredProductAndPrivateEngine():
    """동일한 접두 경로, 다른 소유자, 미등록 함수·근거를 차단한다."""
    with pytest.raises(ValueError):
        assetModule("ai", "dartlab.ai", "ask")
    assert resolveEngine("dataHub") is not None
    assert resolveEngine("Company") is None
    assert resolveEngine("_buildEngine") is None
    for module in ("dartlab.analysisExtra", "dartlab.ai", "other.analysis.executor", ".analysis"):
        with pytest.raises(ValueError):
            getSources().ownerModule("analysis", module)
    for name, attribute in (
        ("dartlab.analysis.financial.dataAssets", "unknown"),
        ("dartlab.providers.universe", "query"),
        ("dartlab.ai", None),
    ):
        with pytest.raises(ValueError):
            assetModule("analysis", name, attribute)
