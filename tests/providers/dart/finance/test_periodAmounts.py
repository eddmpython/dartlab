"""회사별 최신 재무 금액의 기간 계산 계약.

DART 분기보고서의 손익 ``thstrm_amount`` 는 석 달 금액이고 현금흐름은 연초 누적이다. 최신 분기 행을 그대로 사용하면
회전율과 이익률이 회사마다 다른 기간으로 계산된다(2026-12 공개 자료에서 효율성 등급 1,619개가 달라졌다).
"""

from __future__ import annotations

import polars as pl
import pytest

from dartlab.providers.dart.finance.accounts import (
    NI_IDS,
    NI_NMS,
    NI_OWNERS_IDS,
    NI_OWNERS_NMS,
    OCF_IDS,
    OCF_NMS,
    OP_IDS,
    OP_NMS,
    REVENUE_IDS,
    REVENUE_NMS,
    TA_IDS,
    TA_NMS,
    amountExpr,
)
from dartlab.providers.dart.finance.periodAmounts import (
    annualAccountValues,
    companyAmounts,
    latestAccountValues,
    quarterAccountValues,
    trailingAccountValues,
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


def _reports(*filed: tuple) -> list[dict]:
    """(분기, 석 달, 누적, 전년 석 달, 전년 누적)으로 만든 손익 보고서. 사업보고서는 (분기, 연간, None, 전년 연간)이다."""
    names = ("thstrm_amount", "thstrm_add_amount", "frmtrm_q_amount", "frmtrm_add_amount")
    rows = []
    for period, *amounts in filed:
        columns = ("thstrm_amount", "", "frmtrm_amount") if period.endswith("Q4") else names
        rows.append(_row(period, **{c: v for c, v in zip(columns, amounts, strict=False) if c and v is not None}))
    return rows


# 삼성바이오로직스는 2025년 11월 분할한 사업을 사업보고서부터 제외하고, 2026년 보고서에서 2025년 분기 금액을 재작성했다(억 원).
_SPLIT = _reports(
    ("2024Q3", 11_871, 32_909),
    ("2024Q4", 45_473),
    ("2025Q1", 12_983, 12_983),
    ("2025Q2", 12_899, 25_882),
    ("2025Q3", 16_602, 42_484, 11_871, 32_909),
    ("2025Q4", 45_570, None, 34_971),
    ("2026Q1", 12_571, 12_571, 9_995, 9_995),
    ("2026Q2", 13_209, 25_780, 10_142, 20_138),
    ("2026Q3", 14_903, 40_684, 12_575, 32_713),
)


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


def test_everyQuarterHasItsOwnTwelveMonths() -> None:
    """분기마다 그 분기까지의 12개월 금액을 계산하고, 뺄 금액이 없는 첫해 분기는 비운다."""
    table = trailingAccountValues(pl.DataFrame(_SPLIT, infer_schema_length=None), _REVENUE)
    amounts = dict(table.select("asOf", "revenue").iter_rows())
    assert amounts["2026Q3"] == _value(_SPLIT, _REVENUE)["revenue"]
    assert amounts["2026Q1"] == 12_571 + 45_570 - 9_995
    assert amounts["2025Q4"] == 45_570
    assert amounts["2024Q3"] is None


def test_twelveMonthsUseTheCumulativeOnTheAnnualReportBasis() -> None:
    """원래 누적을 빼면 12개월 매출이 5.35조 원이 아니라 4.38조 원이 되고, 2025년 4분기가 0.31조 원이 된다."""
    assert _value(_SPLIT, _REVENUE)["revenue"] == 40_684 + 45_570 - 32_713
    quarters = quarterAccountValues(pl.DataFrame(_SPLIT, infer_schema_length=None), _REVENUE)
    assert dict(quarters.select("asOf", "revenue").iter_rows()) == {
        "2024Q3": 11_871,
        "2024Q4": 12_564,
        "2025Q1": 9_995,
        "2025Q2": 10_142,
        "2025Q3": 12_575,
        "2025Q4": 12_857,
        "2026Q1": 12_571,
        "2026Q2": 13_209,
        "2026Q3": 14_903,
    }


def test_growthComparesTwoAmountsOfTheSameReport() -> None:
    """원래 2025년 3분기 매출(1.66조 원)과 비교하면 -10%지만 같은 보고서의 전년 금액과 비교하면 +19%다."""
    assert _value(_SPLIT, _REVENUE, window="quarterYearAgo")["revenue"] == 12_575
    # 사업보고서에서 전년 연간 금액을 재작성하면 같은 기준의 전년 4분기 금액은 공시되지 않는다.
    assert _value(_SPLIT[:6], _REVENUE, window="quarterYearAgo")["revenue"] is None
    annual = annualAccountValues(pl.DataFrame(_SPLIT, infer_schema_length=None), _REVENUE)
    assert dict(annual.drop_nulls().select("year", "revenue").iter_rows()) == {2024: 34_971, 2025: 45_570}


def test_amountsRestatedAfterTheAnnualReportAreNotSubtracted() -> None:
    """한화시스템은 2026년 3분기에 2025년 금액을 재작성했다. 1분기 금액이 그대로였으므로 사업보고서는 원래 기준이다."""
    rows = _reports(
        ("2025Q1", 6_901, 6_901),
        ("2025Q3", 8_077, 22_660),
        ("2025Q4", 36_642),
        ("2026Q1", 8_071, 8_071, 6_901, 6_901),
        ("2026Q3", 8_316, 23_637, 6_392, 18_324),
    )
    assert _value(rows, _REVENUE)["revenue"] == 23_637 + 36_642 - 22_660
    assert _value(rows, _REVENUE, window="quarterYearAgo")["revenue"] == 6_392


def test_cumulativeFiledWithTheWrongSignIsReplaced() -> None:
    """아이톡시는 2025년 3분기 누적 순손실 61.8억 원을 양수로 제출했다(백만 원)."""
    rows = _reports(
        ("2025Q1", -2_750, -2_750),
        ("2025Q3", -1_200, 6_180),
        ("2025Q4", -7_280),
        ("2026Q1", -300, -300, -2_750, -2_750),
        ("2026Q3", -350, -1_080, -1_200, -6_180),
    )
    for row in rows:
        row |= {"account_id": "ifrs-full_ProfitLoss", "account_nm": "당기순이익"}
    assert _value(rows, {"net": (NI_IDS, NI_NMS, {"IS", "CIS"})})["net"] == -1_080 - 7_280 + 6_180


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


_OPERATING = {"operating": (OP_IDS, OP_NMS, {"IS", "CIS"})}
_OWNERS = {
    "income": (NI_IDS, NI_NMS, {"IS", "CIS"}),
    "owners": (NI_OWNERS_IDS, NI_OWNERS_NMS, {"IS", "CIS"}),
}


def _operating(period: str, **values) -> dict:
    return _row(period, "CIS", "dart_OperatingIncomeLoss", "영업이익", **values)


def test_everyIncomeAccountSubtractsTheSameBasis() -> None:
    """사업보고서가 사업 분할을 먼저 반영했으면 매출과 영업이익 모두 재작성한 누적을 뺀다(AK홀딩스, 억 원)."""
    rows = [
        _row("2024Q4", thstrm_amount=44_883),
        _row("2025Q3", thstrm_amount=9_634, thstrm_add_amount=28_463),
        _row("2025Q4", thstrm_amount=32_357, frmtrm_amount=38_101),
        _row("2026Q3", thstrm_amount=10_523, thstrm_add_amount=30_155, frmtrm_add_amount=23_551),
        _operating("2024Q4", thstrm_amount=1_303),
        _operating("2025Q3", thstrm_amount=-557, thstrm_add_amount=-1_075),
        _operating("2025Q4", thstrm_amount=-1_479, frmtrm_amount=511),
        _operating("2026Q3", thstrm_amount=619, thstrm_add_amount=1_282, frmtrm_add_amount=-1_577),
    ]
    value = _value(rows, {**_REVENUE, **_OPERATING})
    assert (value["revenue"], value["operating"]) == (38_961.0, 1_380.0)
    assert _value(rows, _OPERATING)["operating"] == 1_380.0


def test_restatementAfterTheAnnualReportKeepsTheFiledCumulative() -> None:
    """2026년 1분기 보고서가 전년 매출을 그대로 공시했으면 사업보고서는 재작성 전 기준이다(한국첨단솔루션, 백만 원)."""
    rows = _reports(
        ("2024Q3", 7_180, 18_810, 8_190, 20_940),
        ("2024Q4", 21_740, None, 19_480),
        ("2025Q1", 4_330, 4_330, 3_640, 3_640),
        ("2025Q3", 4_470, 14_260, 5_530, 13_840),
        ("2025Q4", 18_900, None, 21_740),
        ("2026Q1", 6_240, 6_240, 4_330, 4_330),
        ("2026Q3", 2_350, 10_490, 3_590, 11_670),
    )
    assert _value(rows, _REVENUE)["revenue"] == 10_490 + 18_900 - 14_260


def test_twelveMonthRevenueIsEmptyBelowTheCurrentCumulative() -> None:
    """연간 매출이 전년 누적 매출보다 작게 공시된 회사는 12개월 매출을 계산할 수 없다(THE E&M, 백만 원)."""
    rows = _reports(
        ("2025Q3", 4_260, 13_360, 5_010, 17_120),
        ("2025Q4", 12_340, None, 22_200),
        ("2026Q3", 6_740, 20_260, 4_260, 13_360),
    )
    assert _value(rows, _REVENUE)["revenue"] is None


def test_originalBasisIsKeptWhenOnlyTheLatestReportRestated() -> None:
    """사업보고서의 전년 금액이 그대로면 재작성은 그 뒤에 이루어졌으므로 원래 누적을 뺀다(한화, 억 원)."""
    rows = [
        _row("2024Q4", thstrm_amount=556_468),
        _row("2025Q3", thstrm_amount=177_866, thstrm_add_amount=536_714),
        _row("2025Q4", thstrm_amount=747_854, frmtrm_amount=556_468),
        _row("2026Q3", thstrm_amount=180_000, thstrm_add_amount=540_000, frmtrm_add_amount=502_763),
        _operating("2025Q3", thstrm_amount=13_442, thstrm_add_amount=37_516),
        _operating("2025Q4", thstrm_amount=41_469),
        _operating("2026Q3", thstrm_amount=14_000, thstrm_add_amount=40_301, frmtrm_add_amount=36_814),
    ]
    value = _value(rows, {**_REVENUE, **_OPERATING})
    assert (value["revenue"], value["operating"]) == (751_140.0, 44_254.0)


def _attributed(period: str, whole: int, owners: int, minority: int, comprehensive: int) -> list[dict]:
    """순이익과 총포괄손익의 귀속을 같은 이름의 행으로 적은 보고서(이글루)."""
    column = "thstrm_amount" if period.endswith("Q4") else "thstrm_add_amount"
    unnamed = "-표준계정코드 미사용-"
    return [
        _row(period, account="ifrs-full_ProfitLoss", name="당기순이익(손실)", **{column: whole}),
        _row(period, account=unnamed, name="지배기업소유지분", **{column: comprehensive}),
        _row(period, account=unnamed, name="비지배지분", **{column: minority + 300}),
        _row(period, account=unnamed, name="지배기업소유지분", **{column: owners}),
        _row(period, account=unnamed, name="비지배지분", **{column: minority}),
    ]


def test_ownersShareWithoutAccountCodesIsFoundByItsSum() -> None:
    """지배주주와 비지배지분의 합이 당기순이익인 행을 지배주주순이익으로 읽는다."""
    rows = [
        *_attributed("2025Q3", 1_634, 1_632, 2, 2_038),
        *_attributed("2025Q4", 3_629, -41, 3_670, 347),
        *_attributed("2026Q3", 9, 144, -135, 88),
    ]
    value = _value(rows, _OWNERS)
    assert (value["income"], value["owners"]) == (2_004.0, -1_529.0)


def test_periodsBeforeTheFirstConsolidationUseSeparateStatements() -> None:
    """올해 처음 연결재무제표를 제출한 회사는 그 전 기간의 별도재무제표로 12개월을 계산한다(휴메딕스, 억 원)."""
    profit = {"account": "ifrs-full_ProfitLoss", "name": "당기순이익"}
    rows = [
        _row("2025Q3", scope="재무제표", thstrm_amount=409, thstrm_add_amount=1_240),
        _row("2025Q4", scope="재무제표", thstrm_amount=1_700),
        _row("2026Q3", thstrm_amount=502, thstrm_add_amount=1_412, frmtrm_add_amount=1_240),
        _row("2026Q3", scope="재무제표", thstrm_amount=400, thstrm_add_amount=1_200),
        _row("2025Q3", scope="재무제표", thstrm_add_amount=440, **profit),
        _row("2025Q4", scope="재무제표", thstrm_amount=500, **profit),
        _row("2026Q3", thstrm_add_amount=175, **profit),
        _row("2026Q3", account="ifrs-full_ProfitLossAttributableToOwnersOfParent", name="지배", thstrm_add_amount=170),
    ]
    value = _value(rows, {**_REVENUE, **_OWNERS})
    assert (value["revenue"], value["income"], value["owners"]) == (1_872.0, 235.0, 230.0)


def test_companyAmountsMatchTheMarketWideCalculation() -> None:
    """한 회사의 원본 파일로 계산한 금액은 전 종목 계산과 같다."""
    frame = pl.DataFrame(_income(), infer_schema_length=None)
    filed = frame.drop("stockCode", "fs_nm").with_columns(pl.lit("CFS").alias("fs_div"))
    latest = {row["asOf"]: row["revenue"] for row in companyAmounts(filed).iter_rows(named=True)}
    assert latest["2026Q3"] == _value(_income(), _REVENUE)["revenue"]
    assert companyAmounts(pl.DataFrame()).is_empty()
