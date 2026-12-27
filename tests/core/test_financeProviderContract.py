"""재무 공급자 인터페이스의 호출 경계와 반환 계약."""

import inspect
from typing import get_type_hints

import pytest

from dartlab.core.protocols import FinanceProvider, StatementsResult

pytestmark = pytest.mark.unit


def testStatementRequestRequiresPeriodAndBoundsDefaultRows():
    """기간은 필수 키워드이고, 별도 지정이 없으면 연간 자료 100행을 요청한다."""
    signature = inspect.signature(FinanceProvider.fetchStatements)
    request = signature.bind(object(), "005930", period="2025")
    request.apply_defaults()
    assert request.arguments["period"] == "2025"
    assert request.arguments["kind"] == "annual"
    assert request.arguments["limit"] == 100
    assert get_type_hints(FinanceProvider.fetchStatements)["return"] == StatementsResult | None
    with pytest.raises(TypeError):
        signature.bind(object(), "005930")
    with pytest.raises(TypeError):
        signature.bind(object(), "005930", "2025")
