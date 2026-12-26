"""기존 DART·EDGAR 공개 경로와 수집 모듈 사이의 심볼 호환성 회귀."""

from __future__ import annotations

from importlib import import_module

import polars as pl
import pytest

pytestmark = pytest.mark.unit

# 변경 전 공개 경로와 실제 구현의 대응표. 새 구성 등록표와 독립적으로 대조한다.
_EXPORTS = {
    "dartlab.providers.dart.openapi": {
        "dartlab.gather.dart.dart": ("OpenDart", "OpenDartCompany", "Dart", "DartCompany"),
        "dartlab.core.dartClient": ("DartClient", "DartApiError"),
        "dartlab.providers.dart.build.saver": ("korColumns",),
    },
    "dartlab.providers.edgar.openapi": {
        "dartlab.gather.edgar.edgar": ("OpenEdgar", "OpenEdgarCompany"),
    },
    "dartlab.providers.edgar.docs": {
        "dartlab.gather.edgar.docs.fetch": ("fetchEdgarDocs", "downloadListedEdgarDocs"),
        "dartlab.providers.edgar.docs.sections": ("sections",),
    },
    "dartlab.providers.edgar.search": {
        "dartlab.gather.edgar.search": ("search", "fetchHits", "iterHits"),
    },
    "dartlab.gather.dart": {
        "dartlab.gather.dart.facade": ("Dart",),
        "dartlab.gather.dart.types": (
            "DartDocError",
            "DartDocMeta",
            "DocumentNotFoundError",
            "InvalidRceptNoError",
            "ViewerPageParseError",
        ),
        "dartlab.gather.dart.viewer": ("docMeta", "fetch", "fetchAsync"),
    },
}


@pytest.mark.parametrize("moduleName", _EXPORTS)
def testPublicNamesAndOwners(moduleName):
    public = import_module(moduleName)
    owners = _EXPORTS[moduleName]
    assert set(public.__all__) == {name for names in owners.values() for name in names}
    with pytest.raises(AttributeError):
        getattr(public, "unknownCompatibilityExport")
    for owner, names in owners.items():
        for name in names:
            value = getattr(public, name)
            assert value is getattr(import_module(owner), name)
            assert value is getattr(public, name)


def testOpenApiImportsAndAliases():
    from dartlab import OpenDart, OpenEdgar
    from dartlab.gather.dart import Dart as Viewer
    from dartlab.providers.dart.openapi import Dart, DartCompany, OpenDartCompany, korColumns
    from dartlab.providers.edgar.openapi import OpenEdgar as Edgar

    assert OpenDart is Dart
    assert OpenDartCompany is DartCompany
    assert Edgar is OpenEdgar
    assert Viewer is not Dart
    frame = pl.DataFrame({"bsns_year": [2025], "account_nm": ["매출액"]})
    assert korColumns(frame).to_dicts() == [{"사업연도": 2025, "항목": "매출액"}]


async def testViewerImportsPreserveExceptionIdentity():
    from dartlab.gather.dart import DartDocError, InvalidRceptNoError, fetchAsync

    with pytest.raises(DartDocError) as failure:
        await fetchAsync("invalid")
    assert type(failure.value) is InvalidRceptNoError


def testViewerRejectsMisdirectedExport(monkeypatch):
    viewer = import_module("dartlab.gather.dart")
    monkeypatch.setitem(viewer._LAZY, "Dart", "dartlab.providers.dart.openapi")
    with pytest.raises(ValueError):
        _ = viewer.Dart


def testFinanceRatioReexports():
    from dartlab.providers.dart.finance import scanRatio, scanRatioList
    from dartlab.providers.dart.finance.scanAccount import _RATIO_DEFS

    implementation = import_module("dartlab.providers.dart.finance.scanRatio")
    assert scanRatio is implementation.scanRatio
    assert scanRatioList is implementation.scanRatioList
    assert _RATIO_DEFS is implementation._RATIO_DEFS
