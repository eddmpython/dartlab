"""providers/dart/finance/pivot.py mirror smoke."""

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def test_imports():
    try:
        import dartlab.providers.dart.finance.pivot  # noqa: F401
    except ImportError as e:
        pytest.skip(f"module import requires data/env: {e}")


def test_build_annual_callable() -> None:
    """buildAnnual() callable smoke."""
    from dartlab.providers.dart.finance.pivot import buildAnnual

    assert callable(buildAnnual)


def test_build_cumulative_callable() -> None:
    """buildCumulative() callable smoke."""
    from dartlab.providers.dart.finance.pivot import buildCumulative

    assert callable(buildCumulative)


def test_build_sce_annual_callable() -> None:
    """buildSceAnnual() callable smoke."""
    from dartlab.providers.dart.finance.pivot import buildSceAnnual

    assert callable(buildSceAnnual)


def test_build_sce_matrix_callable() -> None:
    """buildSceMatrix() callable smoke."""
    from dartlab.providers.dart.finance.pivot import buildSceMatrix

    assert callable(buildSceMatrix)


def test_build_timeseries_callable() -> None:
    """buildTimeseries() callable smoke."""
    from dartlab.providers.dart.finance.pivot import buildTimeseries

    assert callable(buildTimeseries)


def test_clear_finance_cache_callable() -> None:
    """clearFinanceCache() callable smoke."""
    from dartlab.providers.dart.finance.pivot import clearFinanceCache

    assert callable(clearFinanceCache)


def test_annual_flow_requires_contiguous_complete_quarters() -> None:
    """연간/부분연도 flow는 필요한 분기 하나라도 빠지면 합계를 발행하지 않는다."""
    from dartlab.providers.dart.finance.pivot import _aggregateAnnual

    series = {
        "IS": {
            "complete": [10.0, 20.0, 30.0, 40.0, 5.0, 6.0],
            "accountGap": [10.0, None, 30.0, 40.0, 5.0, None],
        },
        "BS": {"assets": [100.0, 110.0, 120.0, 130.0, 140.0, 150.0]},
        "CF": {},
    }
    periods = ["2024-Q1", "2024-Q2", "2024-Q3", "2024-Q4", "2025-Q1", "2025-Q2"]

    annual, labels = _aggregateAnnual(series, periods)

    assert labels == ["2024", "2025Q2"]
    assert annual["IS"]["complete"] == [100.0, 11.0]
    assert annual["IS"]["accountGap"] == [None, None]
    assert annual["BS"]["assets"] == [130.0, 150.0]


def test_annual_flow_rejects_missing_global_quarter() -> None:
    """Q1+Q3만 존재하는 horizon은 2분기 누락을 건너뛰어 합산하지 않는다."""
    from dartlab.providers.dart.finance.pivot import _aggregateAnnual

    annual, labels = _aggregateAnnual(
        {"IS": {"sales": [10.0, 30.0]}, "BS": {}, "CF": {}},
        ["2025-Q1", "2025-Q3"],
    )

    assert labels == ["2025Q3"]
    assert annual["IS"]["sales"] == [None]


def test_cumulative_flow_requires_every_prior_quarter() -> None:
    """YTD는 Q1부터 현재 분기까지의 horizon과 계정값이 모두 완전해야 한다."""
    from dartlab.providers.dart.finance.pivot import _aggregateCumulative

    cumulative, periods = _aggregateCumulative(
        {
            "IS": {
                "complete": [10.0, 20.0, 30.0],
                "accountGap": [10.0, None, 30.0],
            },
            "BS": {"assets": [100.0, 110.0, 120.0]},
            "CF": {},
        },
        ["2025-Q1", "2025-Q2", "2025-Q3"],
    )

    assert periods == ["2025-Q1", "2025-Q2", "2025-Q3"]
    assert cumulative["IS"]["complete"] == [10.0, 30.0, 60.0]
    assert cumulative["IS"]["accountGap"] == [10.0, None, None]
    assert cumulative["BS"]["assets"] == [100.0, 110.0, 120.0]


def test_cumulative_flow_rejects_missing_global_quarter() -> None:
    """Q2가 horizon에 없으면 Q3를 Q1+Q3의 가짜 YTD로 만들지 않는다."""
    from dartlab.providers.dart.finance.pivot import _aggregateCumulative

    cumulative, _ = _aggregateCumulative(
        {"IS": {"sales": [10.0, 30.0]}, "BS": {}, "CF": {}},
        ["2025-Q1", "2025-Q3"],
    )

    assert cumulative["IS"]["sales"] == [10.0, None]


def test_normalize_quarter_requires_immediately_previous_quarter() -> None:
    """Q2가 없으면 Q3 누적값에서 Q1을 빼서 가짜 standalone을 만들지 않는다."""
    from dartlab.providers.dart.finance.pivot import _normalizeQ4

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
    from dartlab.providers.dart.finance.pivot import _normalizeQ4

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
    from dartlab.providers.dart.finance.pivot import _normalizeQ4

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
    from dartlab.providers.dart.finance.pivot import _normalizeQ4, _repairCfQuarterAmounts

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

    repaired = _repairCfQuarterAmounts(raw)
    cf = _normalizeQ4(repaired).filter(pl.col("sj_div") == "CF").sort("reprt_nm")

    assert repaired.filter((pl.col("sj_div") == "CF") & (pl.col("reprt_nm") == "2분기"))["thstrm_amount"].item() == "80"
    assert cf["_normalized_amount"].to_list() == [50.0, 30.0]


def test_repair_cf_quarter_profit_keeps_cumulative_value_and_other_fs_div() -> None:
    """CF 값이 이미 누적이거나 IS와 fs_div가 다르면 변경하지 않는다."""
    from dartlab.providers.dart.finance.pivot import _repairCfQuarterAmounts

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

    assert _repairCfQuarterAmounts(raw)["thstrm_amount"].to_list() == ["30", "80", "30"]


def test_fill_snake_id_gaps_joins_net_income_quarters_into_net_profit() -> None:
    """계정 ID로 net_income에 연결된 분기를 net_profit의 빈 분기에 채운다."""
    from dartlab.providers.dart.finance.pivot import _fillSnakeIdGaps

    series = {
        "IS": {"net_profit": [None, None, None, 100.0], "net_income": [10.0, 20.0, 30.0, None]},
        "BS": {"noncurrent_assets": [None, 5.0], "non_current_assets": [4.0, None]},
        "CF": {"net_profit": [None, 7.0], "net_income": [1.0, None]},
    }

    _fillSnakeIdGaps(series)

    assert series["IS"]["net_profit"] == [10.0, 20.0, 30.0, 100.0]
    assert series["BS"]["noncurrent_assets"] == [4.0, 5.0]
    assert series["CF"]["net_profit"] == [None, 7.0]
