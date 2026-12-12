"""사외이사·독립이사 집계와 의결권 있는 보통주 판정의 회귀.

2026년 7월 시행 상법 개정으로 사외이사가 독립이사로 공시되면서 사외이사 수가 0명으로
계산되었다. 이사회 비율의 분모에 미등기임원이 들어가 LG전자처럼 임원 표가 큰 회사의
사외이사비율이 1%대로 계산되었다. 최대주주 표의 주식 종류를 '의결권있는주식'으로 적는
회사(CJ)는 의결권 없는 주식의 빈 줄을 읽어 지분율이 비었다. 사외이사 독립성 경고는
FlagBlock 인자 순서가 바뀌어 보고서 머리 상자에 'w', 'a', 'r' 글자 하나씩 표시되었다.
최대주주 관계 칸에 '최대주주'라고만 적는 회사(CJ제일제당 등 937개)는 본인 지분이 0%로 계산되어
'소유-지배 괴리' 경고가 잘못 표시되었다. 제재 현황 표는 같은 제재가 분기·반기·사업보고서마다
반복되어 CJ제일제당의 최근 3년 제재가 20건이 아니라 99건으로, 금액은 2배로 계산되었다. 금액 단위는
표 바로 앞의 1줄짜리 '(단위 : 백만원)' 칸에 있어, 단위 없는 금액을 원으로 읽어 과징금 1,383억원이
경고에서 빠졌다. '최근 3년'은 연도로 잘라 올해 포함 4개 연도를 세었다.
"""

from __future__ import annotations

from types import SimpleNamespace

import polars as pl
import pytest

pytestmark = pytest.mark.unit


def _executiveRows(kinds: list[str | None], *, year: int = 2026, quarterNum: int = 3) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "year": [year] * len(kinds),
            "quarterNum": [quarterNum] * len(kinds),
            "quarter": [f"{quarterNum}분기"] * len(kinds),
            "nm": [f"임원{i}" for i in range(len(kinds))],
            "ofcps": ["이사"] * len(kinds),
            "rgist_exctv_at": kinds,
        }
    )


def testVotingCommonShareAcceptsCompanyVariants() -> None:
    from dartlab.providers._common.reportKinds import votingCommonShare

    kinds = [
        "보통주",
        "보통주식",
        "의결권있는주식",
        "의결권 있는 주식",
        "의결권이 있는 주식",
        "의결권 있는 주식(보통주)",
        "의결권 있는 보통주",
        "우선주",
        "종류주식",
        "의결권없는주식",
        "의결권 없는 보통주",
        "합계",
        "-",
        None,
    ]
    picked = pl.DataFrame({"stock_knd": kinds}).filter(votingCommonShare())["stock_knd"].to_list()

    assert picked == kinds[:7]


