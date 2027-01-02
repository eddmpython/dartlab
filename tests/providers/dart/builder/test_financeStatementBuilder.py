"""providers/dart/builder/financeStatementBuilder.py mirror smoke — P6."""

import pytest

pytestmark = pytest.mark.unit


def test_imports():
    import dartlab.providers.dart.builder.financeStatementBuilder  # noqa: F401


def test_aggregate_cis_annual_callable() -> None:
    """aggregateCisAnnual() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import aggregateCisAnnual

    assert callable(aggregateCisAnnual)


def test_build_finance_series_callable() -> None:
    """buildFinanceSeries() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import buildFinanceSeries

    assert callable(buildFinanceSeries)


def test_build_ratios_use_confirmed_amounts_of_requested_basis() -> None:
    """분기는 최근 12개월, 연간은 끝난 사업연도, 별도는 별도재무제표의 확정 금액으로 계산한다."""
    from types import SimpleNamespace

    import polars as pl

    from dartlab.providers.dart.builder.financeStatementBuilder import buildRatios

    def amounts(equity: float, latest: float, annual: float) -> dict:
        row = {"equity": equity, "ownersEquity": None, "ownersNetIncome": None}
        return {"2026Q3": row | {"netIncome": latest}, "2025Q4": row | {"netIncome": annual}}

    def build(period: str, scope: str):
        periods = ["2025", "2026Q3"] if period == "y" else ["2025-Q4", "2026-Q3"]
        return {"BS": {"total_stockholders_equity": [100.0, 100.0]}, "IS": {"net_profit": [1.0, 1.0]}}, periods

    filed = {"CFS": amounts(100.0, 30.0, 20.0), "OFS": amounts(200.0, 30.0, 20.0)}
    company = SimpleNamespace(
        _cache={}, _hasFinance=True, sector=None, _getFinanceBuild=build, _reportedAmounts=lambda scope: filed[scope]
    )

    def roe(**options) -> dict:
        table = buildRatios(company, **options).filter(pl.col("항목").str.contains("ROE"))
        return table.drop("분류", "항목").row(0, named=True)

    assert roe() == {"2026Q3": 30.0, "2025Q4": 20.0}
    assert roe(freq="Y") == {"2025": 20.0}
    assert roe(scope="separate") == {"2026Q3": 15.0, "2025Q4": 10.0}


def test_finance_cis_annual_callable() -> None:
    """financeCisAnnual() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import financeCisAnnual

    assert callable(financeCisAnnual)


def test_finance_cis_quarterly_callable() -> None:
    """financeCisQuarterly() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import financeCisQuarterly

    assert callable(financeCisQuarterly)


def test_finance_or_docs_statement_callable() -> None:
    """financeOrDocsStatement() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import financeOrDocsStatement

    assert callable(financeOrDocsStatement)


def test_finance_stmt_callable() -> None:
    """financeStmt() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import financeStmt

    assert callable(financeStmt)


def test_ratio_series_callable() -> None:
    """ratioSeries() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import ratioSeries

    assert callable(ratioSeries)


def test_sce_callable() -> None:
    """sce() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import sce

    assert callable(sce)


def test_sce_matrix_callable() -> None:
    """sceMatrix() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import sceMatrix

    assert callable(sceMatrix)


def test_sce_series_annual_callable() -> None:
    """sceSeriesAnnual() callable smoke."""
    from dartlab.providers.dart.builder.financeStatementBuilder import sceSeriesAnnual

    assert callable(sceSeriesAnnual)
