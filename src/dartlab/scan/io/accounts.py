"""scan finance account labels and extraction helpers."""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

# 같은 회계 개념의 snake_id / 표시명 변형을 한 곳에 통합.
# 신규 변형 발견 시 여기서만 추가 → scan/{efficiency,growth,profitability,valuation} 자동 반영.

REVENUE_IDS = {"Revenue", "revenue", "ifrs-full_Revenue", "dart_Revenue"}
REVENUE_NMS = {"매출액", "매출액(수익)", "수익(매출액)", "영업수익", "영업수익(매출액)", "Ⅰ.매출액", "I.영업수익"}

OP_IDS = {
    "ProfitLossFromOperatingActivities",
    "operatingIncome",
    "ifrs-full_ProfitLossFromOperatingActivities",
    "dart_OperatingIncomeLoss",
}
OP_NMS = {"영업이익", "영업이익(손실)"}

# 연결 전체와 지배주주 몫을 한 집합으로 두면 행 순서에 따라 다른 금액이 선택된다. 2026년 3분기 단면에서
# 1,460개 회사의 자본이 두 값을 가졌고, 한화는 연결 순이익 3.05조 원 중 지배주주 몫이 0.48조 원이다.
NI_IDS = {"ProfitLoss", "netIncome", "ifrs-full_ProfitLoss", "dart_ProfitLoss", "NetIncomeLoss"}
NI_NMS = {
    f"{prefix}{name}"
    for name in ("순이익", "순이익(손실)")
    for prefix in ("당기", "분기", "반기", "연결당기", "연결분기", "연결반기", "당기연결", "분기연결", "반기연결")
}

NI_OWNERS_IDS = {"ProfitLossAttributableToOwnersOfParent", "ifrs-full_ProfitLossAttributableToOwnersOfParent"}
NI_OWNERS_NMS = {"지배기업소유주지분순이익"}

TA_IDS = {"Assets", "totalAssets", "TotalAssets", "ifrs-full_Assets", "dart_Assets"}
TA_NMS = {"자산총계", "자산 총계"}

EQ_IDS = {"Equity", "equity", "ifrs-full_Equity"}
EQ_NMS = {"자본총계", "자본 총계"}

EQ_OWNERS_IDS = {"EquityAttributableToOwnersOfParent", "ifrs-full_EquityAttributableToOwnersOfParent"}
EQ_OWNERS_NMS = {"지배기업 소유주지분", "지배기업소유주지분"}

LIABILITY_IDS = {"Liabilities", "ifrs-full_Liabilities", "ifrs_Liabilities", "dart_Liabilities"}
LIABILITY_NMS = {"부채총계", "총부채", "부채 총계"}

OCF_IDS = {
    "CashFlowsFromUsedInOperatingActivities",
    "CashFlowsFromOperatingActivities",
    "cashFlowsFromUsedInOperatingActivities",
    "ifrs-full_CashFlowsFromUsedInOperatingActivities",
    "OperatingCashFlows",
    "CashFromOperations",
}
_CASH_FLOW_NAMES = (
    "활동현금흐름",
    "활동 현금흐름",
    "활동현금흐름합계",
    "활동순현금흐름",
    "활동으로인한현금흐름",
    "활동으로 인한 현금흐름",
    "활동으로 인한 순현금흐름",
    "활동으로 인한 순현금흐름액",
)
OCF_NMS = {f"영업{name}" for name in _CASH_FLOW_NAMES}

CA_IDS = {
    "CurrentAssets",
    "currentAssets",
    "ifrs-full_CurrentAssets",
    "dart_CurrentAssets",
}
CA_NMS = {"유동자산", "유동자산 합계", "I. 유동자산"}

CL_IDS = {
    "CurrentLiabilities",
    "currentLiabilities",
    "ifrs-full_CurrentLiabilities",
    "dart_CurrentLiabilities",
}
CL_NMS = {"유동부채", "유동부채 합계", "I. 유동부채"}

