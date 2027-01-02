"""정기보고서 본문 재무제표 표로 XBRL 재무제표가 빈 분기를 보완한다.

DART 재무 API(XBRL)는 금융지주·은행·보험사의 과거 분기를 표식 행(``sj_div`` 가 비어
있는 행)으로만 반환한다. 같은 분기 정기보고서 본문의 연결재무제표·재무제표 표는
panel parquet에 이미 있으므로, 그 표를 finance 원본과 같은 열 모양으로 변환해 빈
분기에만 더한다. 다운로드는 하지 않고 로컬 panel만 읽는다.

계정 ID는 (1) 순이익·총포괄이익 귀속 절의 지배·비지배 줄은 IFRS 귀속 ID, (2) 같은
회사 XBRL 행과 정규화한 이름이 같으면 그 행의 ID·이름·sj_div, (3) 핵심 합계 계정은
IFRS ID, (4) 나머지는 ``-표준계정코드 미사용-`` 과 표의 계정명 순서로 정한다. XBRL이
시작되는 분기와 문서로 채운 직전 분기가 같은 계정 식별자를 가져야 누적 차분이
이어지므로 (2)를 (3)보다 먼저 적용한다.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import polars as pl

from dartlab.providers.dart.panel.build.grid import normLabel, tableToGrid
from dartlab.providers.dart.parse.amount import detectUnitScale, parseAmount

_log = logging.getLogger(__name__)

_STATEMENT_DIVS = ("BS", "IS", "CIS", "CF")
_QUARTERS = {"1분기": 1, "2분기": 2, "3분기": 3, "4분기": 4}
_REPORT_CODES = {"1분기": "11013", "2분기": "11012", "3분기": "11014", "4분기": "11011"}
_STATEMENT_NAMES = {"BS": "재무상태표", "IS": "손익계산서", "CIS": "포괄손익계산서", "CF": "현금흐름표"}
_SCOPE_NAMES = {"CFS": "연결재무제표", "OFS": "재무제표"}
_NONSTANDARD_ID = "-표준계정코드 미사용-"
_OUTPUT_COLS = (
    "rcept_no",
    "currency",
    "_docScale",
    "_docRaw",
    "_docLabel",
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

_LEADING_NUMBER = re.compile(
    r"^\s*(?:"
    r"[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫ][ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫIVX]*\s*[\.\)]?"
    r"|[IVX]+[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩⅪⅫIVX]*\s*[\.\)]"
    r"|\d+\s*[\.\)]"
    r"|\(\s*\d+\s*\)"
    r"|[가-힣]\s*\."
    r"|\(\s*[가-힣]\s*\)"
    r"|[①-⑳]"
    r")\s*"
)
_PARENTHESES = re.compile(r"\([^()]*\)")
_INTERIM_PROFIT = re.compile(r"(?:당?(?:1|3)?분기|반기|당기)(순이익|순손익|순손실|총포괄)")
_DATE = re.compile(r"(\d{4})\s*(?:년|\.)\s*(\d(?:\s?\d)?)\s*(?:월|\.)")
_UNDERLINE = re.compile(r"^[=＝]+|[=＝]+$")
_APPROPRIATION_KEYS = (
    "미처분이익잉여금",
    "처분전이익잉여금",
    "이익잉여금처분",
    "미처리이익잉여금",
    "미처리결손금",
    "결손금처리",
)

_ATTRIBUTION_IDS = {
    "profit": (
        "ifrs-full_ProfitLossAttributableToOwnersOfParent",
        "ifrs-full_ProfitLossAttributableToNoncontrollingInterests",
    ),
    "comprehensive": (
        "ifrs-full_ComprehensiveIncomeAttributableToOwnersOfParent",
        "ifrs-full_ComprehensiveIncomeAttributableToNoncontrollingInterests",
    ),
}
# 같은 ID의 XBRL 행이 없을 때 사용하는 이름. 계정 매퍼가 귀속 ID로 분류하는 표기다.
_ATTRIBUTION_NAMES = {
    _ATTRIBUTION_IDS["profit"][0]: "지배기업의 소유주지분",
    _ATTRIBUTION_IDS["profit"][1]: "비지배지분",
    _ATTRIBUTION_IDS["comprehensive"][0]: "지배기업의 소유주지분",
    _ATTRIBUTION_IDS["comprehensive"][1]: "비지배지분",
}

_KEY_IDS: dict[str, tuple[tuple[re.Pattern[str], str], ...]] = {
    "BS": (
        (re.compile(r"^자산총계$"), "ifrs-full_Assets"),
        (re.compile(r"^부채총계$"), "ifrs-full_Liabilities"),
        (re.compile(r"^자본총계$"), "ifrs-full_Equity"),
        (re.compile(r"^부채(?:와|및)자본총계$"), "ifrs-full_EquityAndLiabilities"),
        (
            re.compile(r"^지배(?:기업)?(?:의)?(?:주주|소유주)(?:지분|에게귀속되는자본)"),
            "ifrs-full_EquityAttributableToOwnersOfParent",
        ),
        (re.compile(r"^비지배(?:주주)?지분$"), "ifrs-full_NoncontrollingInterests"),
        (re.compile(r"^현금및현금성자산$"), "ifrs-full_CashAndCashEquivalents"),
    ),
    "IS": (
        (re.compile(r"^(?:연결)?당기순(?:이익|손익|손실)$"), "ifrs-full_ProfitLoss"),
        (re.compile(r"^법인세비용차감전(?:계속영업)?순(?:이익|손익|손실)$"), "ifrs-full_ProfitLossBeforeTax"),
        (re.compile(r"^(?:계속영업)?법인세(?:비용|수익|비용수익)$"), "ifrs-full_IncomeTaxExpenseContinuingOperations"),
        (re.compile(r"^(?:연결)?(?:당기)?총?포괄(?:이익|손익|손실)$"), "ifrs-full_ComprehensiveIncome"),
        (re.compile(r"^영업(?:이익|손익|손실)$"), "dart_OperatingIncomeLoss"),
    ),
    "CF": (
        # '영업에서 창출된 현금흐름'은 이자·법인세 전 소계라 영업활동 현금흐름과 다른 계정이다.
        (
            re.compile(r"^영업활동(?:으로인한|으로부터의)?(?:순)?현금흐름$"),
            "ifrs-full_CashFlowsFromUsedInOperatingActivities",
        ),
        (
            re.compile(r"^투자활동(?:으로인한|으로부터의)?(?:순)?현금흐름$"),
            "ifrs-full_CashFlowsFromUsedInInvestingActivities",
        ),
        (
            re.compile(r"^재무활동(?:으로인한|으로부터의)?(?:순)?현금흐름$"),
            "ifrs-full_CashFlowsFromUsedInFinancingActivities",
        ),
        (
            re.compile(r"^(?:당기|당|분기|반기)?기?초(?:의)?현금및현금성자산$"),
            "dart_CashAndCashEquivalentsAtBeginningOfPeriodCf",
        ),
        (re.compile(r"^(?:당|당기|분기|반기)?기?말(?:의)?현금및현금성자산$"), "ifrs-full_CashAndCashEquivalents"),
    ),
}


def fillMissingStatements(df: pl.DataFrame, stockCode: str) -> pl.DataFrame:
    """XBRL 재무제표가 빈 분기를 로컬 panel의 본문 재무제표 표로 채운다.

    Args:
        df: ``loadData(category="finance")`` 로 읽은 DART finance frame.
        stockCode: 종목코드. ``{panel 폴더}/{stockCode}.parquet`` 를 읽는다.

    Returns:
        빈 분기의 BS·IS(CIS)·CF 행을 더한 frame. 빈 분기가 없거나 panel이 없으면
        입력 frame을 그대로 반환한다.

    Raises:
        없음. panel을 읽지 못하면 경고 로그를 남기고 입력 frame을 반환한다.

    Example:
        >>> import polars as pl
        >>> fillMissingStatements(pl.DataFrame(), "000000").height
        0
    """
    gaps = missingPeriods(df)
    if not gaps:
        return df
    from dartlab.core.dataLoader import _dataDir

    try:
        path = _dataDir("panel") / f"{stockCode}.parquet"
    except (KeyError, OSError, ValueError):
        return df
    tables = _readStatementTables(path, gaps | overlapPeriods(df, gaps))
    if tables is None or tables.is_empty():
        return df
    return mergeDocumentStatements(df, tables)


def newerStatements(df: pl.DataFrame, panelPath: Path) -> pl.DataFrame | None:
    """재무 API가 반환하지 않은 최신 분기를 정기보고서 본문으로 만든다(KT, 현대모비스 2026년 3분기).

    Args:
        df: 회사의 DART finance 원본 frame.
        panelPath: 같은 회사의 정기보고서 본문 parquet.

    Returns:
        ``collect_status`` 가 ``document`` 인 새 행. 본문에 새 분기가 없으면 ``None``.

    Raises:
        없음.

    Example:
        >>> newerStatements(pl.DataFrame(), Path("missing.parquet")) is None
        True
    """
    filed = df.filter(pl.col("sj_div").is_in(list(_STATEMENT_DIVS))) if "sj_div" in df.columns else df.clear()
    periods = filed.select("bsns_year", "reprt_nm").unique().iter_rows() if filed.height else ()
    last = max((_periodIndex(str(year), str(quarter)) for year, quarter in periods), default=0)
    newer = {(str(index // 4), f"{index % 4 + 1}분기") for index in (last, last + 1)}
    tables = _readStatementTables(panelPath, newer | (overlap := overlapPeriods(df, newer)))
    if tables is None or not (rows := documentRows(df, tables, newer)):
        return None
    _alignSigns(rows, df, documentRows(df, tables, overlap))
    added = pl.DataFrame(rows, schema={c: pl.Utf8 for c in _OUTPUT_COLS}).with_columns(
        pl.col("reprt_nm").replace_strict(_REPORT_CODES).alias("reprt_code"),
        pl.col("sj_div").replace_strict(_STATEMENT_NAMES).alias("sj_nm"),
        pl.col("fs_div").replace_strict(_SCOPE_NAMES).alias("fs_nm"),
        *(
            pl.lit(filed[c].drop_nulls().last(), pl.Utf8).alias(c)
            for c in ("stock_code", "corp_code", "corp_name")
            if c in filed.columns
        ),
    )
    return added.select(c for c in added.columns if c in df.columns).with_columns(collect_status=pl.lit("document"))


def overlapPeriods(df: pl.DataFrame, gaps: set[tuple[str, str]], limit: int = 4) -> set[tuple[str, str]]:
    """빈 분기와 가장 가까운 XBRL 분기. 문서 값과 XBRL 값의 부호 관례를 맞추는 데 사용한다.

    Args:
        df: DART finance frame.
        gaps: 빈 분기 집합.
        limit: 선택할 XBRL 분기 수.

    Returns:
        ``(bsns_year, reprt_nm)`` 집합.

    Raises:
        없음.

    Example:
        >>> import polars as pl
        >>> overlapPeriods(pl.DataFrame({"sj_div": []}), set())
        set()
    """
    if not gaps or df is None or df.is_empty() or "sj_div" not in df.columns:
        return set()
    filled = (
        df.filter(pl.col("sj_div").is_in(list(_STATEMENT_DIVS)) & pl.col("reprt_nm").is_in(list(_QUARTERS)))
        .select("bsns_year", "reprt_nm")
        .unique()
    )
    gapIndex = [_periodIndex(y, q) for y, q in gaps]
    candidates = [(str(y), str(q)) for y, q in filled.iter_rows() if str(y) != "2015"]
    candidates.sort(key=lambda p: (min(abs(_periodIndex(*p) - g) for g in gapIndex), p))
    return set(candidates[:limit])


def _periodIndex(year: str, reprt: str) -> int:
    return int(year) * 4 + _QUARTERS[reprt]


def missingPeriods(df: pl.DataFrame) -> set[tuple[str, str]]:
    """표식 행만 있고 재무제표 행이 없는 ``(bsns_year, reprt_nm)`` 묶음.

    Args:
        df: DART finance frame.

    Returns:
        빈 분기 집합. 2015년(사업보고서만 있어 분기 차분 불가)은 제외한다.

    Raises:
        없음.

    Example:
        >>> import polars as pl
        >>> raw = pl.DataFrame({"bsns_year": ["2016"], "reprt_nm": ["1분기"], "sj_div": [None]})
        >>> sorted(missingPeriods(raw))
        [('2016', '1분기')]
    """
    if df is None or df.is_empty() or not {"bsns_year", "reprt_nm", "sj_div"} <= set(df.columns):
        return set()
    keys = df.select("bsns_year", "reprt_nm", "sj_div").filter(
        pl.col("reprt_nm").is_in(list(_QUARTERS)) & (pl.col("bsns_year") != "2015")
    )
    filled = keys.filter(pl.col("sj_div").is_in(list(_STATEMENT_DIVS))).select("bsns_year", "reprt_nm").unique()
    allPeriods = keys.select("bsns_year", "reprt_nm").unique()
    gaps = allPeriods.join(filled, on=["bsns_year", "reprt_nm"], how="anti")
    return {(str(y), str(q)) for y, q in gaps.iter_rows()}


def mergeDocumentStatements(df: pl.DataFrame, tables: pl.DataFrame) -> pl.DataFrame:
    """본문 재무제표 표 행을 finance 행으로 변환해 빈 분기에 더한다.

    Args:
        df: DART finance frame (표식 행 포함).
        tables: panel 표 행. ``period``·``sectionLeaf``·``blockOrder``·``contentRaw``·``rceptNo`` 열.

    Returns:
        빈 분기 행을 더한 frame. 더할 행이 없으면 입력 frame.

    Raises:
        없음.

    Example:
        >>> import polars as pl
        >>> mergeDocumentStatements(pl.DataFrame(), pl.DataFrame()).height
        0
    """
    gaps = missingPeriods(df)
    if not gaps or tables is None or tables.is_empty():
        return df
    rows = documentRows(df, tables, gaps)
    if not rows:
        return df
    _alignSigns(rows, df, documentRows(df, tables, overlapPeriods(df, gaps)))
    added = pl.DataFrame(rows, schema={c: pl.Utf8 for c in _OUTPUT_COLS})
    added = added.with_columns([pl.col(c).cast(df.schema[c]) for c in _OUTPUT_COLS if c in df.columns])
    _log.info("본문 재무제표로 %d개 분기 %d행 보완", len({(r["bsns_year"], r["reprt_nm"]) for r in rows}), len(rows))
    return pl.concat([df, added], how="diagonal_relaxed")


_OUTFLOW_SUFFIX = re.compile(r"(?:비용|손실|취득|상환|지급|유출|감소|전입액|납부)$")


def _rowIdentity(row: dict) -> tuple[str, str, str]:
    statement = "IS" if row["sj_div"] in ("IS", "CIS") else str(row["sj_div"])
    accountId = str(row["account_id"] or "")
    return statement, accountId, str(row["account_nm"] or "") if accountId == _NONSTANDARD_ID else ""


def _comparable(row: dict) -> float | None:
    """BS·CF·Q1·Q4는 당기 금액, IS 2·3분기는 누적 금액."""
    flowQuarter = row["sj_div"] in ("IS", "CIS") and row["reprt_nm"] in ("2분기", "3분기")
    return parseAmount(row["thstrm_add_amount"] if flowQuarter else row["thstrm_amount"])


def _xbrlSignReferences(df: pl.DataFrame) -> dict[tuple, float]:
    cols = [
        c
        for c in (
            "fs_div",
            "sj_div",
            "account_id",
            "account_nm",
            "bsns_year",
            "reprt_nm",
            "thstrm_amount",
            "thstrm_add_amount",
        )
        if c in df.columns
    ]
    xbrl: dict[tuple, float] = {}
    for row in df.filter(pl.col("sj_div").is_in(list(_STATEMENT_DIVS))).select(cols).iter_rows(named=True):
        row = {k: (None if v is None else str(v)) for k, v in row.items()}
        value = _comparable(row)
        if value is not None:
            xbrl.setdefault((row.get("fs_div"), row["bsns_year"], row["reprt_nm"], *_rowIdentity(row)), value)
    return xbrl


def _alignSigns(rows: list[dict], df: pl.DataFrame, overlapRows: list[dict]) -> None:
    """XBRL은 비용·유출을 양수로, 본문 표는 괄호 음수로 적는 회사가 많다.

    겹치는 분기에서 같은 계정의 문서 값이 XBRL 값의 반대 부호면 빈 분기의 그 계정 부호를
    반전한다. 겹치는 분기에 없는 계정은 그 회사에서 비용·유출 이름 계정의 대부분이
    반대 부호였을 때만 음수 값을 반전한다.
    """
    if not overlapRows:
        return
    xbrl = _xbrlSignReferences(df)
    votes: dict[tuple[str, str, str], list[int]] = {}
    suffixVotes: dict[str, list[int]] = {}
    for row in overlapRows:
        doc = _comparable(row)
        ref = xbrl.get((row["fs_div"], row["bsns_year"], row["reprt_nm"], *_rowIdentity(row)))
        if doc is None or ref is None or ref == 0:
            continue
        tolerance = abs(ref) * 1e-6 + 1_000_000
        if abs(doc - ref) <= tolerance:
            vote = 1
        elif abs(doc + ref) <= tolerance:
            vote = -1
        else:
            continue
        identity = _rowIdentity(row)
        votes.setdefault(identity, []).append(vote)
        if doc < 0 and _OUTFLOW_SUFFIX.search(_labelKey(row["account_nm"] or "")):
            suffixVotes.setdefault(identity[0], []).append(vote)
    flips = {identity for identity, v in votes.items() if sum(v) < 0}
    suffixFlip = {s for s, v in suffixVotes.items() if len(v) >= 3 and v.count(-1) >= 0.8 * len(v)}
    for row in rows:
        identity = _rowIdentity(row)
        if identity in votes:
            flip = identity in flips
        else:
            doc = _comparable(row)
            flip = (
                identity[0] in suffixFlip
                and doc is not None
                and doc < 0
                and bool(_OUTFLOW_SUFFIX.search(_labelKey(row["account_nm"] or "")))
            )
        if flip:
            for col in ("thstrm_amount", "thstrm_add_amount"):
                value = parseAmount(row[col])
                if value is not None:
                    row[col] = _amountText(-value)


def documentRows(df: pl.DataFrame, tables: pl.DataFrame, periods: set[tuple[str, str]]) -> list[dict[str, str | None]]:
    """지정한 ``(bsns_year, reprt_nm)`` 분기의 본문 재무제표 표를 finance 행 dict로 변환한다.

    Args:
        df: 계정 ID 참조에 사용할 같은 회사 DART finance frame.
        tables: panel 표 행.
        periods: 변환할 분기 집합.

    Returns:
        finance 열 이름을 키로 하는 행 dict 목록.

    Raises:
        없음.

    Example:
        >>> import polars as pl
        >>> documentRows(pl.DataFrame({"sj_div": []}), pl.DataFrame(), set())
        []
    """
    if tables is None or tables.is_empty() or not periods:
        return []
    reference = _referenceAccounts(df)
    idNames = _idNames(df)
    flowDiv = "IS" if "IS" in set(df["sj_div"].drop_nulls().unique().to_list()) else "CIS"
    rows: list[dict[str, str | None]] = []
    for year, reprt in sorted(periods):
        period = f"{year}Q{_QUARTERS[reprt]}"
        periodTables = tables.filter(pl.col("period") == period)
        if periodTables.is_empty():
            continue
        for fsDiv, leafRows in _byFsDiv(periodTables):
            statements = _statementsForPeriod(leafRows, int(year), _QUARTERS[reprt])
            for kind, lines in statements.items():
                rows.extend(_financeRows(kind, lines, fsDiv, year, reprt, reference, flowDiv, idNames))
    return rows


def _readStatementTables(path: Path, gaps: set[tuple[str, str]]) -> pl.DataFrame | None:
    if not path.exists():
        return None
    periods = [f"{y}Q{_QUARTERS[q]}" for y, q in gaps]
    try:
        return (
            pl.scan_parquet(path)
            .select("period", "sectionLeaf", "leafType", "blockOrder", "contentRaw", "rceptNo")
            .filter(pl.col("period").is_in(periods) & (pl.col("leafType") == "table"))
            .filter(pl.col("sectionLeaf").str.contains("재무제표$"))
            .collect(engine="streaming")
        )
    except (pl.exceptions.PolarsError, OSError) as exc:
        _log.warning("panel 본문 재무제표를 읽지 못함 %s: %s", path.name, exc)
        return None


def _byFsDiv(periodTables: pl.DataFrame) -> list[tuple[str, pl.DataFrame]]:
    leaf = pl.col("sectionLeaf").str.replace(r"^\s*\d+\s*\.\s*", "").str.replace_all(r"\s+", "")
    tagged = periodTables.with_columns(
        pl.when(leaf == "연결재무제표").then(pl.lit("CFS")).when(leaf == "재무제표").then(pl.lit("OFS")).alias("_fs")
    ).filter(pl.col("_fs").is_not_null())
    return [(fs, tagged.filter(pl.col("_fs") == fs)) for fs in ("CFS", "OFS") if fs in set(tagged["_fs"].to_list())]


def _statementsForPeriod(leafRows: pl.DataFrame, year: int, quarter: int) -> dict[str, list[dict]]:
    """같은 분기의 제출 문서 가운데 머리 날짜가 그 분기 말인 가장 최근 문서의 표."""
    endMonth = quarter * 3
    for rcept in sorted(set(leafRows["rceptNo"].drop_nulls().to_list()), reverse=True):
        blocks = leafRows.filter(pl.col("rceptNo") == rcept).sort("blockOrder")
        statements = _parseFiling(blocks["contentRaw"].to_list(), year, endMonth, quarter)
        if "BS" in statements:
            for lines in statements.values():
                for line in lines:
                    line["rcept_no"] = rcept
            return statements
    return {}


def _parseFiling(contents: list[str], year: int, endMonth: int, quarter: int) -> dict[str, list[dict]]:
    """한 제출 문서의 BS·IS·CF 표 줄. panel에 같은 재무제표 표가 두 번 이상 실린 문서는 처음 표만 읽는다.

    기간·단위 머리 표는 재무제표마다 같은 글이 반복되므로 중복으로 보지 않는다.
    """
    statements: dict[str, list[dict]] = {}
    header: list[str] = []
    seen: set[str] = set()
    for content in contents:
        if content in seen:
            header = []
            continue
        grid = tableToGrid(content or "")
        if grid is None:
            continue
        kind = None if grid["ncol"] <= 2 else _statementKind(grid)
        if kind is None:
            # 제목·기간·단위를 담은 머리 표는 2열 이하이거나 5줄 이하다.
            if grid["ncol"] <= 2 or grid["nrow"] <= 5:
                header.append(" ".join(text for row in grid["dense"] for text, _ in row))
            else:
                header = []
            continue
        seen.add(content)
        headerText = " ".join(header)
        header = []
        topText = " ".join(text for row in grid["dense"][:3] for text, _ in row)
        if not _periodMatches(f"{headerText} {topText} {' '.join(_headerLabels(grid)[0])}", year, endMonth):
            continue
        scale = detectUnitScale(headerText) or detectUnitScale(topText)
        if scale is None:
            continue
        lines = _tableLines(grid, kind, scale, quarter)
        if lines:
            statements.setdefault(kind, []).extend(lines)
    return statements


def _periodMatches(text: str, year: int, endMonth: int) -> bool:
    dates = [(int(y), _validMonth(int(m.replace(" ", "")))) for y, m in _DATE.findall(text)][:2]
    return (year, endMonth) in dates


def _validMonth(month: int) -> int:
    """'2018년 13월 31일', '2019년 1 6월 30일'처럼 월 앞에 1이 붙어 13~19월로 적힌 문서는 끝자리를 월로 읽는다."""
    return month - 10 if 13 <= month <= 19 else month


def _labelKey(text: str) -> str:
    label = re.sub(r"\s+", "", text or "")
    previous = None
    while previous != label:
        previous = label
        label = _LEADING_NUMBER.sub("", label)
    label = _PARENTHESES.sub("", label)
    return _INTERIM_PROFIT.sub(r"당기\1", label)


def _statementKind(grid: dict) -> str | None:
    labels = " ".join(_headerLabels(grid)[0])
    if "자본금" in labels and "이익잉여금" in labels:
        return None
    keys = [_labelKey(row[0][0]) for row in grid["dense"] if row]
    if any(key in ("자산총계", "자산합계") for key in keys):
        return "BS"
    if any("영업활동" in key and "현금흐름" in key for key in keys):
        return "CF"
    # 이익잉여금처분계산서와 결손금처리계산서도 당기순이익 줄이 있지만 손익계산서가 아니다.
    if any(key.startswith(_APPROPRIATION_KEYS) for key in keys):
        return None
    if any("법인세" in key or "순이익" in key or "순손익" in key for key in keys):
        return "IS"
    return None


def _headerLabels(grid: dict) -> tuple[list[str], set[int]]:
    """열 이름과 머리 줄 번호.

    머리 줄을 제목 칸(TH) 없이 일반 칸으로 작성한 표는 위쪽에서 '과목' 줄이나 첫 칸이 빈
    글자 줄을 머리 줄로 보고, 여러 줄이면 열마다 이름을 이어 붙인다.
    """
    labels = grid["colLabels"]
    headerRows = set(grid["headerRows"])
    if any(labels[1:]):
        return labels, headerRows
    combined = [""] * grid["ncol"]
    rows: set[int] = set()
    for idx, row in enumerate(grid["dense"][:3]):
        texts = [normLabel(text) for text, _ in row]
        first = texts[0] if texts else ""
        others = [text for text in texts[1:] if text]
        if not others or any(parseAmount(text) is not None for text in others):
            break
        if first and "과목" not in first and "구분" not in first:
            break
        rows.add(idx)
        for col, text in enumerate(texts):
            if text and not combined[col].endswith(text):
                combined[col] += text
    if not rows:
        return labels, headerRows
    return combined, headerRows | rows


def _columnGroups(grid: dict) -> list[tuple[str, list[int]]]:
    labels = _headerLabels(grid)[0]
    groups: list[tuple[str, list[int]]] = []
    for col in range(1, grid["ncol"]):
        label = labels[col]
        if not label or label == labels[0] or "주석" in label:
            continue
        if groups and groups[-1][0] == label and groups[-1][1][-1] == col - 1:
            groups[-1][1].append(col)
        else:
            groups.append((label, [col]))
    return groups


def _currentColumns(groups: list[tuple[str, list[int]]], kind: str) -> tuple[list[int], list[int] | None] | None:
    """당기 열(누적·잔액)과 IS 분기 3개월 열."""
    if not groups:
        return None
    if kind == "IS" and len(groups) >= 2:
        first, second = groups[0], groups[1]
        if "3개월" in first[0] and "누적" in second[0]:
            return second[1], first[1]
        if "누적" in first[0] and "3개월" in second[0]:
            return first[1], second[1]
    return groups[0][1], None


def _cellValue(row: list[tuple[str, bool]], cols: list[int]) -> float | None:
    for col in cols:
        # 합계 칸 숫자 앞뒤에 이중 밑줄을 '='로 적은 문서가 있다(283,344,633=====).
        text = _UNDERLINE.sub("", (row[col][0] if col < len(row) else "").strip()).strip()
        if text:
            return parseAmount(text)
    return None


def _tableLines(grid: dict, kind: str, scale: int, quarter: int) -> list[dict]:
    current = _currentColumns(_columnGroups(grid), kind)
    if current is None:
        return []
    cumulative, threeMonth = current
    headerRows = _headerLabels(grid)[1]
    section: str | None = None
    lines: list[dict] = []
    for idx, row in enumerate(grid["dense"]):
        if idx in headerRows or not row:
            continue
        raw = row[0][0]
        key = _labelKey(raw)
        if not key:
            continue
        attributionSection = section
        if kind == "IS":
            if "주당" in key:
                section = "eps"
                continue
            if "귀속" in key:
                # '당기순이익의 귀속' 같은 머리 줄은 다음 줄의 절을 정하고, '지배기업의 소유주에게
                # 귀속되는 당기순이익' 같은 줄은 그 자체가 귀속 줄이다.
                attributionSection = "comprehensive" if "포괄" in key else "profit"
                if "지배" not in key:
                    section = attributionSection
                    continue
                if "계속영업" in key or "중단영업" in key:
                    attributionSection = None
        if section == "eps":
            continue
        value = _cellValue(row, cumulative)
        if value is None:
            continue
        line = {"key": key, "label": _displayLabel(raw), "value": value * scale, "attribution": None}
        line["rawAmount"] = value
        line["scale"] = scale
        line["rawLabel"] = raw
        if kind == "IS" and attributionSection in _ATTRIBUTION_IDS and "지배" in key:
            line["attribution"] = _ATTRIBUTION_IDS[attributionSection][1 if "비지배" in key else 0]
        if kind == "IS" and threeMonth is not None and quarter in (2, 3):
            threeValue = _cellValue(row, threeMonth)
            line["threeMonth"] = None if threeValue is None else threeValue * scale
        lines.append(line)
    return lines


def _displayLabel(text: str) -> str:
    label = re.sub(r"\s+", "", text or "")
    previous = None
    while previous != label:
        previous = label
        label = _LEADING_NUMBER.sub("", label)
    return label


def _referenceAccounts(df: pl.DataFrame) -> dict[str, dict[str, tuple[str, str, str, str]]]:
    """statement → 정규화 이름 → (account_id, account_nm, account_detail, sj_div). 같은 분기에 ID가 둘 이상인 이름은 뺀다."""
    if not {"account_id", "account_nm"} <= set(df.columns):
        return {}
    cols = ["sj_div", "account_id", "account_nm", "bsns_year", "reprt_nm"]
    hasDetail = "account_detail" in df.columns
    if hasDetail:
        cols.append("account_detail")
    xbrl = df.filter(pl.col("sj_div").is_in(list(_STATEMENT_DIVS))).select(cols)
    if xbrl.is_empty():
        return {}
    xbrl = xbrl.with_columns(pl.col("reprt_nm").replace_strict(_QUARTERS, default=0).alias("_q")).sort(
        ["bsns_year", "_q"], descending=True
    )
    result: dict[str, dict[str, tuple[str, str, str, str]]] = {"BS": {}, "IS": {}, "CF": {}}
    seenPeriod: dict[tuple[str, str], tuple[str, int]] = {}
    ambiguous: set[tuple[str, str]] = set()
    for row in xbrl.iter_rows(named=True):
        statement = "IS" if row["sj_div"] in ("IS", "CIS") else row["sj_div"]
        key = _labelKey(row["account_nm"] or "")
        if not key:
            continue
        slot = (statement, key)
        period = (row["bsns_year"], row["_q"])
        accountId = (row["account_id"] or "").strip()
        if slot in seenPeriod:
            if seenPeriod[slot] == period and result[statement][key][0] != accountId:
                ambiguous.add(slot)
            continue
        seenPeriod[slot] = period
        detail = (row.get("account_detail") or "-") if hasDetail else "-"
        result[statement][key] = (accountId, row["account_nm"], detail, row["sj_div"])
    for statement, key in ambiguous:
        result[statement].pop(key, None)
    return result


def _idNames(df: pl.DataFrame) -> dict[tuple[str, str], tuple[str, str, str]]:
    """(statement, account_id) → 그 ID의 XBRL 행에서 가장 많이 사용된 (account_nm, account_detail, sj_div).

    계정 매퍼는 이름을 ID보다 먼저 보는 단계가 있어 띄어쓰기를 지운 문서 계정명이 다른
    snakeId로 분류될 수 있다. ID로 정한 문서 줄(귀속 줄, 핵심 합계)은 같은 ID의 XBRL 이름을
    사용한다. XBRL은 같은 ID에 분기마다 다른 이름(``자본총계``, ``분기말``)을 넣기도 하므로
    분기 수가 가장 많은 이름을 선택하고, 같으면 최근 분기의 이름을 선택한다.
    """
    if not {"account_id", "account_nm"} <= set(df.columns):
        return {}
    cols = ["sj_div", "account_id", "account_nm", "bsns_year", "reprt_nm"]
    hasDetail = "account_detail" in df.columns
    if hasDetail:
        cols.append("account_detail")
    xbrl = df.filter(pl.col("sj_div").is_in(list(_STATEMENT_DIVS)) & pl.col("reprt_nm").is_in(list(_QUARTERS))).select(
        cols
    )
    counts: dict[tuple[str, str], dict[tuple[str, str, str], list[int]]] = {}
    for row in xbrl.iter_rows(named=True):
        accountId = (row["account_id"] or "").strip()
        if not accountId or accountId == _NONSTANDARD_ID:
            continue
        statement = "IS" if row["sj_div"] in ("IS", "CIS") else row["sj_div"]
        detail = (row.get("account_detail") or "-") if hasDetail else "-"
        index = _periodIndex(str(row["bsns_year"]), str(row["reprt_nm"]))
        stats = counts.setdefault((statement, accountId), {}).setdefault(
            (row["account_nm"], detail, row["sj_div"]), [0, 0]
        )
        stats[0] += 1
        stats[1] = max(stats[1], index)
    return {key: max(names.items(), key=lambda item: tuple(item[1]))[0] for key, names in counts.items()}


def _financeRows(
    kind: str,
    lines: list[dict],
    fsDiv: str,
    year: str,
    reprt: str,
    reference: dict[str, dict[str, tuple[str, str, str, str]]],
    flowDiv: str,
    idNames: dict[tuple[str, str], tuple[str, str, str]],
) -> list[dict[str, str | None]]:
    rows: list[dict[str, str | None]] = []
    seen: set[object] = set()
    names = reference.get(kind, {})
    for line in lines:
        identity = line["attribution"] or line["key"]
        if identity in seen:
            continue
        seen.add(identity)
        sjDiv = flowDiv if kind == "IS" else kind
        detail = "-"
        accountNm = line["label"]
        if line["key"] in names and not line["attribution"]:
            accountId, accountNm, detail, sjDiv = names[line["key"]]
        else:
            accountId = line["attribution"] or _keyAccountId(kind, line["key"]) or _NONSTANDARD_ID
            if line["attribution"]:
                accountNm = _ATTRIBUTION_NAMES[accountId]
            if accountId != _NONSTANDARD_ID and (kind, accountId) in idNames:
                accountNm, detail, sjDiv = idNames[(kind, accountId)]
            elif kind == "CF" and accountId == "ifrs-full_CashFlowsFromUsedInOperatingActivities":
                # 공백을 제거한 문서 표제가 영업 유입·유출 하위 계정으로 매핑되지 않도록 합계 이름 사용.
                accountNm = "영업활동현금흐름"
        emitted = (sjDiv, accountId, accountNm if accountId == _NONSTANDARD_ID else "")
        if emitted in seen:
            continue
        seen.add(emitted)
        amount = _amountText(line["value"])
        thstrm: str | None = amount
        added: str | None = None
        if kind == "IS" and reprt != "4분기":
            added = amount
            if reprt != "1분기":
                threeMonth = line.get("threeMonth")
                thstrm = None if threeMonth is None else _amountText(threeMonth)
        rows.append(
            {
                "sj_div": sjDiv,
                "fs_div": fsDiv,
                "account_id": accountId,
                "account_nm": accountNm,
                "account_detail": detail,
                "bsns_year": year,
                "reprt_nm": reprt,
                "thstrm_amount": thstrm,
                "thstrm_add_amount": added,
                "rcept_no": line.get("rcept_no"),
                "currency": "KRW",
                "_docScale": str(line["scale"]),
                "_docRaw": str(line["rawAmount"]),
                "_docLabel": line["rawLabel"],
            }
        )
    return rows


def _keyAccountId(kind: str, key: str) -> str | None:
    for pattern, accountId in _KEY_IDS.get(kind, ()):
        if pattern.search(key):
            return accountId
    return None


def _amountText(value: float) -> str:
    return str(int(round(value)))
