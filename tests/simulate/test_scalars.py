"""집계값에 결측이나 기간이 들어오면 시뮬레이션 계산을 중단한다."""

from datetime import timedelta
from decimal import Decimal

import pytest

from dartlab.simulate._scalars import numericScalar

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("value", [0, 2**57 + 1, 0.25, Decimal("0.001")])
def test_numericScalar_preserves_number(value):
    assert numericScalar(value) is value


@pytest.mark.parametrize("value", [None, "10", timedelta(days=1)])
def test_numericScalar_rejects_missing_or_temporal_values(value):
    with pytest.raises(TypeError, match="numeric aggregate required"):
        numericScalar(value)