INV_IDS = {"Inventories", "inventories", "ifrs-full_Inventories", "ifrs-full_InventoriesTotal", "dart_Inventories"}
INV_NMS = {"재고자산"}

ICF_IDS = {
    "CashFlowsFromUsedInInvestingActivities",
    "CashFlowsFromInvestingActivities",
    "cashFlowsFromUsedInInvestingActivities",
    "ifrs-full_CashFlowsFromUsedInInvestingActivities",
    "InvestingCashFlows",
    "CashFromInvesting",
}
ICF_NMS = {f"투자{name}" for name in _CASH_FLOW_NAMES}

FINCF_IDS = {
    "CashFlowsFromUsedInFinancingActivities",
    "CashFlowsFromFinancingActivities",
    "cashFlowsFromUsedInFinancingActivities",
    "ifrs-full_CashFlowsFromUsedInFinancingActivities",
    "FinancingCashFlows",
    "CashFromFinancing",
}
FINCF_NMS = {f"재무{name}" for name in _CASH_FLOW_NAMES}

# 세부 항목과 합계를 함께 공시한 회사가 있어 앞에 적은 코드부터 선택한다.
AR_IDS = (
    "dart_ShortTermTradeReceivable",
    "ShortTermTradeReceivables",
    "ifrs-full_CurrentTradeReceivables",
    "ifrs-full_TradeAndOtherCurrentReceivables",
    "TradeAndOtherCurrentReceivables",
    "ifrs-full_TradeAndOtherReceivables",
)
AR_NMS = {
    "매출채권",
    "유동매출채권",
    "유동매출채권 등",
    "매출채권및기타채권",
    "매출채권 및 기타채권",
    "매출채권및계약자산",
    "매출채권 및 계약자산",
    "매출채권및상각후원가측정금융자산",
    "매출채권및상각후원가측정 금융자산",
    "매출채권 및 상각후원가측정금융자산",
}

PPE_IDS = {"PropertyPlantAndEquipment", "ifrs-full_PropertyPlantAndEquipment"}
PPE_NMS = {"유형자산"}

COGS_IDS = {"CostOfSales", "ifrs-full_CostOfSales", "dart_CostOfGoodsAndServicesSold"}
COGS_NMS = {"매출원가"}

AP_IDS = (
    "dart_ShortTermTradePayables",
    "ifrs-full_TradeAndOtherCurrentPayablesToTradeSuppliers",
    "ifrs-full_TradeAndOtherPayablesToTradeSuppliers",
    "ifrs-full_TradeAndOtherCurrentPayables",
    "TradeAndOtherCurrentPayables",
    "ifrs-full_TradeAndOtherPayables",
)
AP_NMS = {
    "매입채무",
    "유동매입채무",
    "단기매입채무",
    "매입채무및기타채무",
    "매입채무 및 기타채무",
    "매입채무및 기타채무",
    "매입채무및기타부채",
}

INTEREST_IDS = {
    "InterestExpense",
    "interestExpense",
    "ifrs-full_InterestExpense",
    "dart_InterestExpenseFinanceExpense",
}
INTEREST_NMS = {"이자비용", "이자비용(수익)"}
FINANCE_COST_IDS = {"FinanceCosts", "financeCosts", "ifrs-full_FinanceCosts"}
FINANCE_COST_NMS = {"금융비용", "금융원가"}

# 스캔이 계산에 사용하는 모든 계정이다. 브라우저용 경량 재무 파일은 이 계정을 모두 포함한다.
SCAN_ACCOUNT_KEYS = frozenset().union(
    REVENUE_IDS,
    REVENUE_NMS,
    OP_IDS,
    OP_NMS,
    NI_IDS,
    NI_NMS,
    NI_OWNERS_IDS,
    NI_OWNERS_NMS,
    TA_IDS,
    TA_NMS,
    EQ_IDS,
    EQ_NMS,
    EQ_OWNERS_IDS,
    EQ_OWNERS_NMS,
    LIABILITY_IDS,
    LIABILITY_NMS,
    OCF_IDS,
    OCF_NMS,
    CA_IDS,
    CA_NMS,
    CL_IDS,
    CL_NMS,
    INV_IDS,
    INV_NMS,
    ICF_IDS,
    ICF_NMS,
    FINCF_IDS,
    FINCF_NMS,
    AR_IDS,
    AR_NMS,
    PPE_IDS,
    PPE_NMS,
    COGS_IDS,
    COGS_NMS,
    AP_IDS,
    AP_NMS,
    INTEREST_IDS,
    INTEREST_NMS,
    FINANCE_COST_IDS,
    FINANCE_COST_NMS,
)

