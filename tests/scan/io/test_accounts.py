"""회사별 최신 재무 금액의 기간 계산 계약.

DART 분기보고서의 손익 ``thstrm_amount`` 는 석 달 금액이고 현금흐름은 연초 누적이다. 최신 분기 행을 그대로 사용하면
회전율과 이익률이 회사마다 다른 기간으로 계산된다(2026-12 공개 자료에서 효율성 등급 1,619개가 달라졌다).
"""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.scan.io.accounts import (
    NI_IDS,
    NI_NMS,
    NI_OWNERS_IDS,
    NI_OWNERS_NMS,
    OCF_IDS,
    OCF_NMS,
    REVENUE_IDS,
    REVENUE_NMS,
    TA_IDS,
    TA_NMS,
    amountExpr,
    annualAccountValues,
    latestAccountValues,
    quarterAccountValues,
)

pytestmark = pytest.mark.unit

_REPORTS = {1: ("11013", "1분기"), 2: ("11012", "2분기"), 3: ("11014", "3분기"), 4: ("11011", "4분기")}
_REVENUE = {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})}
_CASHFLOW = {"ocf": (OCF_IDS, OCF_NMS, {"CF"})}
_ASSETS = {"assets": (TA_IDS, TA_NMS, {"BS"})}


def _row(
    period: str, statement: str = "CIS", account: str = "ifrs-full_Revenue", name: str = "매출액", **values
) -> dict:
    """``"2026Q3"`` 보고서의 한 행. 금액은 DART 열 이름으로 준다."""
    code, label = _REPORTS[int(period[-1])]
    return {
        "stockCode": values.pop("stockCode", "A"),
        "bsns_year": period[:4],
        "reprt_code": code,
        "reprt_nm": label,
        "sj_div": statement,
        "fs_nm": values.pop("scope", "연결재무제표"),
        "account_id": account,
        "account_nm": name,
        "currency": values.pop("currency", "KRW"),
        **{column: None for column in ("thstrm_amount", "thstrm_add_amount")},
        **{column: None for column in ("frmtrm_amount", "frmtrm_add_amount", "frmtrm_q_amount")},
        **{column: str(value) for column, value in values.items()},
    }


def _ocfRow(period: str, **values) -> dict:
    return _row(period, "CF", "ifrs-full_CashFlowsFromUsedInOperatingActivities", "영업활동현금흐름", **values)


def _income() -> list[dict]:
    """2025년 연간 1,000, 3분기 누적 700, 2026년 3분기 누적 900(석 달 400)인 회사."""
    return [
        _row("2025Q3", thstrm_amount=250, thstrm_add_amount=700),
        _row("2025Q4", thstrm_amount=1_000),
        _row("2026Q2", thstrm_amount=300, thstrm_add_amount=500),
        _row("2026Q3", thstrm_amount=400, thstrm_add_amount=900),
    ]


def _value(rows: list[dict], specs: dict, **options):
    return latestAccountValues(pl.DataFrame(rows, infer_schema_length=None), specs, **options).row(0, named=True)


def test_incomeIsTheLastTwelveMonthsInComprehensiveStatements() -> None:
    """포괄손익계산서만 공시하는 회사도 당해 누적 + 직전 연간 - 전년 동기 누적으로 계산한다."""
    assert _value(_income(), _REVENUE) == {
        "stockCode": "A",
        "currency": "KRW",
        "asOf": "2026Q3",
        "revenue": 1_200.0,
    }


def test_cashflowAmountIsAlreadyCumulative() -> None:
    rows = [
        _ocfRow("2025Q3", thstrm_amount=60),
        _ocfRow("2025Q4", thstrm_amount=100),
        _ocfRow("2026Q2", thstrm_amount=50),
        _ocfRow("2026Q3", thstrm_amount=90),
    ]
    assert _value(rows, _CASHFLOW)["ocf"] == 130.0
    assert _value(rows, _CASHFLOW, window="quarter")["ocf"] == 40.0


def test_annualReportIsTwelveMonthsByItself() -> None:
    assert _value([_row("2025Q4", thstrm_amount=1_000)], _REVENUE)["revenue"] == 1_000.0


@pytest.mark.parametrize("missing", ["2025Q3", "2025Q4"])
def test_incompleteTwelveMonthsIsNotReplacedByAShorterPeriod(missing: str) -> None:
    """석 달 금액이나 누적 금액을 12개월로 보이게 하지 않는다."""
    rows = [row for row in _income() if f"{row['bsns_year']}Q{row['reprt_nm'][0]}" != missing]
    assert _value(rows, _REVENUE)["revenue"] is None


