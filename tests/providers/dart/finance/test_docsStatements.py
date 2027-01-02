"""providers/dart/finance/docsStatements.py 계약 검증.

XBRL 재무제표가 빈 분기를 정기보고서 본문 재무제표 표로 채우는 규칙을 합성 표로 확인한다.
"""

import polars as pl
import pytest

from dartlab.providers.dart.finance import docsStatements as ds

pytestmark = pytest.mark.unit

_COLS = (
    "sj_div",
    "fs_div",
    "account_id",
    "account_nm",
    "account_detail",
    "bsns_year",
    "reprt_nm",
    "thstrm_amount",
    "thstrm_add_amount",
)


def _finance(rows: list[tuple]) -> pl.DataFrame:
    """(sj_div, account_id, account_nm, bsns_year, reprt_nm, thstrm, add) 행으로 finance frame을 만든다."""
    records = [
        {
            "sj_div": sj,
            "fs_div": None if sj is None else "CFS",
            "account_id": accountId,
            "account_nm": accountNm,
            "account_detail": None if sj is None else "-",
            "bsns_year": year,
            "reprt_nm": reprt,
            "thstrm_amount": thstrm,
            "thstrm_add_amount": added,
        }
        for sj, accountId, accountNm, year, reprt, thstrm, added in rows
    ]
    return pl.DataFrame(records, schema={c: pl.Utf8 for c in _COLS})


def _header(dateText: str) -> str:
    return f"<TABLE><TR><TD>제 9 기 {dateText} 현재</TD></TR><TR><TD>(단위 : 백만원)</TD></TR></TABLE>"


def _table(labels: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<TH>{label}</TH>" for label in labels)
    body = "".join("<TR>" + "".join(f"<TD>{cell}</TD>" for cell in row) + "</TR>" for row in rows)
    return f"<TABLE><TR>{head}</TR>{body}</TABLE>"


def _panel(period: str, rcept: str, contents: list[str]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "period": [period] * len(contents),
            "sectionLeaf": ["2. 연결재무제표"] * len(contents),
            "blockOrder": list(range(len(contents))),
            "contentRaw": contents,
            "rceptNo": [rcept] * len(contents),
        }
    )


def _bsTable(assets: str, liabilities: str, equity: str) -> str:
    return _table(
        ["과목", "주석", "당분기말", "전기말"],
        [
            ["현금및현금성자산", "4", "10", "9"],
            ["자 산 총 계", "", assets, "90"],
            ["부채총계", "", liabilities, "50"],
            ["자본총계", "", equity, "40"],
        ],
    )


def _filing(dateText: str, isRows: list[list[str]], isLabels: list[str] | None = None) -> list[str]:
    bs = _bsTable("100", "60", "40")
    cf = _table(
        ["과목", "당분기", "전분기"],
        [["영업활동으로 인한 현금흐름", "(7)", "3"], ["투자활동으로 인한 현금흐름", "2", "1"]],
    )
    labels = isLabels or ["과목", "주석", "당분기", "전분기"]
    return [_header(dateText), bs, _header(dateText), _table(labels, isRows), _header(dateText), cf]


def testMissingPeriodsFindsMarkerOnlyQuarters():
    """재무제표 행이 없는 분기만 빈 분기이고 2015년은 제외한다."""
    raw = _finance(
        [
            (None, None, None, "2015", "1분기", None, None),
            (None, None, None, "2016", "1분기", None, None),
            ("BS", "ifrs-full_Assets", "자산총계", "2016", "2분기", "1", None),
        ]
    )
    assert ds.missingPeriods(raw) == {("2016", "1분기")}
    assert ds.missingPeriods(pl.DataFrame({"bsns_year": ["2016"], "reprt_nm": ["1분기"]})) == set()