# 손익과 현금흐름은 기간 금액이고 재무상태표는 기말 잔액이다.
_FLOW_DIVS = frozenset({"IS", "CIS", "CF"})
_ANNUAL_REPORT = "11011"
_FIRST_QUARTER_REPORT = "11013"
_QUARTER_INDEX = {"1분기": 0, "2분기": 1, "3분기": 2, "4분기": 3}

# 이름 → (표준계정코드, 계정명, 재무제표 구분). 표준계정코드를 tuple 로 지정하면 앞의 코드부터 선택한다.
AccountSpecs = Mapping[str, tuple[set[str] | tuple[str, ...], set[str], set[str]]]
_ACCOUNT_COLUMNS = frozenset({"stockCode", "bsns_year", "sj_div", "fs_nm", "account_id", "account_nm", "thstrm_amount"})


def amountExpr(amtCol: str) -> pl.Expr:
    """회계 숫자 문자열을 Polars 식 하나로 정규화한다."""

    raw = pl.col(amtCol).cast(pl.Utf8).str.strip_chars()
    negative = raw.str.contains(r"^[△▲]") | (raw.str.starts_with("(") & raw.str.ends_with(")"))
    numeric = (
        raw.str.replace(r"^[△▲]", "")
        .str.strip_chars("() ")
        .str.replace_all(",", "")
        .str.replace_all("%", "")
        .str.strip_chars()
        .cast(pl.Float64, strict=False)
    )
    return pl.when(negative).then(-numeric.abs()).otherwise(numeric)


def _periodAmounts(rows: pl.DataFrame) -> pl.DataFrame:
    """공시 행마다 달력 분기, 사업보고서 여부, 연초 누적 금액, 석 달 금액과 각각의 전년 동기 금액을 추가한다.

    DART 분기·반기보고서의 손익 ``thstrm_amount`` 는 석 달 금액이고 누적은 ``thstrm_add_amount`` 다.
    현금흐름표는 ``thstrm_amount`` 가 누적이고, 사업보고서는 모든 표가 연간 금액이다. 전년 동기 금액의 열도 같은
    이유로 표마다 다르다. 석 달 칸에도 누적을 적은 반기·3분기 손익(바이오비쥬 2026년 3분기 매출 313억 원)은 석 달
    금액을 비우고 직전 분기 누적과의 차이로 계산한다.
    """
    columns = set(rows.columns)

    def _amount(name: str) -> pl.Expr:
        return amountExpr(name) if name in columns else pl.lit(None, dtype=pl.Float64)

    quarter = (
        pl.col("reprt_nm").cast(pl.Utf8).replace_strict(_QUARTER_INDEX, default=None, return_dtype=pl.Int32)
        if "reprt_nm" in columns
        else pl.lit(3, dtype=pl.Int32)
    )
    report = pl.col("reprt_code") if "reprt_code" in columns else pl.lit(None, dtype=pl.Utf8)
    isAnnual = pl.coalesce(report == _ANNUAL_REPORT, quarter == 3)
    isFirst = pl.coalesce(report == _FIRST_QUARTER_REPORT, quarter == 0)
    isIncome = pl.col("sj_div").is_in(["IS", "CIS"])
    isCash = pl.col("sj_div") == "CF"
    current = _amount("thstrm_amount")

    def _threeMonths(amount: str, total: str) -> pl.Expr:
        separate = isFirst | (isIncome & _amount(amount).ne_missing(_amount(total)))
        return pl.when(~isAnnual & (isIncome | isCash) & separate).then(_amount(amount))

    return rows.with_columns(
        (pl.col("bsns_year").cast(pl.Int32, strict=False) * 4 + quarter).alias("_period"),
        isAnnual.alias("_annual"),
        pl.when(~isIncome | isAnnual)
        .then(current)
        .when(isFirst)
        .then(pl.coalesce(_amount("thstrm_add_amount"), current))
        .otherwise(_amount("thstrm_add_amount"))
        .alias("_cumulative"),
        _threeMonths("thstrm_amount", "thstrm_add_amount").alias("_quarter"),
        pl.when(isAnnual)
        .then(_amount("frmtrm_amount"))
        .when(isIncome)
        .then(_amount("frmtrm_add_amount"))
        .when(isCash)
        .then(_amount("frmtrm_q_amount"))
        .alias("_cumulativeCompared"),
        _threeMonths("frmtrm_q_amount", "frmtrm_add_amount").alias("_quarterCompared"),
    ).filter(pl.col("_period").is_not_null())


