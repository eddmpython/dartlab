"""전 종목 재무 행에서 ROE 를 계산하는 계약."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.quant.screen._dataAccessAccount import extractReturnOnEquity

pytestmark = pytest.mark.unit

_NET_INCOME = ("IS", "ifrs-full_ProfitLoss", "당기순이익")
_OWNERS_INCOME = ("IS", "ifrs-full_ProfitLossAttributableToOwnersOfParent", "지배기업소유주지분순이익")
_EQUITY = ("BS", "ifrs-full_Equity", "자본총계")
_OWNERS_EQUITY = ("BS", "ifrs-full_EquityAttributableToOwnersOfParent", "지배기업소유주지분")


def _rows(**amounts: str) -> pl.DataFrame:
    specs = {"income": _NET_INCOME, "ownersIncome": _OWNERS_INCOME, "equity": _EQUITY, "ownersEquity": _OWNERS_EQUITY}
    return pl.DataFrame(
        [(*specs[name], amount) for name, amount in amounts.items()],
        schema=["sj_div", "account_id", "account_nm", "thstrm_amount"],
        orient="row",
    )


def test_ownersShareIsUsedWhenBothAmountsAreFiled() -> None:
    assert extractReturnOnEquity(_rows(income="100", ownersIncome="80", equity="1000", ownersEquity="500")) == 16.0


def test_totalsAreUsedForSeparateStatements() -> None:
    assert extractReturnOnEquity(_rows(income="100", equity="1000")) == 10.0


def test_nonPositiveEquityHasNoReturn() -> None:
    assert extractReturnOnEquity(_rows(income="100", equity="-10")) is None
