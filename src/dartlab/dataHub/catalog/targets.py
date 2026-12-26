"""DataHub에서 선언한 축, 실행 모듈과 버전 근거의 소유권을 확인한다."""

from __future__ import annotations

import importlib
from functools import lru_cache
from types import ModuleType

from dartlab.core.pluginDiscovery import validateExternalModule
from dartlab.reference.capability.dataProducts import discoverDataProductProviders
from dartlab.reference.capability.sources import getSources

PRODUCT_LAYERS = frozenset({"L1", "L1.5", "L2"})


@lru_cache(maxsize=None)
def _product(owner: str):
    """탐색에서 확인한 자료 공급자만 허용한다. 누락과 오류는 캐시하지 않는다."""
    products, _ = discoverDataProductProviders(layers=PRODUCT_LAYERS)
    for product in products:
        if product["owner"] == owner:
            return product
    raise ValueError(f"허용되지 않은 자료 공급자입니다: {owner}")


def assetModule(owner: str, moduleName: str, attribute: str | None) -> ModuleType:
    """등록된 모듈·속성 쌍을 확인한다. 버전 근거는 sourceModules로 제한한다."""
    if owner == moduleName and "." in owner and attribute:
        # 독립 실행자는 자신의 정규 모듈 이름으로 등록한 경우만 해석한다.
        return importlib.import_module(validateExternalModule(moduleName))
    product = _product(owner)
    assets = product.get("assets", ())
    if attribute is None:
        if not any(moduleName in item.get("sourceModules", ()) for item in assets):
            raise ValueError(f"미등록 버전 근거입니다: {moduleName}")
        source = moduleName.split(".")[1]
        if source != owner:
            _product(source)
        return getSources().ownerModule(source, moduleName)
    targets = (*product.get("registries", ()), *(item["executor"] for item in assets))
    if not any((item["module"], item["attribute"]) == (moduleName, attribute) for item in targets):
        raise ValueError(f"미등록 모듈 또는 속성입니다: {moduleName}.{attribute}")
    return getSources().ownerModule(owner, moduleName)
