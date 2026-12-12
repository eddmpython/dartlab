"""providers/dart/finance/sourcePriority.py 계약 검증."""

import polars as pl
import pytest

from dartlab.providers.dart.finance.sourcePriority import applyCfsPriority

pytestmark = pytest.mark.unit


def testSeparateDoesNotSwitchToWiderConsolidatedSheet():
    """별도 원본이 연결보다 작아도 그 값을 유지하며 누락 시 연결로 바꾸지 않는다."""
    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 3,
            "reprt_nm": ["1분기"] * 3,
            "sj_div": ["IS"] * 3,
            "fs_div": ["OFS", "CFS", "CFS"],
            "account_id": ["revenue", "revenue", "profit"],
            "thstrm_amount": ["90", "100", "10"],
        }
    )
    selected = applyCfsPriority(raw, "OFS")
    assert selected["thstrm_amount"].to_list() == ["90"]
    assert applyCfsPriority(raw.filter(pl.col("fs_div") == "CFS"), "OFS").is_empty()


def test_cfs_priority_falls_back_when_ofs_strictly_dominates_coverage(caplog) -> None:
    """순이익 줄도 없는 한 줄짜리 불완전 CFS가 더 완전한 OFS 시트 전체를 가리지 않는다."""
    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 3,
            "reprt_nm": ["1분기"] * 3,
            "sj_div": ["IS"] * 3,
            "fs_div": ["CFS", "OFS", "OFS"],
            "account_id": ["ifrs-full_Revenue", "ifrs-full_Revenue", "ifrs-full_ProfitLoss"],
            "account_nm": ["매출액", "매출액", "당기순이익"],
            "thstrm_amount": ["100", "90", "10"],
        }
    )

    selected = applyCfsPriority(raw, "CFS")

    assert selected["fs_div"].unique().to_list() == ["OFS"]
    assert set(selected["account_nm"].to_list()) == {"매출액", "당기순이익"}
    assert "finance source fallback" in caplog.text


def test_cfs_priority_keeps_complete_consolidated_cash_flow_without_parent_only_lines() -> None:
    """연결 현금흐름표에 합계가 있으면 별도에만 있는 종속기업투자 줄 때문에 그 분기를 별도로 대체하지 않는다.

    분기마다 원본이 섞이면 누적값 차분으로 계산하는 분기 현금흐름이 틀린다.
    """
    ocf = "ifrs-full_CashFlowsFromUsedInOperatingActivities"
    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 5,
            "reprt_nm": ["2분기"] * 5,
            "sj_div": ["CF"] * 5,
            "fs_div": ["CFS", "CFS", "OFS", "OFS", "OFS"],
            "account_id": [ocf, "ifrs-full_PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities"] * 2
            + ["-표준계정코드 미사용-"],
            "account_nm": ["영업활동으로 인한 순현금흐름", "무형자산의 취득"] * 2 + ["종속기업투자의 취득"],
            "thstrm_amount": ["-9947903", "-25359", "-8826044", "-20000", "-500"],
        }
    )

    selected = applyCfsPriority(raw, "CFS")

    assert selected["fs_div"].unique().to_list() == ["CFS"]
    assert selected["thstrm_amount"].to_list() == ["-9947903", "-25359"]


def test_cfs_priority_keeps_preference_when_coverages_differ_without_dominance() -> None:
    """양쪽 계정 구성이 다르면 행 수만으로 source를 바꾸지 않는다."""
    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 3,
            "reprt_nm": ["1분기"] * 3,
            "sj_div": ["IS"] * 3,
            "fs_div": ["CFS", "OFS", "OFS"],
            "account_id": ["ifrs-full_Revenue", "dart_OperatingIncomeLoss", "ifrs-full_ProfitLoss"],
            "account_nm": ["매출액", "영업이익", "당기순이익"],
            "thstrm_amount": ["100", "10", "8"],
        }
    )

    selected = applyCfsPriority(raw, "CFS")

    assert selected["fs_div"].unique().to_list() == ["CFS"]
    assert selected["account_nm"].to_list() == ["매출액"]
