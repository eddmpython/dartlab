"""DART 재무제표 계정의 표준계정코드와 이름, 공시 행에서 계정을 찾는 식."""

from __future__ import annotations

import re

import polars as pl

# 같은 회계 개념의 snake_id / 표시명 변형을 한 곳에 통합.
# 신규 변형 발견 시 여기서만 추가 → scan/{efficiency,growth,profitability,valuation} 자동 반영.

REVENUE_IDS = {"Revenue", "revenue", "ifrs-full_Revenue", "dart_Revenue"}
REVENUE_NMS = {
    "매출",
    "매출액",
    "매출액(수익)",
    "수익(매출액)",
    "영업수익",
    "영업수익(매출액)",
    "Ⅰ.매출액",
    "I.영업수익",
}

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

NI_NONCONTROLLING_IDS = {"ifrs-full_ProfitLossAttributableToNoncontrollingInterests"}
EQ_NONCONTROLLING_IDS = {"ifrs-full_NoncontrollingInterests"}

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
    "활동으로부터의 순현금유입(유출)",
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

INCOME_DIVS = {"IS", "CIS"}
HEADLINE_ACCOUNTS = {
    "revenue": (REVENUE_IDS, REVENUE_NMS, INCOME_DIVS),
    "operatingIncome": (OP_IDS, OP_NMS, INCOME_DIVS),
    "netIncome": (NI_IDS, NI_NMS, INCOME_DIVS),
    "ownersNetIncome": (NI_OWNERS_IDS, NI_OWNERS_NMS, INCOME_DIVS),
    "operatingCashflow": (OCF_IDS, OCF_NMS, {"CF"}),
    "investingCashflow": (ICF_IDS, ICF_NMS, {"CF"}),
    "financingCashflow": (FINCF_IDS, FINCF_NMS, {"CF"}),
    "assets": (TA_IDS, TA_NMS, {"BS"}),
    "currentAssets": (CA_IDS, CA_NMS, {"BS"}),
    "liabilities": (LIABILITY_IDS, LIABILITY_NMS, {"BS"}),
    "currentLiabilities": (CL_IDS, CL_NMS, {"BS"}),
    "equity": (EQ_IDS, EQ_NMS, {"BS"}),
    "ownersEquity": (EQ_OWNERS_IDS, EQ_OWNERS_NMS, {"BS"}),
}
BASIS_ACCOUNTS = {
    "~revenue": (REVENUE_IDS, REVENUE_NMS, INCOME_DIVS),
    "~operatingIncome": (OP_IDS, OP_NMS, INCOME_DIVS),
    "~netIncome": (NI_IDS, NI_NMS, INCOME_DIVS),
}

_LEADING_NUMERAL = r"^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ]+|[IVX]+|\d+)\."


def nameMatches(names: set[str]) -> pl.Expr:
    """계정명이 목록에 있는지 판정하는 식. 공백과 앞의 번호는 비교하지 않는다("자 본 총 계", "Ⅵ.당기순이익(손실)").

    Args:
        names: 계정명.

    Returns:
        ``account_nm`` 열을 사용하는 논리식.

    Raises:
        없음.

    Example:
        >>> pl.DataFrame({"account_nm": ["자 본 총 계"]}).filter(nameMatches({"자본총계"})).height
        1
    """
    plain = pl.col("account_nm").str.replace_all(r"\s+", "").str.replace(_LEADING_NUMERAL, "")
    return plain.is_in({re.sub(_LEADING_NUMERAL, "", re.sub(r"\s+", "", name)) for name in names})


def accountMatches(ids: set[str] | tuple[str, ...], names: set[str]) -> pl.Expr:
    """공시 행의 표준계정코드나 계정명이 목록에 있는지 판정하는 식.

    Args:
        ids: 표준계정코드.
        names: 계정명. 공백과 앞의 번호가 달라도 일치한다.

    Returns:
        ``account_id`` 와 ``account_nm`` 열을 사용하는 논리식.

    Raises:
        없음.

    Example:
        >>> row = pl.DataFrame({"account_id": ["ifrs-full_Assets"], "account_nm": ["자산"]})
        >>> row.filter(accountMatches(TA_IDS, TA_NMS)).height
        1
    """
    return pl.col("account_id").is_in(ids) | nameMatches(names)


def amountExpr(amtCol: str) -> pl.Expr:
    """회계 숫자 문자열을 Polars 식 하나로 정규화한다.

    Args:
        amtCol: 금액 문자열 열.

    Returns:
        실수로 변환한 식. 숫자가 아니면 ``None`` 이다.

    Raises:
        없음.

    Example:
        >>> pl.DataFrame({"amount": ["△1,000"]}).select(amountExpr("amount")).item()
        -1000.0
    """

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


def attributionRow() -> pl.Expr:
    """지배주주와 비지배지분의 몫을 적은 행인지 판정하는 식. 총포괄손익, 계속영업과 중단영업의 몫은 제외한다.

    Args:
        없음.

    Returns:
        ``account_id`` 와 ``account_nm`` 열을 사용하는 논리식.

    Raises:
        없음.

    Example:
        >>> row = pl.DataFrame({"account_id": ["-표준계정코드 미사용-"], "account_nm": ["지배기업소유지분"]})
        >>> row.filter(attributionRow()).height
        1
    """
    name, code = pl.col("account_nm"), pl.col("account_id")
    standard = code.str.contains("^(ifrs|dart)").fill_null(False)
    return (
        name.str.contains("지배") & ~name.str.contains("포괄|계속|중단") & ~standard
        | code.is_in(NI_NONCONTROLLING_IDS | EQ_NONCONTROLLING_IDS)
    ).fill_null(False)
