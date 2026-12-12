"""지배구조·스토리 블록 빌더의 표시 계약.

calc 결과 dict 를 손으로 만들어 넣고, 블록 종류와 표의 행·열, 지표 문자열을 확인한다. 경고 블록은
FlagBlock(flags 목록, kind=...) 순서로 만들어야 머리 상자에 글자 하나씩 끊겨 표시되지 않으므로,
경고 문장이 목록의 한 항목으로 들어가는지 함께 본다. 빈 입력은 빈 목록이다.
"""

from __future__ import annotations

import pytest

from dartlab.story.blocks import FlagBlock, HeadingBlock, MetricBlock, TableBlock, TextBlock
from dartlab.story.builders.governance import creditAuditBlock, executivePayDivergenceBlock
from dartlab.story.builders.story import (
    criticalAssumptionsBlock,
    cyclicalActionPlanBlock,
    damodaran3testBlock,
    gradeUpgradePathBlock,
    improvementLeversBlock,
    sectorKpiBlock,
    sectorMetricsBlock,
    sectorOutlookBlock,
    storyPrecedentsBlock,
    thesisReportBlocks,
)

pytestmark = pytest.mark.unit


def _metrics(blocks: list) -> dict[str, str]:
    out: dict[str, str] = {}
    for b in blocks:
        if isinstance(b, MetricBlock):
            out.update(dict(b.metrics))
    return out


def _tables(blocks: list) -> list[TableBlock]:
    return [b for b in blocks if isinstance(b, TableBlock)]


def _texts(blocks: list) -> list[str]:
    return [b.text for b in blocks if isinstance(b, TextBlock)]


def _flags(blocks: list) -> list[FlagBlock]:
    return [b for b in blocks if isinstance(b, FlagBlock)]


@pytest.mark.parametrize(
    "builder",
    [
        executivePayDivergenceBlock,
        creditAuditBlock,
        criticalAssumptionsBlock,
        sectorKpiBlock,
        improvementLeversBlock,
        gradeUpgradePathBlock,
        cyclicalActionPlanBlock,
        storyPrecedentsBlock,
        sectorMetricsBlock,
    ],
)
def testEmptyInputGivesNoBlocks(builder) -> None:
    assert builder(None) == []
    assert builder({}) == []


def testExecutivePayDivergenceShowsCagrAndVerdict() -> None:
    blocks = executivePayDivergenceBlock(
        {"cagr": {"execPay": 12.0, "revenue": 4.0, "netIncome": -2.5}, "divergence": 8.0}
    )

    assert isinstance(blocks[0], HeadingBlock)
    m = _metrics(blocks)
    assert m["임원보수 5Y CAGR"] == "+12.0%"
    assert m["순이익 5Y CAGR"] == "-2.5%"
    assert m["괴리 (보수 - 매출)"].startswith("+8.0%p (주의")
    assert executivePayDivergenceBlock({"cagr": {}, "divergence": None}) == []


def testCreditAuditTableMarksUncomparableNotch() -> None:
    data = {
        "dcrGrade": "AA-",
        "externalGrades": {"한국기업평가": "AA", "NICE신용평가": "A+"},
        "notchDifferences": {"한국기업평가": -1, "NICE신용평가": 99},
        "avgNotchDiff": -1.0,
        "agreements": ["부채비율 안정"],
        "disagreements": [],
    }
    blocks = creditAuditBlock(data)

    assert "AA-" in blocks[0].helper
    table = _tables(blocks)[0]
    assert table.df["notch 차이"].to_list() == ["-1", "비교불가"]
    assert _texts(blocks) == ["**동의 근거**:\n- 부채비율 안정"]
    assert creditAuditBlock({**data, "externalGrades": {}}) == []


def testCriticalAssumptionsListsEachAssumption() -> None:
    blocks = criticalAssumptionsBlock({"criticalAssumptions": ["매출 성장 5%", "환율 1,300원"]})

    assert _texts(blocks) == ["- 매출 성장 5%\n- 환율 1,300원"]


def testSectorKpiBuildsHistoryTableMetricsAndNote() -> None:
    kpis = {
        "capexCycle": {
            "phase": "확장",
            "latest": 32.5,
            "history": [{"period": "2023", "capex": 10}, {"period": "2024", "capex": None}],
            "note": "CAPEX/매출 기준",
        },
        "empty": None,
    }
    blocks = sectorKpiBlock({"sector": "semiconductor", "kpis": kpis})

    assert blocks[0].title == "업종 특수 KPI (반도체)"
    table = _tables(blocks)[0]
    assert table.label == "capexCycle"
    assert table.df.row(0) == ("capex", "10", "-")
    m = _metrics(blocks)
    assert m["phase"] == "확장"
    assert m["latest"] == "32.5"
    assert "_CAPEX/매출 기준_" in _texts(blocks)


def testImprovementLeversTableShowsImpactColumns() -> None:
    data = {
        "baseCase": {"opm": 5.0},
        "levers": [
            {
                "name": "원가 절감",
                "difficulty": "중",
                "timeframe": "1년",
                "impact": {"opm": 7.5, "fcf_change_pct": 20.0},
            },
            {"name": "가격 인상", "impact": {"roe": 11.2, "interestCoverage": 4.25}},
        ],
    }
    blocks = improvementLeversBlock(data)

    assert any("원가 절감" in t for t in _texts(blocks))
    df = _tables(blocks)[0].df
    assert df["레버"].to_list() == ["원가 절감", "가격 인상"]
    assert df["OPM"].to_list() == ["7.5%", None]
    assert df["FCF 변화"].to_list() == ["+20%", None]
    assert df["이자보상"].to_list() == [None, "4.2x"]


