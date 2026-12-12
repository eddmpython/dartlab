"""자본·수익성 블록 빌더의 표와 지표 계약.

calc 결과 dict 를 손으로 만들어 넣고, 블록 종류와 표의 행·열, 지표 문자열을 확인한다.
빈 입력은 빈 목록이다. 값의 계산은 analysis 엔진의 시험이 맡고, 여기서는 표시만 본다.
"""

from __future__ import annotations

import pytest

from dartlab.story.blocks import HeadingBlock, MetricBlock, TableBlock, TextBlock
from dartlab.story.builders.capital import (
    capitalTimelineBlock,
    coverageTrendBlock,
    debtTimelineBlock,
    dividendSustainabilityBlock,
    macroLiquidityBlock,
    treasuryStockStatusBlock,
)
from dartlab.story.builders.profitability import (
    breakevenEstimateBlock,
    financialKpiBlock,
    growthQualityBlock,
    totalShareholderReturnBlock,
)

pytestmark = pytest.mark.unit


def _metrics(blocks: list) -> dict[str, str]:
    out: dict[str, str] = {}
    for b in blocks:
        if isinstance(b, MetricBlock):
            out.update(dict(b.metrics))
    return out


def _table(blocks: list) -> TableBlock:
    tables = [b for b in blocks if isinstance(b, TableBlock)]
    assert tables, "표 블록이 없다"
    return tables[0]


@pytest.mark.parametrize("builder", [capitalTimelineBlock, debtTimelineBlock])
def testTimelineBlockBuildsOneTablePerPeriodGroup(builder) -> None:
    cols = ["2024-12", "2023-12"]
    rows = [
        {"": "자본총계", "2024-12": 3_000_000_000_000, "2023-12": 2_500_000_000_000},
        {"": "이익잉여금", "2024-12": 1_200_000_000_000, "2023-12": None},
    ]
    blocks = builder({"tables": [("연도별", rows, cols), ("분기별", [], [])]})

    assert isinstance(blocks[0], HeadingBlock)
    tables = [b for b in blocks if isinstance(b, TableBlock)]
    assert [t.label for t in tables] == ["연도별"]
    assert tables[0].df.columns[1:] == cols
    assert tables[0].df[""].to_list() == ["자본총계", "이익잉여금"]


@pytest.mark.parametrize("builder", [capitalTimelineBlock, debtTimelineBlock])
def testTimelineBlockWithoutRowsIsEmpty(builder) -> None:
    assert builder({}) == []
    assert builder({"tables": [("연도별", [], ["2024-12"])]}) == []


def testCoverageTrendFormatsTimesAndMarksMissingPeriod() -> None:
    data = {
        "history": [
            {"period": "2024", "interestCoverage": 2.46},
            {"period": "2023", "interestCoverage": 0.8},
        ]
    }
    table = _table(coverageTrendBlock(data))

    assert table.df[""].to_list() == ["이자보상배율"]
    assert table.df["2024"].to_list() == ["2.5배"]
    assert table.df["2023"].to_list() == ["0.8배"]
    assert coverageTrendBlock({"history": [{"period": "2024", "interestCoverage": None}]}) == []


def testTreasuryStockStatusRowsAndXbrlHelper() -> None:
    data = {
        "rows": [
            {"method": "직접취득", "acquired": 1_000_000, "disposed": None, "retired": 500_000, "endShares": 2_500_000},
        ],
        "source": "XBRL",
    }
    blocks = treasuryStockStatusBlock(data)

    assert "EDGAR XBRL" in blocks[0].helper
    row = _table(blocks).df.row(0, named=True)
    assert row == {"구분": "직접취득", "취득": "1,000,000", "소각": "500,000", "잔량": "2,500,000"}
    assert treasuryStockStatusBlock({"rows": []}) == []
    assert treasuryStockStatusBlock(None) == []


def testDividendSustainabilityAveragesAndVerdict() -> None:
    div = {"history": [{"payoutRatio": 30.0}, {"payoutRatio": 40.0}], "consecutiveYears": 12}
    sh = {"history": [{"returnToFcf": 50.0}, {"returnToFcf": 70.0}]}
    m = _metrics(dividendSustainabilityBlock(div, sh))

    assert m["5Y 평균 배당성향"] == "35.0%"
    assert m["5Y 평균 환원/FCF"] == "60% (지속 가능)"
    assert m["성향 변동성(σ)"] == "5.0%p"
    assert m["연속 배당"] == "12년"