def _reportScope(amounts: pl.DataFrame) -> pl.DataFrame:
    """회사마다 가장 최근 보고서의 연결·별도 구분과 통화에 속한 행만 남기고 ``_latest`` 와 ``currency`` 를 추가한다.

    구분을 회사마다 정하므로 별도만 공시하는 회사가 다른 회사 때문에 제외되지 않고, 과거에만 연결을 공시한 회사가 옛 연결
    재무제표에 고정되지 않는다. 표시 통화를 변경한 회사(두산밥캣 2023년)는 현재 통화의 보고서만 비교한다.
    """
    consolidated = pl.col("fs_nm").str.contains("연결")
    currency = pl.col("currency").fill_null("KRW") if "currency" in amounts.columns else pl.lit("KRW")
    amounts = amounts.with_columns(currency.alias("currency"), consolidated.alias("_consolidated"))
    scope = (
        amounts.with_columns(pl.col("_period").max().over("stockCode").alias("_latest"))
        .filter(pl.col("_period") == pl.col("_latest"))
        .sort("_consolidated", descending=True, maintain_order=True)
        .group_by("stockCode", maintain_order=True)
        .agg(pl.col("_latest", "_consolidated", "currency").first())
    )
    return amounts.join(scope, on=["stockCode", "_consolidated", "currency"])


def _dropMisfiledReports(amounts: pl.DataFrame) -> pl.DataFrame:
    """금액의 단위나 부호를 잘못 제출한 보고서를 제외한다.

    총자산이 직전, 직후 보고서 모두와 500배 이상 차이 나는 보고서는 천원이나 백만원 금액을 원 단위로 제출한 것이다(2021년
    이후 11개). 첫 보고서는 다음 보고서보다 클 때만 제외하고, 마지막 보고서는 비교할 다음 보고서가 없어 제외하지 않는다.
    금액의 크기로 판단하지 않으므로 실적이 급증한 회사의 보고서는 그대로 사용한다. 누적 매출이 음수인 보고서는 매출 행만
    제외한다(참좋은여행 2026년 3분기 매출 -590억 원).
    """
    revenue = pl.col("account_id").is_in(REVENUE_IDS) | pl.col("account_nm").is_in(REVENUE_NMS)
    amounts = amounts.filter(~(revenue & (pl.col("_cumulative") < 0)).fill_null(False))
    assets = (
        amounts.filter(
            (pl.col("sj_div") == "BS") & (pl.col("account_id").is_in(TA_IDS) | pl.col("account_nm").is_in(TA_NMS))
        )
        .group_by("stockCode", "_period")
        .agg(pl.col("_cumulative").first().alias("assets"))
        .filter(pl.col("assets") > 0)
        .sort("stockCode", "_period")
        .with_columns(
            (pl.col("assets") / pl.col("assets").shift(1).over("stockCode")).alias("before"),
            (pl.col("assets") / pl.col("assets").shift(-1).over("stockCode")).alias("after"),
        )
    )
    tooLarge = (pl.col("before").fill_null(500) >= 500) & (pl.col("after") >= 500)
    tooSmall = (pl.col("before") <= 1 / 500) & (pl.col("after") <= 1 / 500)
    return amounts.join(assets.filter(tooLarge | tooSmall), on=["stockCode", "_period"], how="anti")