def testMergeFillsGapQuarterWithXbrlAccountIdentity():
    """빈 분기 BS·CF 행은 단위를 곱하고, 핵심 합계는 같은 ID의 XBRL 이름을 사용한다."""
    raw = _finance(
        [
            (None, None, None, "2024", "1분기", None, None),
            ("BS", "ifrs-full_Assets", "자산 총계", "2024", "2분기", "200000000", None),
            ("BS", "ifrs-full_Liabilities", "부채 총계", "2024", "2분기", "120000000", None),
            ("BS", "ifrs-full_Equity", "자본 총계", "2024", "2분기", "80000000", None),
        ]
    )
    tables = _panel(
        "2024Q1",
        "20240515000001",
        _filing("2024.03.31", [["법인세비용차감전순이익", "", "5", "4"], ["당기순이익", "", "4", "3"]]),
    )
    merged = ds.mergeDocumentStatements(raw, tables)
    added = merged.slice(raw.height)
    bs = {r["account_id"]: r for r in added.filter(pl.col("sj_div") == "BS").iter_rows(named=True)}
    assert bs["ifrs-full_Assets"]["thstrm_amount"] == "100000000"
    assert bs["ifrs-full_Assets"]["account_nm"] == "자산 총계"
    assert bs["ifrs-full_Liabilities"]["thstrm_amount"] == "60000000"
    assert bs["ifrs-full_Equity"]["thstrm_amount"] == "40000000"
    assert bs["ifrs-full_CashAndCashEquivalents"]["account_nm"] == "현금및현금성자산"
    cf = {r["account_id"]: r["thstrm_amount"] for r in added.filter(pl.col("sj_div") == "CF").iter_rows(named=True)}
    assert cf["ifrs-full_CashFlowsFromUsedInOperatingActivities"] == "-7000000"
    from dartlab.providers.dart.finance.frameTimeseries import buildTimeseriesFromFrame

    series, _ = buildTimeseriesFromFrame(merged)
    origin = series.flowEvidence["2024-Q1"]["operating_cashflow"]["operands"][0]
    assert origin["rceptNo"] == "20240515000001"
    assert origin["rawAmount"] == -7 and origin["multiplier"] == 1_000_000
    assert origin["amount"] == -7_000_000 and origin["currency"] == "KRW"
    income = {r["account_id"]: r for r in added.filter(pl.col("sj_div") == "CIS").iter_rows(named=True)}
    profit = income["ifrs-full_ProfitLoss"]
    assert profit["thstrm_amount"] == profit["thstrm_add_amount"] == "4000000"
    assert set(added["reprt_nm"].unique().to_list()) == {"1분기"}


def testHalfYearIncomeUsesThreeMonthAndCumulativeColumns():
    """2분기 손익은 3개월 열을 당기 금액, 누적 열을 누적 금액으로 둔다."""
    raw = _finance(
        [
            (None, None, None, "2024", "2분기", None, None),
            ("BS", "ifrs-full_Assets", "자산총계", "2024", "3분기", "1", None),
        ]
    )
    isRows = [["당기순이익", "4", "9", "3", "7"]]
    labels = ["과목", "당반기 3개월", "당반기 누적", "전반기 3개월", "전반기 누적"]
    tables = _panel("2024Q2", "20240814000001", _filing("2024.06.30", isRows, labels))
    added = ds.mergeDocumentStatements(raw, tables).slice(raw.height)
    profit = added.filter(pl.col("account_id") == "ifrs-full_ProfitLoss").row(0, named=True)
    assert profit["thstrm_amount"] == "4000000"
    assert profit["thstrm_add_amount"] == "9000000"


def testAttributionLinesUseIfrsAttributionIds():
    """귀속 머리 줄 다음 줄과 '지배기업의 소유주에게 귀속되는' 한 줄 표기 모두 귀속 ID로 변환한다."""
    raw = _finance(
        [
            (None, None, None, "2024", "1분기", None, None),
            ("BS", "ifrs-full_Assets", "자산총계", "2024", "2분기", "1", None),
        ]
    )
    isRows = [
        ["당기순이익", "", "10", "8"],
        ["당기순이익의 귀속", "", "", ""],
        ["지배기업의 소유주", "", "9", "7"],
        ["비지배지분", "", "1", "1"],
        ["지배기업의 소유주에게 귀속되는 총포괄이익", "", "12", "6"],
        ["비지배지분에 귀속되는 총포괄이익", "", "2", "1"],
        ["주당이익", "", "", ""],
        ["기본주당이익", "", "500", "400"],
    ]
    tables = _panel("2024Q1", "20240515000001", _filing("2024.03.31", isRows))
    added = ds.mergeDocumentStatements(raw, tables).slice(raw.height)
    values = {r["account_id"]: r["thstrm_amount"] for r in added.iter_rows(named=True)}
    assert values["ifrs-full_ProfitLossAttributableToOwnersOfParent"] == "9000000"
    assert values["ifrs-full_ProfitLossAttributableToNoncontrollingInterests"] == "1000000"
    assert values["ifrs-full_ComprehensiveIncomeAttributableToOwnersOfParent"] == "12000000"
    assert values["ifrs-full_ComprehensiveIncomeAttributableToNoncontrollingInterests"] == "2000000"
    assert "500000000" not in values.values()


