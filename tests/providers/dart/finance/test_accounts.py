"""공시 행에서 계정을 찾는 식의 계약."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.providers.dart.finance.accounts import (
    EQ_IDS,
    EQ_NMS,
    NI_IDS,
    NI_NMS,
    accountMatches,
    attributionRow,
    nameMatches,
)

pytestmark = pytest.mark.unit

_UNCODED = "-표준계정코드 미사용-"


def _rows(*names: str) -> pl.DataFrame:
    return pl.DataFrame({"account_id": [_UNCODED] * len(names), "account_nm": list(names)})


def test_accountNamesIgnoreSpacesAndNumerals() -> None:
    """번호나 공백을 넣어 적은 계정도 같은 계정이고, 이름이 다른 계정은 제외한다."""
    profit = _rows("Ⅵ.당기순이익(손실)", "분기 순이익", "법인세차감전순이익")
    assert profit.filter(accountMatches(NI_IDS, NI_NMS))["account_nm"].to_list() == [
        "Ⅵ.당기순이익(손실)",
        "분기 순이익",
    ]
    assert _rows("자 본 총 계", "부채와자본총계").filter(accountMatches(EQ_IDS, EQ_NMS)).height == 1


def test_attributionRowExcludesComprehensiveIncome() -> None:
    """순이익과 자본의 귀속만 선택한다."""
    names = (
        "지배기업소유지분",
        "비지배지분",
        "지배기업소유주지분총포괄손익",
        "지배기업의 소유주 계속영업이익(손실)",
        "이자비용",
    )
    assert _rows(*names).filter(attributionRow())["account_nm"].to_list() == ["지배기업소유지분", "비지배지분"]


def test_nameMatchesComparesNamesOnly() -> None:
    rows = _rows("자 본 총 계", "Ⅵ.당기순이익(손실)", "부채총계")
    assert rows.filter(nameMatches({"자본총계", "당기순이익(손실)"}))["account_nm"].to_list() == [
        "자 본 총 계",
        "Ⅵ.당기순이익(손실)",
    ]