def _accountAmount(accountSpecs: AccountSpecs, name: str, column: str) -> pl.Expr:
    """한 보고서의 행 묶음에서 계정 금액 하나를 선택한다.

    표준계정코드가 있는 행을 먼저 사용한다. 같은 이름의 행이 주당이익이나 소계인 회사가 있다.
    """
    ids, names, divisions = accountSpecs[name]
    amount = pl.col(column)
    usable = pl.col("sj_div").is_in(divisions) & amount.is_not_null()
    codes = [[code] for code in ids] if isinstance(ids, tuple) else [ids]
    return pl.coalesce(
        *[amount.filter(usable & pl.col("account_id").is_in(group)).first() for group in codes],
        amount.filter(usable & pl.col("account_nm").is_in(names)).first(),
    )


def _restated(filed: str, later: str) -> pl.Expr:
    """두 보고서가 같은 기간에 공시한 금액이 1%보다 크게 다른지. 한쪽이 없으면 ``None`` 이다."""
    return (pl.col(filed) - pl.col(later)).abs() > pl.max_horizontal(pl.col(filed).abs(), pl.col(later).abs()) * 0.01


def _comparableCumulative(table: pl.DataFrame, flows: list[str]) -> pl.DataFrame:
    """분기마다 그 사업연도의 사업보고서 금액에서 뺄 수 있는 누적(``<이름>Cumulative``)을 추가한다.

    사업을 분할하거나 매각하면 사업보고서부터 그 사업을 제외하므로 분기보고서의 누적과 기준이 다르다. 삼성바이오로직스는 2025년
    3분기 누적 매출 4.25조 원을 2026년 보고서에서 3.27조 원으로 재작성했다. 원래 누적을 빼면 2025년 4분기가 0.31조 원이 된다.
    다음 해 1분기 보고서부터 전년 금액이 달라졌으면, 두 누적 가운데 남은 분기가 앞선 분기 평균에 더 가까워지는 쪽을 고른다.
    1분기 금액이 그대로면 사업보고서도 원래 기준이므로, 부호나 단위를 잘못 제출해 차이가 네 배 넘게 줄 때만 재작성 금액을 쓴다.
    """
    annual = table.filter("_annual").select(
        "stockCode", "_period", *[pl.coalesce(name, f"{name}Later").alias(f"{name}Annual") for name in flows]
    )
    first = table.select(
        "stockCode", pl.col("_period") + 3, *[_restated(name, f"{name}Later").alias(f"{name}Changed") for name in flows]
    )
    annual = annual.join(first, on=["stockCode", "_period"], how="left")
    quarters = pl.concat(
        annual.with_columns(pl.col("_period") - back, pl.lit(4 - back).alias("_elapsed")) for back in (1, 2, 3)
    )

    def _choose(name: str) -> pl.Expr:
        filed, later, elapsed = pl.col(name), pl.col(f"{name}Later"), pl.col("_elapsed")

        def _gap(cumulative: pl.Expr) -> pl.Expr:
            return ((pl.col(f"{name}Annual") - cumulative) / (4 - elapsed) - cumulative / elapsed).abs()

        margin = pl.when(pl.col(f"{name}Changed").fill_null(True)).then(1).otherwise(4)
        fits = _gap(later) < _gap(filed) / margin
        return pl.when(fits).then(later).otherwise(pl.coalesce(filed, later)).alias(f"{name}Cumulative")

    extra = [column for column in quarters.columns if column not in ("stockCode", "_period")]
    return table.join(quarters, on=["stockCode", "_period"], how="left").with_columns(map(_choose, flows)).drop(extra)


