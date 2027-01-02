"""브라우저용 경량 재무 파일은 전량본과 같은 최근 12개월 금액을 계산할 수 있어야 한다."""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.providers.dart.finance.accounts import EQ_OWNERS_IDS, EQ_OWNERS_NMS, NI_OWNERS_IDS, NI_OWNERS_NMS
from dartlab.providers.dart.finance.periodAmounts import latestAccountValues
from dartlab.scan.builders.kr import financeLite

pytestmark = pytest.mark.unit


def _row(code: str, period: str, amount: int, cumulative: int | None = None, compared: int | None = None) -> dict:
    report, label = {"3": ("11014", "3분기"), "4": ("11011", "4분기")}[period[-1]]
    return {
        "stockCode": code,
        "bsns_year": period[:4],
        "reprt_nm": label,
        "reprt_code": report,
        "sj_div": "CIS",
        "fs_nm": "연결재무제표",
        "account_id": "ifrs-full_ProfitLossAttributableToOwnersOfParent",
        "account_nm": "지배기업의 소유주",
        "currency": "KRW",
        "thstrm_amount": str(amount),
        "thstrm_add_amount": None if cumulative is None else str(cumulative),
        "frmtrm_amount": None,
        "frmtrm_add_amount": None if compared is None else str(compared),
        "frmtrm_q_amount": None if compared is None else str(compared),
    }


def testLiteFileReproducesTheFullTwelveMonths(tmp_path, monkeypatch) -> None:
    rows = pl.DataFrame(
        [
            _row("FULL", "2025Q3", 20, 70),
            _row("FULL", "2025Q4", 100),
            _row("FULL", "2026Q3", 40, 90, 70),
            _row("RESTATED", "2025Q3", 20, 70),
            _row("RESTATED", "2025Q4", 100),
            _row("RESTATED", "2026Q3", 40, 90, 65),
            _row("GAP", "2025Q4", 100),
            _row("GAP", "2026Q3", 40, 90, 65),
        ],
        infer_schema_length=None,
    )
    rows = pl.concat(
        [
            rows,
            rows.filter(pl.col("reprt_nm") == "3분기").with_columns(
                pl.lit("BS").alias("sj_div"),
                pl.lit("ifrs-full_EquityAttributableToOwnersOfParent").alias("account_id"),
                pl.lit(None, dtype=pl.Utf8).alias("thstrm_add_amount"),
            ),
        ]
    )
    rows.write_parquet(tmp_path / "finance.parquet")
    monkeypatch.setattr(financeLite, "scanDir", lambda: tmp_path)

    lite = pl.read_parquet(financeLite.buildFinanceLite(verbose=False))

    specs = {
        "netIncome": (NI_OWNERS_IDS, NI_OWNERS_NMS, {"IS", "CIS"}),
        "equity": (EQ_OWNERS_IDS, EQ_OWNERS_NMS, {"BS"}),
    }
    assert latestAccountValues(lite, specs).equals(latestAccountValues(rows, specs))
    assert latestAccountValues(lite, specs)["netIncome"].to_list() == [120.0, 125.0, 120.0]
    kept = lite.filter(pl.col("frmtrm_add_amount").is_not_null() & (pl.col("sj_div") == "CIS"))
    assert sorted(kept["stockCode"].to_list()) == ["GAP", "RESTATED"]
