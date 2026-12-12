"""providers/dart/finance/pivotStandalone.py: 누적 금액의 분기 단독 값 변환."""

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def test_normalize_quarter_requires_immediately_previous_quarter() -> None:
    """Q2가 없으면 Q3 누적값에서 Q1을 빼서 가짜 standalone을 만들지 않는다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024", "2024"],
            "sj_div": ["IS", "IS"],
            "account_id": ["ifrs-full_Revenue", "ifrs-full_Revenue"],
            "reprt_nm": ["1분기", "3분기"],
            "thstrm_amount": ["100", "330"],
            "thstrm_add_amount": ["100", "330"],
        }
    )

    normalized = _normalizeQ4(raw)
    values = dict(zip(normalized["reprt_nm"].to_list(), normalized["_normalized_amount"].to_list(), strict=True))

    assert values == {"1분기": 100.0, "3분기": None}


def test_normalize_quarter_uses_immediately_previous_quarter() -> None:
    """Q1과 Q2가 연속하면 Q2 누적값을 정상 차감한다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024", "2024"],
            "sj_div": ["IS", "IS"],
            "account_id": ["ifrs-full_Revenue", "ifrs-full_Revenue"],
            "reprt_nm": ["1분기", "2분기"],
            "thstrm_amount": ["100", "250"],
            "thstrm_add_amount": ["100", "250"],
        }
    )

    normalized = _normalizeQ4(raw)
    values = dict(zip(normalized["reprt_nm"].to_list(), normalized["_normalized_amount"].to_list(), strict=True))

    assert values == {"1분기": 100.0, "2분기": 150.0}


def test_normalize_quarter_isolates_nonstandard_accounts_with_shared_placeholder_id() -> None:
    """같은 placeholder ID를 쓰는 사내계정끼리 누적 차감값이 섞이지 않는다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 4,
            "sj_div": ["IS"] * 4,
            "account_id": ["-표준계정코드 미사용-"] * 4,
            "account_nm": ["제품매출", "용역매출", "제품매출", "용역매출"],
            "account_detail": ["국내", "국내", "국내", "국내"],
            "reprt_nm": ["1분기", "1분기", "2분기", "2분기"],
            "thstrm_amount": ["100", "40", "260", "90"],
            "thstrm_add_amount": ["100", "40", "260", "90"],
        }
    )

    normalized = _normalizeQ4(raw)
    q2 = normalized.filter(pl.col("reprt_nm") == "2분기").sort("account_nm")

    assert dict(zip(q2["account_nm"].to_list(), q2["_normalized_amount"].to_list(), strict=True)) == {
        "용역매출": 50.0,
        "제품매출": 160.0,
    }


def test_repair_cf_quarter_profit_replaces_three_month_value_with_year_to_date() -> None:
    """CF 2분기 당기순이익에 IS 3개월 값이 들어 있으면 IS 누적 값으로 변경한다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4, repairCfQuarterAmounts

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 4,
            "fs_div": ["CFS"] * 4,
            "sj_div": ["IS", "IS", "CF", "CF"],
            "account_id": ["ifrs-full_ProfitLoss"] * 4,
            "reprt_nm": ["1분기", "2분기", "1분기", "2분기"],
            "thstrm_amount": ["50", "30", "50", "30"],
            "thstrm_add_amount": ["50", "80", None, None],
        }
    )

    repaired = repairCfQuarterAmounts(raw)
    cf = _normalizeQ4(repaired).filter(pl.col("sj_div") == "CF").sort("reprt_nm")

    assert repaired.filter((pl.col("sj_div") == "CF") & (pl.col("reprt_nm") == "2분기"))["thstrm_amount"].item() == "80"
    assert cf["_normalized_amount"].to_list() == [50.0, 30.0]


def test_repair_cf_quarter_profit_keeps_cumulative_value_and_other_fs_div() -> None:
    """CF 값이 이미 누적이거나 IS와 fs_div가 다르면 변경하지 않는다."""
    from dartlab.providers.dart.finance.pivotStandalone import repairCfQuarterAmounts

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 3,
            "fs_div": ["CFS", "CFS", "OFS"],
            "sj_div": ["IS", "CF", "CF"],
            "account_id": ["ifrs-full_ProfitLoss"] * 3,
            "reprt_nm": ["2분기"] * 3,
            "thstrm_amount": ["30", "80", "30"],
            "thstrm_add_amount": ["80", None, None],
        }
    )

    assert repairCfQuarterAmounts(raw)["thstrm_amount"].to_list() == ["30", "80", "30"]


def _renamedOperatingProfitFrame() -> pl.DataFrame:
    """1~3분기와 4분기의 영업이익 계정 ID가 다르고 사내 영업이익 줄이 함께 있는 frame."""
    standard = ["ifrs-full_ProfitLossFromOperatingActivities"] * 3 + ["dart_OperatingIncomeLoss"]
    return pl.DataFrame(
        {
            "bsns_year": ["2023"] * 6,
            "fs_div": ["CFS"] * 6,
            "sj_div": ["IS"] * 6,
            "account_id": [*standard, "-표준계정코드 미사용-", "-표준계정코드 미사용-"],
            "account_nm": ["영업이익"] * 4 + ["신용손실충당금 반영전 영업이익"] * 2,
            "account_detail": [None] * 6,
            "reprt_nm": ["1분기", "2분기", "3분기", "4분기", "3분기", "4분기"],
            "thstrm_amount": ["100", "110", "120", "450", "500", "700"],
            "thstrm_add_amount": ["100", "210", "330", None, "500", None],
        }
    )


