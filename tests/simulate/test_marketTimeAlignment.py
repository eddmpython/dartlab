"""국내·미국 시세와 공시의 시점 일치 검증."""

import polars as pl
import pytest

from dartlab.simulate import table, tableUs

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("market", [table, tableUs])
def test_fundWeekly_never_uses_a_later_filing(monkeypatch, market):
    grid = pl.DataFrame(
        {
            "code": ["A", "A", "B", "B", "A", "A"],
            "rceptDate": ["20240201"] * 2 + ["20240112"] * 2 + ["20240105"] * 2,
            "account": ["netIncome", "equity"] * 3,
            "amount": [90, 95, 12, 68, 10, 50],
        }
    )
    monkeypatch.setattr(market, "scanFinanceGrid", lambda baseDir: grid)
    weeks = pl.DataFrame({"date": ["20240112", "20240105"], "week": [2, 1]})
    caps = pl.DataFrame(
        {"code": ["B", "A", "A", "B"], "date": ["20240105", "20240112"] * 2, "mktcap": [100, 200, 100, 100]}
    )
    result = market.fundWeekly(weeks, caps).sort("code", "week")
    assert result.rows() == [("A", 1, 0.1, 0.5), ("A", 2, 0.05, 0.25), ("B", 2, 0.12, 0.68)]


def test_dailyHighLow_preserves_market_units_and_excludes_inverted_ranges(tmp_path):
    kr = tmp_path / "gov/prices/date"
    us = tmp_path / "edgar/prices"
    kr.mkdir(parents=True)
    us.mkdir(parents=True)
    data = pl.DataFrame(
        {
            "date": ["20240105", "20240108"],
            "ticker": ["A", "A"],
            "high": [12, 8],
            "low": [8, 12],
            "close": [10, 10],
            "volume": [50, 50],
        }
    )
    data.write_parquet(us / "daily.parquet")
    data.select(
        BAS_DD="date", ISU_CD="ticker", TDD_HGPRC="high", TDD_LWPRC="low", TDD_CLSPRC="close", MKTCAP=pl.lit(900)
    ).write_parquet(kr / "2024.parquet")
    assert table.dailyHighLow(tmp_path).rows() == [("20240105", "A", 12, 8, 10, 900)]
    assert tableUs.dailyHighLow(tmp_path).rows() == [("20240105", "A", 12, 8, 10, 500)]


def test_usPrices_prefer_recent_history_and_align_older_company_file(tmp_path):
    """배당을 반영한 회사별 파일과 반영하지 않은 최근 이력을 섞으면 이어지는 날에 없는 급등락이 생긴다."""
    base = tmp_path / "edgar/prices"
    (base / "company").mkdir(parents=True)

    def bars(days, close, volume):
        return pl.DataFrame({"date": days, "high": close, "low": close, "close": close, "volume": volume})

    adjusted = bars(["20240103", "20240104", "20240105", "20240108"], [45.0, 46.0, 47.0, 48.0], [200] * 4)
    adjusted.write_parquet(base / "company/A.parquet")
    adjusted.write_parquet(base / "company/OLD.parquet")
    bars(["20240105", "20240108", "20240109"], [94.0, 96.0, 97.0], [100] * 3).with_columns(
        ticker=pl.lit("A")
    ).write_parquet(base / "daily.parquet")

    prices = tableUs.dailyPrices(tmp_path).sort("code", "date")
    one = prices.filter(pl.col("code") == "A")
    assert one["date"].to_list() == ["20240103", "20240104", "20240105", "20240108", "20240109"]
    assert one["close"].to_list() == [90.0, 92.0, 94.0, 96.0, 97.0]
    assert one["mktcap"].to_list()[:2] == [9000.0, 9200.0]  # 거래대금은 원래 파일과 같다
    assert prices.filter(pl.col("code") == "OLD")["close"].to_list() == [45.0, 46.0, 47.0, 48.0]