def testGradeUpgradePathShowsGradesAndSteps() -> None:
    data = {
        "currentGrade": "BBB+",
        "targetGrade": "A-",
        "weakestAxis": "레버리지",
        "improvements": [
            {
                "axis": "레버리지",
                "metric": "부채비율",
                "current": 180.0,
                "target": 150.0,
                "change": "부채비율 30%p 감소",
            }
        ],
    }
    blocks = gradeUpgradePathBlock(data)

    assert _metrics(blocks) == {"현재 등급": "BBB+", "목표 등급": "A-", "가장 약한 축": "레버리지"}
    assert _tables(blocks)[0].df.row(0) == ("레버리지", "부채비율", "180.0", "150.0", "부채비율 30%p 감소")


def testCyclicalActionPlanShowsPhaseActionsAndPrecedent() -> None:
    data = {
        "phaseLabel": "하강 초입",
        "actions": [{"priority": 1, "action": "재고 축소", "reason": "수요 둔화", "urgency": "critical"}],
        "historicalPrecedent": "2019년 메모리 하강",
    }
    blocks = cyclicalActionPlanBlock(data)

    assert _metrics(blocks) == {"사이클 국면": "하강 초입"}
    assert _tables(blocks)[0].df["행동"].to_list() == ["재고 축소"]
    assert "**역사적 선례**: 2019년 메모리 하강" in _texts(blocks)


def testDamodaranTestWarnsWithOneSentenceFlag(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.story.validators import validators

    result = validators.DamodaranResult(
        historyTest=validators.TestResult("History", True, "5년 매출 성장"),
        experienceTest=validators.TestResult("Experience", False, "선례 부족"),
        passCount=1,
    )
    monkeypatch.setattr(validators, "damodaranTest", lambda _company: result)

    blocks = damodaran3testBlock(object())

    assert _metrics(blocks) == {"통과": "1/3"}
    assert len(_texts(blocks)) == 2
    (flag,) = _flags(blocks)
    assert flag.kind == "warning"
    assert flag.flags == ["3-test 일부 미통과. 스토리 재검토 권고"]


def testDamodaranTestSkipsWhenValidatorFails(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.story.validators import validators

    def _fail(_company):
        raise ValueError("데이터 없음")

    monkeypatch.setattr(validators, "damodaranTest", _fail)
    assert damodaran3testBlock(object()) == []


class _AskCompany:
    def __init__(self, answer=None, error: Exception | None = None) -> None:
        self._answer = answer
        self._error = error

    def ask(self, _prompt: str):
        if self._error is not None:
            raise self._error
        return self._answer


@pytest.mark.parametrize(
    ("company", "hypothesis", "message"),
    [
        (object(), None, "hypothesis 파라미터가 필요합니다"),
        (object(), "수출 회복", "AI 엔진이 이 Company에 연결되지 않았습니다."),
        (_AskCompany(error=RuntimeError("시간 초과")), "수출 회복", "AI 검증 실패: 시간 초과"),
    ],
)
def testThesisReportWarningIsOneSentence(company, hypothesis, message) -> None:
    (flag,) = _flags(thesisReportBlocks(company, hypothesis))

    assert flag.kind == "warning"
    assert len(flag.flags) == 1
    assert flag.flags[0].startswith(message)


def testThesisReportAddsAnswerText() -> None:
    blocks = thesisReportBlocks(_AskCompany(answer="## 판정\n지지 (medium)"), "수출 회복")

    assert _flags(blocks) == []
    assert _texts(blocks) == ["**가설**: 수출 회복", "## 판정\n지지 (medium)"]


def testStoryPrecedentsTableUsesNameOrCode() -> None:
    data = {
        "count": 2,
        "confidence": "medium",
        "precedents": [
            {"name": "가나전자", "narrative": "적자 탈출", "source": "phase"},
            {"stockCode": "000001"},
        ],
    }
    blocks = storyPrecedentsBlock(data)

    assert "2건" in _texts(blocks)[0]
    df = _tables(blocks)[0].df
    assert df["종목"].to_list() == ["가나전자", "000001"]
    assert df["출처"].to_list() == ["phase", "-"]


def testSectorMetricsShowsDistributionAndPosition() -> None:
    data = {
        "industryName": "반도체",
        "peerCount": 40,
        "opmDistribution": {"median": 8.0, "p25": 3.0, "p75": 15.0},
        "myOpmPercentile": 80.0,
        "myRoePercentile": 35.0,
    }
    blocks = sectorMetricsBlock(data)

    assert "반도체 40사" in blocks[0].helper
    assert "영업이익률 중앙값 8.0%" in _texts(blocks)[0]
    assert _metrics(blocks) == {"영업이익률 위치": "상위 20%", "ROE 위치": "상위 65%"}


def testSectorOutlookCombinesCycleAndDynamics() -> None:
    cycle = {
        "industryName": "반도체",
        "phase": "회복",
        "direction": "상승",
        "confidence": 0.8,
        "opmTrend": [{"year": 2024, "median": 6.5}],
    }
    dynamics = {"summary": "수요 회복", "tailwind": ["AI 서버"], "headwind": ["환율"]}
    blocks = sectorOutlookBlock(cycle, dynamics)

    texts = _texts(blocks)
    assert texts[0] == "**반도체** 사이클: **회복** (상승)"
    assert texts[1:] == ["수요 회복", "순풍: AI 서버", "역풍: 환율"]
    assert _tables(blocks)[0].df.row(0) == (2024, "6.5")
    assert sectorOutlookBlock(None, None) == []
