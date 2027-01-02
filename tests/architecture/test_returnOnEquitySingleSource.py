"""ROE 계산식은 core.ratios.returnOnEquity 하나다. 분석 계층은 순이익을 자본으로 직접 나누지 않는다."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_SRC = Path(__file__).resolve().parents[2] / "src" / "dartlab"
_SCOPE = ("ai", "analysis", "quant", "simulate", "story", "synth", "viz", "industry/calcs")
_PROFIT = re.compile(r"(?i)(\bni\b|ni_?val|net_?income|net_?profit|owners_?ni|parent_?profit|순이익)")
_EQUITY = re.compile(r"(?i)(equity|\beq\b|eq_?val|eq\d\b|자본총계|지배주주지분)")


def _directDivisions(source: str) -> list[str]:
    tree = ast.parse(source)
    pairs = [
        (node.lineno, ast.unparse(node.left), ast.unparse(node.right))
        for node in ast.walk(tree)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div)
    ]
    pairs += [
        (node.lineno, ast.unparse(node.args[0]), ast.unparse(node.args[1]))
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and len(node.args) >= 2
        and re.search(r"(?i)(div|pct|ratio)", ast.unparse(node.func))
    ]
    return [f"{line} {left} / {right}" for line, left, right in pairs if _PROFIT.search(left) and _EQUITY.search(right)]


def test_net_income_is_never_divided_by_equity_outside_the_owner() -> None:
    offenders = [
        f"{path.relative_to(_SRC)}:{hit}"
        for package in _SCOPE
        for path in sorted((_SRC / package).rglob("*.py"))
        for hit in _directDivisions(path.read_text(encoding="utf-8"))
    ]

    assert not offenders, "core.ratios.returnOnEquity 또는 RatioResult.roe 를 사용합니다:\n" + "\n".join(offenders)


def test_detector_finds_direct_divisions() -> None:
    source = """
roe = ni / eq * 100
ratio = safeDiv(netIncome, totalEquity)
roa = netIncome / totalAssets
"""

    assert _directDivisions(source) == ["2 ni / eq", "3 netIncome / totalEquity"]