def _periodTable(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사와 분기마다 한 행으로 계정 금액을 정리한다.

    보고서가 수집되지 않은 기간은 다음 해 보고서에 함께 공시된 전년 금액을 사용한다. 두 금액은 약 96% 일치하고 나머지는 재작성
    금액이다.

    - ``<이름>``: 흐름 계정은 보고서의 연초 누적이나 연간 금액, 잔액 계정은 기말 금액.
    - ``<이름>Later``: 다음 해 보고서에 공시된 이 기간의 금액.
    - ``<이름>Cumulative``: 사업보고서에서 뺄 누적. :func:`_comparableCumulative` 를 따른다.
    - ``<이름>Quarter``: 석 달 금액. 다음 해에 재작성했으면 재작성한 금액이므로, 다음 해 같은 분기와 기준이 같다.
    - ``<이름>QuarterYearAgo``: 전년 같은 분기의 석 달 금액. 기준이 같은 금액이 공시되지 않았으면 ``None`` 이다.
    """
    if not accountSpecs:
        raise ValueError("accountSpecs는 비어 있을 수 없습니다")
    for name, (_ids, _names, divisions) in accountSpecs.items():
        if not divisions or (divisions & _FLOW_DIVS and divisions - _FLOW_DIVS):
            raise ValueError(f"{name}: 흐름과 잔액 중 한쪽의 sj_div만 지정해야 합니다: {divisions}")
    missing = sorted(_ACCOUNT_COLUMNS - set(rows.columns))
    if missing:
        raise ValueError(f"계정 금액 계산에 필요한 컬럼이 없습니다: {', '.join(missing)}")

    amounts = _dropMisfiledReports(_reportScope(_periodAmounts(rows)))
    names = list(accountSpecs)
    flows = [name for name in names if accountSpecs[name][2] & _FLOW_DIVS]
    sources = {name: (name, "_cumulative") for name in names} | {f"{n}Quarter": (n, "_quarter") for n in flows}
    reported = amounts.group_by("stockCode", "_period", maintain_order=True).agg(
        pl.col("_annual").any(),
        *[_accountAmount(accountSpecs, name, source).alias(c) for c, (name, source) in sources.items()],
        *[
            _accountAmount(accountSpecs, name, f"{source}Compared").alias(f"{c}Later")
            for c, (name, source) in sources.items()
        ],
    )
    laterNames = [f"{c}Later" for c in sources]
    later = reported.select(
        "stockCode", pl.col("_period") - 4, pl.col("_annual").alias("_annualLater"), *laterNames
    ).filter(pl.any_horizontal(pl.col(laterNames).is_not_null()))
    table = (
        reported.drop(laterNames)
        .join(later, on=["stockCode", "_period"], how="full", coalesce=True)
        .with_columns(pl.coalesce("_annual", "_annualLater").alias("_annual"))
        .drop("_annualLater")
        .join(amounts.select("stockCode", "currency", "_latest").unique(), on="stockCode")
    )
    stocks = [name for name in names if name not in flows]
    table = _comparableCumulative(table, flows).with_columns(
        *[pl.coalesce(f"{name}Later", name).alias(name) for name in stocks],
        *[pl.coalesce(name, f"{name}Later").alias(name) for name in flows],
    )

    def _beside(offset: int, columns: list[str], tag: str) -> pl.DataFrame:
        """같은 회사의 ``offset`` 분기 전 금액을 각 행에 추가한다."""
        moved = table.select("stockCode", pl.col("_period") + offset, *[pl.col(c).alias(f"{c}{tag}") for c in columns])
        return table.join(moved, on=["stockCode", "_period"], how="left")

    # 직전 분기의 누적을 뺀다. 사업보고서 다음 분기는 연초이므로 빼지 않는다.
    cumulative = [f"{name}{kind}" for name in flows for kind in ("", "Later", "Cumulative")]
    table = _beside(1, ["_annual", *cumulative], "Previous").with_columns(
        pl.when("_annual")
        .then(pl.col(name) - pl.col(f"{name}CumulativePrevious"))
        .otherwise(
            pl.coalesce(
                f"{name}QuarterLater",
                pl.when(~pl.col("_annualPrevious")).then(pl.col(f"{name}Later") - pl.col(f"{name}LaterPrevious")),
                f"{name}Quarter",
                pl.when(~pl.col("_annualPrevious")).then(pl.col(name) - pl.col(f"{name}Previous")),
            )
        )
        .alias(f"{name}Quarter")
        for name in flows
    )
    # 사업보고서에서 전년 연간 금액을 재작성했으면 같은 기준의 전년 4분기 금액이 공시되지 않는다.
    table = _beside(4, [f"{name}{kind}" for name in flows for kind in ("", "Later", "Quarter")], "YearAgo")
    return table.with_columns(
        pl.when(~(pl.col("_annual") & _restated(f"{name}YearAgo", f"{name}LaterYearAgo")).fill_null(False))
        .then(f"{name}QuarterYearAgo")
        .alias(f"{name}QuarterYearAgo")
        for name in flows
    ).sort("stockCode", "_period")


def _quarterLabel() -> pl.Expr:
    """``_period`` 정수를 ``"2026Q3"`` 형식으로 변환한다."""
    return pl.format("{}Q{}", pl.col("_period") // 4, pl.col("_period") % 4 + 1)


def latestAccountValues(
    rows: pl.DataFrame,
    accountSpecs: AccountSpecs,
    *,
    yearsBack: int = 0,
    window: str = "year",
) -> pl.DataFrame:
    """회사마다 최신 보고서 기준의 계정값을 한 행으로 만든다. 흐름은 최근 12개월, 잔액은 최신 기말이다.

    최근 12개월은 ``당해 누적 + 직전 사업보고서 연간 - 전년 동기 누적`` 이다. 세 금액 중 하나라도 없으면 ``None`` 이다.
    한 분기 금액이나 누적 금액으로 대체하지 않는다.

    Args:
        rows: 재무제표 행. ``stockCode``, ``bsns_year``, ``sj_div``, ``fs_nm``, ``account_id``, ``account_nm``,
            ``thstrm_amount`` 가 필요하다. 기간 열이 없으면 모두 사업보고서로 계산한다.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``. ``sj_divs`` 는 흐름 표나 재무상태표 중
            한쪽만 담는다.
        yearsBack: 최신 보고서에서 몇 년 전 같은 분기를 기준으로 계산할지.
        window: ``"year"`` 는 최근 12개월, ``"quarter"`` 는 그 분기 석 달 금액, ``"quarterYearAgo"`` 는 그 보고서에 함께
            공시된 전년 같은 분기의 석 달 금액이다.

    Returns:
        ``stockCode``, ``currency`` (공시 통화), ``asOf`` (예: ``"2026Q3"``) 와 ``accountSpecs`` 이름의 금액 열.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.

    Example:
        >>> latestAccountValues(rows, {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})})  # doctest: +SKIP
    """
    suffix = {"year": "", "quarter": "Quarter", "quarterYearAgo": "QuarterYearAgo"}.get(window)
    if suffix is None:
        raise ValueError(f"window는 'year', 'quarter', 'quarterYearAgo' 중 하나여야 합니다: {window!r}")
    table = _periodTable(rows, accountSpecs)
    flows = [name for name, spec in accountSpecs.items() if spec[2] & _FLOW_DIVS]
    target = table.filter(pl.col("_period") == pl.col("_latest") - 4 * yearsBack)
    if suffix:
        return target.select(
            "stockCode",
            "currency",
            _quarterLabel().alias("asOf"),
            *[pl.col(f"{name}{suffix}" if name in flows else name).alias(name) for name in accountSpecs],
        )
    yearAgo = table.filter(~pl.col("_annual")).select(
        "stockCode", pl.col("_period") + 4, *[pl.col(f"{name}Cumulative").alias(f"{name}Subtracted") for name in flows]
    )
    lastAnnual = (
        target.select("stockCode", "_period")
        .join(
            table.filter(pl.col("_annual")).select(
                "stockCode",
                pl.col("_period").alias("_annualPeriod"),
                *[pl.col(name).alias(f"{name}Annual") for name in flows],
            ),
            on="stockCode",
        )
        .filter(pl.col("_annualPeriod").is_between(pl.col("_period") - 3, pl.col("_period") - 1))
        .sort("_annualPeriod")
        .unique(subset="stockCode", keep="last", maintain_order=True)
        .drop("_period", "_annualPeriod")
    )

    def _rolling(name: str) -> pl.Expr:
        total = pl.col(name) + pl.col(f"{name}Annual") - pl.col(f"{name}Subtracted")
        if accountSpecs[name][0] == REVENUE_IDS:
            # 사업보고서만 기준을 바꾸고 이후 보고서를 재작성하지 않은 회사는 매출이 음수가 된다(아이톡시).
            total = pl.when(total >= 0).then(total)
        return pl.when("_annual").then(pl.coalesce(f"{name}Later", name)).otherwise(total).alias(name)

    return (
        target.join(yearAgo, on=["stockCode", "_period"], how="left")
        .join(lastAnnual, on="stockCode", how="left")
        .select(
            "stockCode",
            "currency",
            _quarterLabel().alias("asOf"),
            *[_rolling(name) if name in flows else pl.col(name) for name in accountSpecs],
        )
        .sort("stockCode")
    )


def annualAccountValues(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사마다 사업보고서의 연간 금액과 기말 잔액을 연도별 한 행으로 만든다.

    Args:
        rows: :func:`latestAccountValues` 와 같은 재무제표 행.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``.

    Returns:
        ``stockCode``, ``currency`` (공시 통화), ``year`` (보고 기간이 끝난 해, 정수. 2026년 3월에
        끝나는 사업연도는 2026)와 ``accountSpecs`` 이름의 금액 열.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.
    """
    reports = rows
    if "reprt_code" in rows.columns:
        reports = rows.filter(pl.col("reprt_code") == _ANNUAL_REPORT)
    elif "reprt_nm" in rows.columns:
        reports = rows.filter(pl.col("reprt_nm") == "4분기")
    return _periodTable(reports, accountSpecs).select(
        "stockCode",
        "currency",
        (pl.col("_period") // 4).alias("year"),
        *[pl.coalesce(f"{name}Later", name).alias(name) for name in accountSpecs],
    )


def quarterAccountValues(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사와 분기마다 석 달 금액과 분기말 잔액을 한 행으로 만든다.

    Args:
        rows: :func:`latestAccountValues` 와 같은 재무제표 행.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``.

    Returns:
        ``stockCode``, ``currency`` (공시 통화), ``asOf`` (예: ``"2026Q3"``) 와 ``accountSpecs`` 이름의 금액 열.
        사업보고서가 있는 분기의 석 달 금액은 연간에서 직전 누적을 차감한 금액이다.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.
    """
    flows = {name for name, spec in accountSpecs.items() if spec[2] & _FLOW_DIVS}
    return _periodTable(rows, accountSpecs).select(
        "stockCode",
        "currency",
        _quarterLabel().alias("asOf"),
        *[pl.col(f"{name}Quarter" if name in flows else name).alias(name) for name in accountSpecs],
    )


def coveredPeriods(filed: pl.Series, limit: int) -> list:
    """회사마다 공시한 기간을 모은 열에서, 가장 많이 공시된 기간의 절반 이상을 확보한 최근 ``limit`` 개를 선택한다.

    결산월이 다른 몇 개 회사만 공시한 해나 분기를 시장 전체의 마지막 기간으로 표시하지 않는다.

    Args:
        filed: 회사와 기간마다 한 행인 표의 기간 열.
        limit: 반환할 기간 수.

    Returns:
        오래된 기간부터 정렬한 목록.
    """
    counts = filed.value_counts()
    if counts.is_empty():
        return []
    enough = counts.filter(pl.col("count") >= pl.col("count").max() * 0.5)
    return sorted(enough[filed.name].to_list())[-limit:]