def test_missingYearAgoReportUsesTheComparativeInThisYearsReport() -> None:
    """2025년 3분기 보고서가 수집되지 않은 회사가 541개다. 올해 보고서의 전년 동기 금액으로 계산한다."""
    rows = [row for row in _income() if row["reprt_nm"] != "3분기"]
    rows.append(_row("2026Q3", thstrm_amount=400, thstrm_add_amount=900, frmtrm_q_amount=240, frmtrm_add_amount=690))
    assert _value(rows, _REVENUE)["revenue"] == 1_210.0
    yearAgo = _value(rows, _REVENUE, window="quarter", yearsBack=1)
    assert (yearAgo["asOf"], yearAgo["revenue"]) == ("2025Q3", 240.0)


def test_reportedYearAgoAmountWinsOverTheRestatedComparative() -> None:
    """직전 연간과 같은 기준의 작년 보고서 금액을 우선한다."""
    rows = _income()
    rows[-1]["frmtrm_add_amount"] = "350"
    assert _value(rows, _REVENUE)["revenue"] == 1_200.0


def test_quarterGrowthComparesTheSameQuarter() -> None:
    assert _value(_income(), _REVENUE, window="quarter")["revenue"] == 400.0
    assert _value(_income(), _REVENUE, window="quarter", yearsBack=1)["revenue"] == 250.0


def test_cumulativeWrittenInTheQuarterColumnIsNotAQuarter() -> None:
    """바이오비쥬는 2026년 3분기 보고서의 석 달 칸에 아홉 달 누적을 적었다. 그대로 비교하면 전년 대비가 371.9%가 된다."""
    rows = [
        _row("2025Q3", thstrm_amount=66, thstrm_add_amount=245),
        _row("2026Q2", thstrm_amount=90, thstrm_add_amount=179),
        _row("2026Q3", thstrm_amount=313, thstrm_add_amount=313),
    ]
    assert _value(rows, _REVENUE, window="quarter")["revenue"] == 134
    # 1분기는 석 달과 누적이 원래 같다.
    assert _value([_row("2026Q1", thstrm_amount=89, thstrm_add_amount=89)], _REVENUE, window="quarter")["revenue"] == 89


def test_balanceIsTheLatestPeriodEnd() -> None:
    rows = [
        _row("2026Q2", "BS", "ifrs-full_Assets", "자산총계", thstrm_amount=9_999),
        _row("2026Q3", "BS", "ifrs-full_Assets", "자산총계", thstrm_amount="1,234"),
    ]
    assert _value(rows, _ASSETS)["assets"] == 1_234.0


def test_totalAndOwnersNetIncomeStaySeparate() -> None:
    """한화는 연결 순이익 3.05조 원 중 지배주주 몫이 0.48조 원이다. 행 순서로 섞이면 PER이 6배 달라진다."""
    specs = {
        "total": (NI_IDS, NI_NMS, {"IS", "CIS"}),
        "owners": (NI_OWNERS_IDS, NI_OWNERS_NMS, {"IS", "CIS"}),
    }
    rows = [
        _row("2025Q4", account="ifrs-full_ProfitLossAttributableToOwnersOfParent", name="지배기업", thstrm_amount=48),
        _row("2025Q4", account="ifrs-full_ProfitLoss", name="당기순이익", thstrm_amount=305),
    ]
    value = _value(rows, specs)
    assert (value["total"], value["owners"]) == (305.0, 48.0)


def test_standardAccountCodeWinsOverASameNamedRow() -> None:
    """유수홀딩스는 주당이익 행의 이름이 지배기업소유주지분순이익이다."""
    specs = {"owners": (NI_OWNERS_IDS, NI_OWNERS_NMS, {"IS", "CIS"})}
    rows = [
        _row("2025Q4", account="-표준계정코드 미사용-", name="지배기업소유주지분순이익", thstrm_amount=508),
        _row("2025Q4", account="ifrs-full_ProfitLossAttributableToOwnersOfParent", thstrm_amount=13_237_000_000),
    ]
    assert _value(rows, specs)["owners"] == 13_237_000_000.0


def test_scopeFollowsEachCompanysLatestReport() -> None:
    """별도만 공시하는 회사를 남기고, 과거 연결 재무제표에 고정하지 않는다."""
    rows = [
        _row("2025Q4", stockCode="BOTH", thstrm_amount=100),
        _row("2025Q4", stockCode="BOTH", scope="재무제표", thstrm_amount=90),
        _row("2025Q4", stockCode="SOLO", scope="재무제표", thstrm_amount=50),
        _row("2024Q4", stockCode="WAS", thstrm_amount=70),
        _row("2025Q4", stockCode="WAS", scope="재무제표", thstrm_amount=30),
    ]
    values = latestAccountValues(pl.DataFrame(rows, infer_schema_length=None), _REVENUE)
    assert dict(values.select("stockCode", "revenue").iter_rows()) == {"BOTH": 100.0, "SOLO": 50.0, "WAS": 30.0}


