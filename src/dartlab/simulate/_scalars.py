"""Polars 시계열 집계값과 시뮬레이션의 수치 입력 사이의 경계."""

from __future__ import annotations

from decimal import Decimal


def numericScalar(value: object) -> int | float | Decimal:
    """집계가 누락되거나 날짜·기간 등의 값이면 숫자로 대체하지 않는다."""
    if not isinstance(value, (int, float, Decimal)):
        raise TypeError(f"numeric aggregate required, got {type(value).__name__}")
    return value
