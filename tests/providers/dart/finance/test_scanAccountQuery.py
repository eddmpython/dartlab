"""공개 계정 조회와 비율 계산에서 같은 원천 조회를 사용한다."""

from importlib import import_module

import pytest

pytestmark = pytest.mark.unit


def testAccountAndRatioShareQuery():
    query = import_module("dartlab.providers.dart.finance.scanAccountQuery")
    facade = import_module("dartlab.providers.dart.finance.scanAccount")
    ratios = import_module("dartlab.providers.dart.finance.scanRatio")
    assert facade.scanAccount is ratios.scanAccount is query.scanAccount
    assert facade.scanAccountList is query.scanAccountList
    assert facade._scanAccountFromMerged is query._scanAccountFromMerged
    assert facade.scanRatio is ratios.scanRatio