def test_annualSeriesUsesBusinessReportsOfOneScope() -> None:
    """연간 표는 사업보고서만 사용하고, 수집되지 않은 해는 다음 해 사업보고서의 전기 금액으로 채운다."""
    rows = [*_income(), _row("2023Q4", thstrm_amount=600)]
    rows[1]["frmtrm_amount"] = "800"
    values = annualAccountValues(pl.DataFrame(rows, infer_schema_length=None), _REVENUE)
    assert dict(values.drop_nulls().select("year", "revenue").iter_rows()) == {2023: 600.0, 2024: 800.0, 2025: 1_000.0}


def test_annualYearIsTheYearThePeriodEnds() -> None:
    """3월에 결산하는 회사의 2026년 3월 말 사업보고서는 DART 표기와 같이 2026년이다."""
    report = _row("2026Q1", thstrm_amount=240) | {"reprt_code": "11011"}
    values = annualAccountValues(pl.DataFrame([report], infer_schema_length=None), _REVENUE)
    assert values.drop_nulls("revenue").select("year", "revenue").rows() == [(2026, 240.0)]


def test_fourthQuarterIsAnnualMinusThirdQuarterCumulative() -> None:
    values = quarterAccountValues(pl.DataFrame(_income(), infer_schema_length=None), _REVENUE)
    assert dict(values.drop_nulls().select("asOf", "revenue").iter_rows()) == {
        "2025Q3": 250.0,
        "2025Q4": 300.0,
        "2026Q2": 300.0,
        "2026Q3": 400.0,
    }


def _company(assets: dict[str, int], scale: dict[str, int] | None = None) -> list[dict]:
    """분기마다 총자산과 같은 크기의 매출을 공시한 회사. ``scale`` 은 금액 단위를 잘못 제출한 분기의 배수다."""
    rows = []
    for period, amount in assets.items():
        filed = amount * (scale or {}).get(period, 1)
        rows.append(_row(period, "BS", "ifrs-full_Assets", "자산총계", thstrm_amount=filed))
        rows.append(_row(period, thstrm_amount=filed))
    return rows


def test_reportFiledInTheWrongUnitIsExcluded() -> None:
    """2021년 이후 11개 보고서가 천원이나 백만원 금액을 원 단위로 제출했다."""
    assets = {"2025Q1": 100, "2025Q2": 110, "2025Q3": 120, "2026Q1": 130}
    values = quarterAccountValues(pl.DataFrame(_company(assets, {"2025Q2": 1_000}), infer_schema_length=None), _REVENUE)
    assert values["asOf"].to_list() == ["2025Q1", "2025Q3", "2026Q1"]
    first = quarterAccountValues(
        pl.DataFrame(_company(assets, {"2025Q1": 1_000_000}), infer_schema_length=None), _REVENUE
    )
    assert first["asOf"].to_list() == ["2025Q2", "2025Q3", "2026Q1"]


def test_rapidGrowthIsNotAUnitError() -> None:
    """실적이 급증한 분기와 합병으로 자산이 늘어난 최신 보고서는 그대로 사용한다."""
    assets = {"2025Q1": 1, "2025Q2": 400, "2025Q3": 90_000, "2026Q1": 50_000_000}
    values = quarterAccountValues(pl.DataFrame(_company(assets), infer_schema_length=None), _REVENUE)
    assert values["revenue"].to_list() == [1.0, 400.0, 90_000.0, 50_000_000.0]


def test_currencyChangeDoesNotMixAmounts() -> None:
    """두산밥캣은 2023년부터 달러로 공시한다. 원화 시기의 금액과 비교하지 않고 통화를 함께 반환한다."""
    rows = [
        _row("2024Q4", thstrm_amount=9_000_000),
        _row("2025Q4", currency="USD", thstrm_amount=6_000, frmtrm_amount=5_000),
    ]
    now = _value(rows, _REVENUE)
    assert (now["currency"], now["revenue"]) == ("USD", 6_000.0)
    assert _value(rows, _REVENUE, yearsBack=1)["revenue"] == 5_000.0


def test_mixedOrMissingInputsAreRejected() -> None:
    rows = pl.DataFrame(_income(), infer_schema_length=None)
    with pytest.raises(ValueError, match="비어 있을 수 없습니다"):
        latestAccountValues(rows, {})
    with pytest.raises(ValueError, match="한쪽"):
        latestAccountValues(rows, {"mixed": ({"x"}, {"y"}, {"IS", "BS"})})
    with pytest.raises(ValueError, match="필요한 컬럼"):
        latestAccountValues(rows.drop("account_nm"), _REVENUE)
    with pytest.raises(ValueError, match="window"):
        latestAccountValues(rows, _REVENUE, window="month")


def test_amountExprParsesFiledNumbers() -> None:
    frame = pl.DataFrame({"raw": ["1,234", "△300", "(2,000)", "25%", "-", ""]})
    assert frame.select(amountExpr("raw"))["raw"].to_list() == [1234.0, -300.0, -2000.0, 25.0, None, None]