def testOutflowSignFollowsXbrlConventionFromOverlapQuarter():
    """겹치는 분기에서 문서 값이 XBRL과 반대 부호인 계정은 빈 분기에서도 부호를 반전한다."""
    raw = _finance(
        [
            (None, None, None, "2024", "1분기", None, None),
            ("BS", "ifrs-full_Assets", "자산총계", "2024", "2분기", "100000000", None),
            ("CIS", "ifrs-full_InterestExpense", "이자비용", "2024", "2분기", "6000000", "11000000"),
            ("CIS", "ifrs-full_ProfitLoss", "당기순이익", "2024", "2분기", "4000000", "8000000"),
        ]
    )
    q1 = _filing("2024.03.31", [["이자비용", "", "(5)", "(4)"], ["당기순이익", "", "4", "3"]])
    q2Labels = ["과목", "당반기 3개월", "당반기 누적", "전반기 3개월", "전반기 누적"]
    q2 = _filing(
        "2024.06.30", [["이자비용", "(6)", "(11)", "(4)", "(8)"], ["당기순이익", "4", "8", "3", "6"]], q2Labels
    )
    tables = pl.concat([_panel("2024Q1", "20240515000001", q1), _panel("2024Q2", "20240814000001", q2)])
    added = ds.mergeDocumentStatements(raw, tables).slice(raw.height)
    rows = {r["account_id"]: r for r in added.iter_rows(named=True)}
    assert rows["ifrs-full_InterestExpense"]["thstrm_amount"] == "5000000"
    assert rows["ifrs-full_ProfitLoss"]["thstrm_amount"] == "4000000"


def testRepeatedTableInFilingIsReadOnce():
    """panel에 같은 표가 두 번 실린 문서는 표 줄을 한 번만 읽는다."""
    bs = _bsTable("100", "60", "40")
    once = ds._parseFiling([_header("2024.03.31"), bs], 2024, 3, 1)
    twice = ds._parseFiling([_header("2024.03.31"), bs, _header("2024.03.31"), bs], 2024, 3, 1)
    assert len(twice["BS"]) == len(once["BS"]) == 4


def testRetainedEarningsStatementIsNotIncomeStatement():
    """당기순이익 줄이 있는 이익잉여금처분계산서는 손익계산서로 판정하지 않는다."""
    from dartlab.providers.dart.panel.build.grid import tableToGrid

    grid = tableToGrid(_table(["과목", "당기", "전기"], [["미처분이익잉여금", "10", "9"], ["당기순이익", "4", "3"]]))
    assert ds._statementKind(grid) is None
    loss = tableToGrid(
        _table(["과목", "당기", "전기"], [["미처리결손금", "(10)", "(9)"], ["당기순손실", "(4)", "(3)"]])
    )
    assert ds._statementKind(loss) is None
    income = tableToGrid(_table(["과목", "당기", "전기"], [["영업수익", "10", "9"], ["당기순이익", "4", "3"]]))
    assert ds._statementKind(income) == "IS"


def testUnderlinedTotalCellIsParsed():
    """합계 칸 숫자 뒤의 이중 밑줄 표시('=')를 지우고 금액으로 읽는다."""
    lines = ds._parseFiling([_header("2024.03.31"), _bsTable("100==========", "60", "40")], 2024, 3, 1)
    assets = [line for line in lines["BS"] if line["key"] == "자산총계"]
    assert assets and assets[0]["value"] == 100_000_000


def testHeaderRowWithoutThCellsGivesColumnLabels():
    """머리 줄을 TH 없이 TD로 작성한 표도 '과목' 줄을 열 이름으로 읽고 금액 줄로 넣지 않는다."""
    rows = [
        ["과목", "주석", "당분기말", "전기말"],
        ["자산총계", "", "100", "90"],
        ["부채총계", "", "60", "50"],
        ["자본총계", "", "40", "40"],
    ]
    body = "".join("<TR>" + "".join(f"<TD>{cell}</TD>" for cell in row) + "</TR>" for row in rows)
    lines = ds._parseFiling([_header("2024.03.31"), f"<TABLE>{body}</TABLE>"], 2024, 3, 1)
    values = {line["key"]: line["value"] for line in lines["BS"]}
    assert values == {"자산총계": 100_000_000, "부채총계": 60_000_000, "자본총계": 40_000_000}


def testMistypedMonthInHeaderMatchesPeriod():
    """'2018년 13월 31일', '2019년 1 6월 30일'처럼 월 앞에 1이 붙은 머리 표도 그 분기 표로 읽는다."""
    lines = ds._parseFiling([_header("2018년 13월 31일"), _bsTable("100", "60", "40")], 2018, 3, 1)
    assert len(lines["BS"]) == 4
    assert ds._parseFiling([_header("2018년 13월 31일"), _bsTable("100", "60", "40")], 2018, 6, 2) == {}
    spaced = ds._parseFiling([_header("2019년 1 6월 30일"), _bsTable("100", "60", "40")], 2019, 6, 2)
    assert len(spaced["BS"]) == 4