def testDividendSustainabilityFlagsReturnAboveFcf() -> None:
    m = _metrics(dividendSustainabilityBlock(None, {"history": [{"returnToFcf": 130.0}]}))
    assert m == {"5Y 평균 환원/FCF": "130% (FCF 초과)"}
    assert dividendSustainabilityBlock(None, None) == []


def testMacroLiquidityLabelsRegimeAndIndexes() -> None:
    data = {"regime": "tight", "fci": -0.5, "nfci": {"value": 0.25}, "capexPressure": {"level": "높음"}}
    m = _metrics(macroLiquidityBlock(data))

    assert m == {"유동성 국면": "긴축", "FCI": "-0.50 (완화)", "NFCI": "+0.25", "설비투자 압력": "높음"}
    assert macroLiquidityBlock({"regime": ""}) == []


def testFinancialKpiWritesRoeBasisAndCreditCostPeriod() -> None:
    data = {
        "period": "2025Q3",
        "roePbr": {
            "roe": 9.84,
            "pbr": 0.52,
            "netIncomeTTM": 4_000_000_000_000,
            "ownersEquity": 40_000_000_000_000,
            "currentPrice": 52_000,
            "bps": 100_000,
        },
        "netInterest": {
            "latest": 2.1,
            "niiTTM": 8_000_000_000_000,
            "avgLoans": 380_000_000_000_000,
            "history": [{"period": "2025Q3", "nii": 2_000_000_000_000, "loans": 380_000_000_000_000, "ratio": 2.1}],
        },
        "creditCost": {"latest": 0.35, "basis": "annual", "period": "2024", "provision": 1_300_000_000_000},
    }
    blocks = financialKpiBlock(data)
    m = _metrics(blocks)
    text = " ".join(b.text for b in blocks if isinstance(b, TextBlock))

    assert m["ROE (최근 4분기)"] == "9.8%"
    assert m["PBR"] == "0.52배"
    assert m["대출채권 대비 순이자이익률"] == "2.10%"
    assert m["대손비용률"] == "0.35%"
    assert "지배주주 순이익" in text
    assert "2024 결산 연도 대손충당금전입액" in text
    assert [t.label for t in blocks if isinstance(t, TableBlock)] == ["분기별 순이자이익"]
    assert financialKpiBlock({"roePbr": {}}) == []


def testGrowthQualityShowsSignedCagrWithPeriodCount() -> None:
    m = _metrics(
        growthQualityBlock({"periods": 5, "revenueCagr": 7.04, "operatingProfitCagr": -3.0, "quality": "외형 성장"})
    )

    assert m == {"매출 CAGR (5Y)": "+7.0%", "영업이익 CAGR (5Y)": "-3.0%", "성장 품질": "외형 성장"}
    assert growthQualityBlock({"periods": 5}) == []


def testBreakevenEstimateTableRows() -> None:
    data = {
        "history": [
            {
                "period": "2024",
                "revenue": 1_000_000_000_000,
                "bepRevenue": 800_000_000_000,
                "marginOfSafety": 20.0,
                "variableCostRatio": 0.62,
            }
        ]
    }
    table = _table(breakevenEstimateBlock(data))

    assert table.df[""].to_list() == ["실제 매출", "BEP 매출", "안전마진(%)", "변동비율"]
    assert table.df["2024"].to_list()[2:] == ["20.0%", "0.62"]
    assert breakevenEstimateBlock({"history": []}) == []


def testTotalShareholderReturnAveragesReturnToFcf() -> None:
    data = {
        "history": [
            {
                "period": "2024",
                "dividendsPaid": 100_000_000_000,
                "treasuryStockPurchase": None,
                "totalReturn": 100_000_000_000,
                "returnToFcf": 40.0,
            },
            {
                "period": "2023",
                "dividendsPaid": 90_000_000_000,
                "treasuryStockPurchase": 50_000_000_000,
                "totalReturn": 140_000_000_000,
                "returnToFcf": 80.0,
            },
        ]
    }
    blocks = totalShareholderReturnBlock(data)

    assert _table(blocks).df["2024"].to_list()[1] == "-"
    assert _metrics(blocks) == {"5Y 평균 총환원/FCF": "60%"}
    assert totalShareholderReturnBlock(None) == []