def testPivotExecutiveCountsIndependentDirectorsAndBoard(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.providers.dart.report import pivot

    older = _executiveRows(["사내이사", "사외이사", "사외이사"], quarterNum=1)
    latest = _executiveRows(
        ["사내이사", "사내이사", "독립이사", "독립이사", "독립이사", "기타비상무이사", "감사", "미등기", "미등기"]
    )
    monkeypatch.setattr(pivot, "extractClean", lambda *_a, **_k: pl.concat([older, latest]))

    result = pivot.pivotExecutive("097950")

    assert result is not None
    assert result.totalCount == 9
    assert result.registeredCount == 2
    assert result.outsideCount == 3
    assert result.boardCount == 6
    wide = dict(zip(result.toWide()["metric"].to_list(), result.toWide()["latest"].to_list()))
    assert wide["등기이사"] == 6


def testBoardCompositionRatioUsesDirectorsNotUnregisteredExecutives(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.analysis.financial import governance
    from dartlab.providers.dart.report.types import ExecutiveResult

    result = ExecutiveResult(df=pl.DataFrame(), totalCount=294, registeredCount=3, outsideCount=4, boardCount=7)
    monkeypatch.setattr(governance, "_safePivotExecutive", lambda _company: result)

    board = governance.calcBoardComposition.__wrapped__(SimpleNamespace())
    quality = governance.calcIndependentDirectorQuality.__wrapped__(SimpleNamespace())

    assert board["boardCount"] == 7
    assert board["outsideRatio"] == pytest.approx(57.1)
    assert quality["latest"]["ratio"] == pytest.approx(57.1)
    assert quality["flags"] == []


def testBoardCompositionWithoutDirectorKindsHasNoRatio(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.analysis.financial import governance
    from dartlab.providers.dart.report.types import ExecutiveResult

    result = ExecutiveResult(df=pl.DataFrame(), totalCount=5, registeredCount=0, outsideCount=0, boardCount=0)
    monkeypatch.setattr(governance, "_safePivotExecutive", lambda _company: result)

    board = governance.calcBoardComposition.__wrapped__(SimpleNamespace())

    assert board["outsideRatio"] is None
    assert governance.calcIndependentDirectorQuality.__wrapped__(SimpleNamespace()) is None


def testBoardCompositionBlockShowsDirectorBase() -> None:
    from dartlab.story.builders import boardCompositionBlock

    blocks = boardCompositionBlock(
        {"totalCount": 294, "registeredCount": 3, "outsideCount": 4, "boardCount": 7, "outsideRatio": 57.1}
    )
    metrics = dict(blocks[1].metrics)

    assert metrics["등기이사"] == "7명"
    assert metrics["사외이사비율"] == "57.1%"


def testIndependentDirectorFlagsReachSummaryAsSentences() -> None:
    from dartlab.story.blocks import FlagBlock
    from dartlab.story.builders import independentDirectorQualityBlock
    from dartlab.story.summary import buildSummaryCard

    message = "사외이사비율 14%. 이사회 독립성 취약 (25% 기준)"
    blocks = independentDirectorQualityBlock(
        {"latest": {"total": 294, "board": 7, "outside": 1, "ratio": 14.3}, "flags": [message]}
    )
    flag = next(b for b in blocks if isinstance(b, FlagBlock))
    card = buildSummaryCard([], None, [SimpleNamespace(blocks=blocks)])

    assert flag.kind == "warning"
    assert flag.flags == [message]
    assert card.warnings == [message]
    assert dict(blocks[1].metrics)["등기이사"] == "7명"


def _holderRows(relates: list[tuple[str, float]], *, year: int = 2025) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "year": [year] * len(relates),
            "quarterNum": [2] * len(relates),
            "nm": [f"주주{i}" for i in range(len(relates))],
            "relate": [r for r, _ in relates],
            "trmend_posesn_stock_qota_rt": [v for _, v in relates],
        }
    )


@pytest.mark.parametrize("label", ["최대주주", "본인", "본 인", "최대주주 본인", "최대주주\n"])
def testOwnerConcentrationFindsLargestHolderLabels(monkeypatch: pytest.MonkeyPatch, label: str) -> None:
    from dartlab.analysis.financial import _governanceDeep

    frame = _holderRows([(label, 40.94), ("특수관계인", 0.43), ("최대주주의 친인척", 0.13), ("임원", 0.03)])
    monkeypatch.setattr(_governanceDeep, "_safePivotMajorHolder", lambda _c: SimpleNamespace(df=frame))

    out = _governanceDeep.calcOwnerConcentration.__wrapped__(SimpleNamespace())

    assert out["latest"]["top1Share"] == pytest.approx(40.94)
    assert out["latest"]["specialRelatedSum"] == pytest.approx(0.59)
    assert out["latest"]["specialRelatedCount"] == 3


def testOwnerConcentrationWithoutLargestHolderLabelKeepsOnlyTotal(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.analysis.financial import _governanceDeep

    frame = pl.concat(
        [
            _holderRows([("본인", 30.0), ("친인척", 12.0)], year=2024),
            _holderRows([("대표이사", 30.0), ("친인척", 12.0)], year=2025),
        ]
    )
    monkeypatch.setattr(_governanceDeep, "_safePivotMajorHolder", lambda _c: SimpleNamespace(df=frame))

    out = _governanceDeep.calcOwnerConcentration.__wrapped__(SimpleNamespace())

    assert out["latest"]["topHolderRatio"] == pytest.approx(42.0)
    assert out["latest"]["top1Share"] is None
    assert out["latest"]["specialRelatedCount"] is None
    assert out["top1Change5y"] is None


def testPivotMajorHolderReadsVotingShareTotal(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.providers.dart.report import pivot

    rows = []
    for year, ratio in ((2024, 41.81), (2025, 41.81), (2026, 41.8)):
        # 의결권 없는 주식의 계 행이 먼저 오면 예전 계산은 빈 값을 읽었다.
        rows.append((year, "계", "의결권없는주식", None))
        rows.append((year, "계", "의결권있는주식", ratio))
        rows.append((year, "이재현", "의결권없는주식", None))
        rows.append((year, "씨제이(주)", "의결권있는주식", 40.94))
    frame = pl.DataFrame(
        rows,
        schema={"year": pl.Int32, "nm": pl.Utf8, "stock_knd": pl.Utf8, "trmend_posesn_stock_qota_rt": pl.Float64},
        orient="row",
    ).with_columns(pl.lit(2, dtype=pl.Int32).alias("quarterNum"), pl.lit("-").alias("rm"))
    monkeypatch.setattr(pivot, "extractAnnual", lambda *_a, **_k: frame)

    result = pivot.pivotMajorHolder("097950")

    assert result is not None
    assert result.years == [2024, 2025, 2026]
    assert result.totalShareRatio == [41.81, 41.81, 41.8]
    assert result.latestHolders[0]["name"] == "씨제이(주)"
    assert all(h["ratio"] is not None for h in result.latestHolders)


def testScanOutsideFromExecutiveUsesDirectorKinds(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.scan.governance import scanner

    frame = _executiveRows(["사내이사", "독립이사", "독립이사", "미등기", "미등기", "감사"], quarterNum=2).with_columns(
        pl.lit("097950").alias("stockCode"), pl.col("year").cast(pl.Utf8)
    )
    monkeypatch.setattr(scanner, "scanParquets", lambda *_a, **_k: frame)
    monkeypatch.setattr(scanner, "findLatestYear", lambda *_a, **_k: "2026")

    result = scanner._outsideFromExecutive()

    assert result["097950"]["사외이사비율"] == pytest.approx(200 / 3)


def testGovernanceQuantReadsDirectorKindsAndHolderTotal(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.quant.text import governance

    executive = (
        pl.concat(
            [
                _executiveRows(["사내이사", "사외이사", "사외이사", "사외이사"], quarterNum=1),
                _executiveRows(["사내이사", "사내이사", "독립이사", "독립이사", "미등기", "미등기"]),
            ]
        )
        .with_columns(pl.lit("000001").alias("stockCode"), pl.col("year").cast(pl.Utf8))
        .lazy()
    )
    holder = pl.DataFrame(
        {
            "stockCode": ["000001"] * 4,
            "year": ["2025", "2025", "2026", "2026"],
            "quarter": ["2분기"] * 4,
            "nm": ["계", "계", "계", "계"],
            "stock_knd": ["의결권없는주식", "의결권있는주식", "의결권없는주식", "의결권있는주식"],
            "trmend_posesn_stock_qota_rt": ["-", "41.81", "-", "41.8"],
        }
    ).lazy()
    frames = {"executive": executive, "majorHolder": holder}
    monkeypatch.setattr(governance, "resolveMarket", lambda *_args, **_kwargs: "KR")
    monkeypatch.setattr(governance, "loadScanParquet", lambda name, _market: frames.get(name))

    result = governance.calcGovernanceQuant("000001")

    assert result["outsideDirectorRatio"] == pytest.approx(50.0)
    assert result["subScores"]["boardIndependence"] == pytest.approx(100.0)
    assert result["maxHolderPct"] == pytest.approx(41.8)
    assert result["subScores"]["ownership"] == 80


def _xmlTable(rows: list[list[str]]) -> str:
    body = "".join("<TR>" + "".join(f"<TD>{c}</TD>" for c in r) + "</TR>" for r in rows)
    return f"<TABLE>{body}</TABLE>"


def _sanctionBlocks() -> pl.DataFrame:
    unit = _xmlTable([["(단위 : 백만원)"]])
    fine = ["2025.08.20", "공정거래위원회", "씨제이대한통운(주)", "시정명령 및 과징금 부과", "2,840", "부당지원"]
    latest = _xmlTable(
        [
            ["구분", "일자", "제재기관", "대상자", "처벌 또는 조치 내용", "금전적 제재금액", "사유 및 근거법령"],
            ["1", *fine],
            ["2", "2025.06.26", "중소벤처기업부", "씨제이제일제당(주)", "과태료", "4", "하도급법"],
        ]
    )
    older = _xmlTable(
        [
            ["일자", "제재기관", "대상자", "처벌 또는 조치 내용", "금전적 제재금액", "횡령ㆍ배임 등 금액", "근거법령"],
            [
                "2025-08-20",
                "공정 거래위원회",
                "종속회사(㈜씨제이대한통운)",
                "시정명령및과징금부과",
                "2,840",
                "-",
                "공정거래법",
            ],
            ["2025.08.20", "공정거래위원회", "씨제이제일제당(주)", "경고", "-", "-", "표시광고법"],
            ["2025.01.18", "용인소방서", "당사", "과태료", "0.5", "-", "소방시설법"],
        ]
    )
    accident = _xmlTable([["재해발생회사", "사망자수"], ["씨제이대한통운(주)", "1"]])
    blocks = [
        ("2026Q3", "2", 1, "<P>3. 제재 등과 관련된 사항</P>"),
        ("2026Q3", "2", 2, unit),
        ("2026Q3", "2", 3, latest),
        ("2026Q3", "2", 4, _xmlTable([["(단위: 명)"]])),
        ("2026Q3", "2", 5, accident),
        ("2026Q2", "1", 1, unit),
        ("2026Q2", "1", 2, older),
    ]
    return pl.DataFrame(
        {
            "sectionLeaf": ["3. 제재 등과 관련된 사항"] * len(blocks),
            "period": [b[0] for b in blocks],
            "rceptNo": [b[1] for b in blocks],
            "blockOrder": [b[2] for b in blocks],
            "contentRaw": [b[3] for b in blocks],
        }
    )


def testSanctionRepeatedAcrossReportsCountsOnceInCaptionUnit(monkeypatch: pytest.MonkeyPatch) -> None:
    from dartlab.analysis.financial import governance
    from dartlab.analysis.financial._governanceDeepRest import _legalEventRows
    from dartlab.providers.dart.panel import text

    monkeypatch.setattr(text, "panelTextRows", lambda *_a, **_k: _sanctionBlocks())
    company = SimpleNamespace(currency="KRW", stockCode="097950")

    df = governance._loadSanction(company).sanctionDf

    def window(cutoff: str) -> tuple[int, int]:
        count, amount, _events = _legalEventRows(
            df,
            cutoff,
            kind="sanction",
            dateKeys=("date",),
            partyKeys=("agency", "subject"),
            descriptionKeys=("action", "reason"),
        )
        return count, amount

    assert df.height == 4
    # '종속회사(㈜…)'로 적은 대상자도 같은 제재로 보고 최근 공시(2026Q3)의 행이 남으며,
    # 횡령ㆍ배임 금액 칸이 끼어 있어도 근거법령 칸을 읽는다.
    assert sorted(df["reason"].to_list()) == sorted(["부당지원", "하도급법", "표시광고법", "소방시설법"])
    assert window("20250101") == (4, 2_840_000_000 + 4_000_000 + 500_000)
    assert window("20250301") == (3, 2_840_000_000 + 4_000_000)