def testWideHeaderTableKeepsPeriodAndUnit():
    """제목·기간·단위를 5열 4줄 표로 작성한 머리 표도 다음 재무제표의 기간과 단위로 읽는다."""
    cells = [
        ["분기연결재무상태표"] * 5,
        ["제 2 기 1분기 2022년 3월 31일 현재"] * 5,
        ["제 1 기 2021년 12월 31일 현재"] * 5,
        ["(단위 : 백만원)"] * 5,
    ]
    header = "<TABLE>" + "".join("<TR>" + "".join(f"<TD>{c}</TD>" for c in row) + "</TR>" for row in cells) + "</TABLE>"
    lines = ds._parseFiling([header, _bsTable("100", "60", "40")], 2022, 3, 1)
    assets = [line for line in lines["BS"] if line["key"] == "자산총계"]
    assert assets and assets[0]["value"] == 100_000_000


def testOverlapPeriodsPicksNearestXbrlQuarters():
    """빈 분기와 가장 가까운 XBRL 분기를 limit 개수만큼 선택하고 2015년은 제외한다."""
    raw = _finance(
        [
            ("BS", "ifrs-full_Assets", "자산총계", "2015", "4분기", "1", None),
            ("BS", "ifrs-full_Assets", "자산총계", "2023", "2분기", "1", None),
            ("BS", "ifrs-full_Assets", "자산총계", "2023", "4분기", "1", None),
            ("BS", "ifrs-full_Assets", "자산총계", "2024", "2분기", "1", None),
            (None, None, None, "2024", "1분기", None, None),
        ]
    )
    gaps = {("2024", "1분기")}
    assert ds.overlapPeriods(raw, gaps, limit=2) == {("2023", "4분기"), ("2024", "2분기")}
    assert ("2015", "4분기") not in ds.overlapPeriods(raw, gaps, limit=10)
    assert ds.overlapPeriods(raw, set()) == set()


def testDocumentRowsConvertsOnlyRequestedQuarters():
    """요청한 분기의 본문 표만 finance 행으로 변환하고 표가 없는 분기는 건너뛴다."""
    raw = _finance([("BS", "ifrs-full_Assets", "자산 총계", "2024", "2분기", "200000000", None)])
    tables = _panel("2024Q1", "20240515000001", _filing("2024.03.31", [["당기순이익", "", "4", "3"]]))
    rows = ds.documentRows(raw, tables, {("2024", "1분기")})
    assert rows and {row["reprt_nm"] for row in rows} == {"1분기"}
    assert {row["fs_div"] for row in rows} == {"CFS"}
    assert ds.documentRows(raw, tables, {("2024", "2분기")}) == []
    assert ds.documentRows(raw, tables, set()) == []


def testFillMissingStatementsReadsPanelOfStockCode(tmp_path, monkeypatch):
    """빈 분기는 종목코드 panel 파일의 본문 표로 채우고 panel이 없으면 입력을 그대로 반환한다."""
    from dartlab.core import dataLoader

    raw = _finance(
        [
            (None, None, None, "2024", "1분기", None, None),
            ("BS", "ifrs-full_Assets", "자산 총계", "2024", "2분기", "200000000", None),
        ]
    )
    panel = _panel("2024Q1", "20240515000001", _filing("2024.03.31", [["당기순이익", "", "4", "3"]]))
    panel.with_columns(pl.lit("table").alias("leafType")).write_parquet(tmp_path / "000001.parquet")
    monkeypatch.setattr(dataLoader, "_dataDir", lambda category: tmp_path)

    filled = ds.fillMissingStatements(raw, "000001")
    added = filled.slice(raw.height)
    assert added.height > 0 and set(added["reprt_nm"].to_list()) == {"1분기"}
    assert ds.fillMissingStatements(raw, "000002").height == raw.height


def testNewerStatementsAddsOnlyTheQuarterTheApiNeverReturned(tmp_path):
    """수집한 분기보다 새로운 본문만 행으로 만들고, 재무 API 행과 구분되는 상태를 남긴다."""
    raw = _finance([("BS", "ifrs-full_Assets", "자산 총계", "2023", "4분기", "200000000", None)]).with_columns(
        pl.lit("11011").alias("reprt_code"),
        pl.lit("000001").alias("stock_code"),
        pl.lit("collected").alias("collect_status"),
    )
    path = tmp_path / "000001.parquet"
    panel = _panel("2024Q1", "20240515000001", _filing("2024.03.31", [["당기순이익", "", "4", "3"]]))
    panel.with_columns(pl.lit("table").alias("leafType")).write_parquet(path)

    added = ds.newerStatements(raw, path)
    assert added is not None
    assert added.select("bsns_year", "reprt_nm", "reprt_code", "stock_code", "collect_status").unique().rows() == [
        ("2024", "1분기", "11013", "000001", "document")
    ]
    assert set(added.select("fs_div", "sj_div").unique().iter_rows()) >= {("CFS", "BS")}
    assert added.select("bsns_year", "reprt_code", "fs_div").null_count().row(0) == (0, 0, 0)
    assert ds.newerStatements(pl.concat([raw, added], how="diagonal"), path) is None
    assert ds.newerStatements(raw, tmp_path / "missing.parquet") is None
