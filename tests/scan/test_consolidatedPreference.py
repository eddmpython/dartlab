"""회사별 연결재무제표 선택 회귀.

우선 판정이 회사별이 아니라 유니버스 전체 결정으로 구현돼 있었다. 연결 행이 하나라도 있으면 전체를 연결로 좁혔기
때문에, 별도만 제출하는 회사가 "다른 회사가 연결을 냈다" 는 이유로 전종목 표에서 통째로 사라졌다. 사라진 회사는 표에
없으니 사용자가 빠졌다는 사실조차 볼 수 없다.
"""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.scan.debt import risk, scanner
from dartlab.scan.io import parquet as parquetIo

pytestmark = pytest.mark.unit


def _rows(accounts: list[tuple[str, str, str]]) -> pl.DataFrame:
    """연결과 별도를 모두 내는 CONS01, 별도만 내는 SOLO01."""
    return pl.DataFrame(
        [
            {
                "stockCode": code,
                "bsns_year": "2025",
                "sj_div": statement,
                "fs_nm": scope,
                "account_id": account,
                "account_nm": "",
                "thstrm_amount": str(int(amount) * scale),
            }
            for code, scope, scale in [
                ("CONS01", "연결재무제표", 10),
                ("CONS01", "재무제표", 9),
                ("SOLO01", "재무제표", 4),
            ]
            for statement, account, amount in accounts
        ]
    )


def testAccountMapKeepsStandaloneOnlyCompany(tmp_path, monkeypatch) -> None:
    """실제 계정 스캔 소비자가 혼합 유니버스에서 별도 회사를 잃지 않는다."""
    _rows([("IS", "Revenue", "10")]).write_parquet(tmp_path / "finance.parquet")
    monkeypatch.setattr(parquetIo, "_ensureScanData", lambda **_kwargs: tmp_path)

    assert parquetIo.scanFinanceParquets("IS", {"Revenue"}, {"매출액"}) == {"CONS01": 100.0, "SOLO01": 40.0}


def testDebtRatioKeepsStandaloneOnlyCompany() -> None:
    result = scanner._debtMix(_rows([("BS", "Liabilities", "10"), ("BS", "Equity", "5")]))

    assert result == {"CONS01": {"총부채": 100.0, "부채비율": 200.0}, "SOLO01": {"총부채": 40.0, "부채비율": 200.0}}


def testInterestCoverageUsesInterestWhenDisclosedAndSkipsFinancialFirms() -> None:
    """금융비용에는 외환·파생 손실이 있다. 유동부채를 구분하지 않는 금융회사의 이자는 영업 원가다."""
    accounts = [
        ("IS", "dart_OperatingIncomeLoss", "60"),
        ("IS", "ifrs-full_FinanceCosts", "30"),
        ("BS", "ifrs-full_CurrentLiabilities", "1"),
    ]
    assert risk._icr(_rows(accounts)) == {"CONS01": 2.0, "SOLO01": 2.0}
    assert risk._icr(_rows([*accounts, ("IS", "ifrs-full_InterestExpense", "10")])) == {"CONS01": 6.0, "SOLO01": 6.0}
    assert risk._icr(_rows(accounts[:2])) == {}