def test_link_renamed_accounts_subtracts_previous_quarter_of_old_account_id() -> None:
    """4분기에 계정 ID가 달라진 영업이익도 3분기 누적 값을 차감한다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    normalized = _normalizeQ4(_renamedOperatingProfitFrame())
    q4 = normalized.filter(pl.col("reprt_nm") == "4분기")
    values = dict(zip(q4["account_id"].to_list(), q4["_normalized_amount"].to_list(), strict=True))

    assert values == {"dart_OperatingIncomeLoss": 120.0, "-표준계정코드 미사용-": 200.0}


def test_link_renamed_accounts_fills_series_with_standard_chain() -> None:
    """피벗한 영업이익 4분기는 사내 줄이 아니라 이어진 표준 계정의 값이다."""
    from dartlab.providers.dart.finance.pivot import _normalizeFinanceFrame, _pivotToSeries

    frame, periods = _normalizeFinanceFrame(_renamedOperatingProfitFrame())
    series = _pivotToSeries(frame, periods)

    assert series["IS"]["operating_profit"] == [100.0, 110.0, 120.0, 120.0]


def test_link_renamed_accounts_skips_quarter_with_two_standard_ids() -> None:
    """한 분기에 같은 snakeId의 표준 계정 ID가 둘이면 계열을 연결하지 않는다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 3,
            "sj_div": ["IS"] * 3,
            "account_id": ["ifrs-full_Revenue", "dart_Revenue", "dart_Revenue"],
            "account_nm": ["영업수익", "영업수익", "영업수익"],
            "reprt_nm": ["1분기", "1분기", "2분기"],
            "thstrm_amount": ["100", "40", "50"],
            "thstrm_add_amount": ["100", "40", "90"],
        }
    )

    q2 = _normalizeQ4(raw).filter(pl.col("reprt_nm") == "2분기")

    assert q2["_normalized_amount"].to_list() == [50.0]


def test_link_renamed_accounts_skips_different_line_names() -> None:
    """계정명이 다른 표준 계정 ID는 같은 snakeId여도 연결하지 않는다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 2,
            "sj_div": ["IS"] * 2,
            "account_id": [
                "ifrs-full_SellingGeneralAndAdministrativeExpense",
                "dart_TotalSellingGeneralAdministrativeExpenses",
            ],
            "account_nm": ["판매비와관리비", "판매비와일반관리비"],
            "reprt_nm": ["3분기", "4분기"],
            "thstrm_amount": ["300", "450"],
            "thstrm_add_amount": ["300", None],
        }
    )

    q4 = _normalizeQ4(raw).filter(pl.col("reprt_nm") == "4분기")

    assert q4["_normalized_amount"].to_list() == [None]


def test_link_renamed_accounts_keeps_rows_of_one_account_id_together() -> None:
    """계정명에 따라 snakeId가 달라지는 계정 ID는 연결하지 않고 그 ID의 계열을 유지한다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2024"] * 3,
            "sj_div": ["CF"] * 3,
            "account_id": [
                "dart_CustomUnknownLine",
                "dart_CustomUnknownLine",
                "ifrs-full_ProfitLossFromOperatingActivities",
            ],
            "account_nm": ["영업이익", "매출액", "영업이익"],
            "reprt_nm": ["1분기", "2분기", "3분기"],
            "thstrm_amount": ["100", "250", "400"],
            "thstrm_add_amount": [None, None, None],
        }
    )

    normalized = _normalizeQ4(raw)
    values = dict(zip(normalized["reprt_nm"].to_list(), normalized["_normalized_amount"].to_list(), strict=True))

    assert values == {"1분기": 100.0, "2분기": 150.0, "3분기": None}


def test_link_renamed_accounts_skips_qualified_account_id() -> None:
    """환율변동효과 반영 전 현금 증감처럼 한정어가 붙은 계정 ID는 연결하지 않는다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    raw = pl.DataFrame(
        {
            "bsns_year": ["2025"] * 2,
            "sj_div": ["CF"] * 2,
            "account_id": [
                "ifrs-full_IncreaseDecreaseInCashAndCashEquivalents",
                "ifrs-full_IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges",
            ],
            "account_nm": ["현금및현금성자산의순증가(감소)", "현금및현금성자산의 순증가"],
            "reprt_nm": ["3분기", "4분기"],
            "thstrm_amount": ["-1675", "-3976"],
            "thstrm_add_amount": [None, None],
        }
    )

    q4 = _normalizeQ4(raw).filter(pl.col("reprt_nm") == "4분기")

    assert q4["_normalized_amount"].to_list() == [None]


def test_normalize_q4_keeps_source_order_of_duplicate_rows() -> None:
    """같은 계열·분기의 행이 둘이면 원본 순서를 유지한다."""
    from dartlab.providers.dart.finance.pivotStandalone import _normalizeQ4

    # 행이 적으면 안정 정렬이 아니어도 순서가 유지되므로, 병렬 정렬이 일어나는 크기로 확인한다.
    size = 20000
    raw = pl.DataFrame(
        {
            "bsns_year": ["2020"] * size,
            "sj_div": ["IS"] * size,
            "account_id": ["-표준계정코드 미사용-"] * size,
            "account_nm": [f"계속영업반기순이익{i % 3}" for i in range(size)],
            "reprt_nm": ["2분기"] * size,
            "thstrm_amount": [str(i) for i in range(size)],
            "thstrm_add_amount": [None] * size,
        }
    )

    for _ in range(3):
        normalized = _normalizeQ4(raw)
        for group in normalized.partition_by("account_nm"):
            amounts = group["thstrm_amount"].to_list()
            assert amounts == sorted(amounts)
