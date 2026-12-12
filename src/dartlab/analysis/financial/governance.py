"""5-1 지배구조 분석 -- 이 회사의 주인은 누구이며, 감시는 작동하는가.

report 데이터(최대주주, 임원, 감사의견, 임원보수)에서 지배구조 핵심 지표를
추출하며, 사업보고서 텍스트 섹션 파서(sanction, contingentLiability)로
제재·소송·채무보증 등 법적 이벤트 리스크를 집계한다.

DART 전용 섹션 기반 calc는 EDGAR Company에서 None을 반환한다 (SEC 공시 구조
한계 — 동등 소스 없음).
"""

from __future__ import annotations

import re
from types import SimpleNamespace

from dartlab.core.market import isKrStockCode
from dartlab.core.memory import memoizedCalc
from dartlab.core.polarsUtil import isEmptyDf
from dartlab.core.utils.helpers import MAX_RATIO_YEARS, annualColsFromPeriods, toDictBySnakeId
from dartlab.providers._common.auditOpinion import auditOpinionStatus, normalizeAuditOpinion

# ── docs 농장 은퇴 → providers.dart.panel.text 기반 정성 표 재건 (드롭 아님, SSOT) ──

_KRW_UNIT = {"백만원": 1_000_000, "백만": 1_000_000, "억원": 100_000_000, "억": 100_000_000, "천원": 1_000}


def _parseKrwAmount(cell: str | None) -> int | None:
    """제재/보증 금액 셀 → 원 단위 int. 외화(USD/UZS 등)·'-'·비숫자는 None."""
    if not cell:
        return None
    s = cell.strip()
    if s in ("-", ""):
        return None
    if re.search(r"[A-Za-z]", s):  # 외화 표기(USD/UZS/JPY ...) — FX 없이 환산 불가.
        return None
    for unit, mult in _KRW_UNIT.items():
        if unit in s:
            m = re.search(r"[\d,.]+", s)
            if m:
                try:
                    return int(float(m.group().replace(",", "")) * mult)
                except ValueError:
                    return None
    m = re.search(r"[\d,]+", s)  # 단위 표기 없으면 원 그대로.
    if m:
        try:
            return int(m.group().replace(",", ""))
        except ValueError:
            return None
    return None


# ── 최대주주 지분 시계열 ──


@memoizedCalc
def calcOwnershipTrend(company, *, basePeriod: str | None = None) -> dict | None:
    """최대주주 지분율 시계열 + 최근 주주 구성.

    Capabilities:
        - DART majorHolder 섹션의 연도별 합산 지분율 추이 + 최신 상위 10 주주.

    Args:
        company: 분석 대상 기업.
        basePeriod: 기준 기간. 지정 연도 이후 감사의견은 노출하지 않는다.

    Returns:
        dict | None: history (연도별 ratio/change %p) + latestHolders (상위
        10) 객체. majorHolder 미가용 시 None.

    Guide:
        DART 전용 — EDGAR Company 는 None 반환 (SEC 동등 소스 없음).

    When:
        지배구조 보고에서 최대주주 안정성·지분 변동 추적할 때.

    How:
        ``_safePivotMajorHolder`` 결과를 MAX_RATIO_YEARS 로 절단 후 history.

    Requires:
        DART report.majorHolder 수신.

    Raises:
        없음.

    Example:
        >>> calcOwnershipTrend(Company("005930"))
        {"history": [...], "latestHolders": [...]}

    SeeAlso:
        - ``calcBoardComposition``: 이사회 구성

    AIContext:
        AI 답변에서 최대주주 변동·집중도 인용 시.
    """
    result = _safePivotMajorHolder(company)
    if result is None:
        return None

    years = result.years[-MAX_RATIO_YEARS:]
    ratios = result.totalShareRatio[-MAX_RATIO_YEARS:]

    history = []
    for i, y in enumerate(years):
        r = ratios[i] if i < len(ratios) else None
        prevR = ratios[i - 1] if i > 0 and (i - 1) < len(ratios) else None
        change = round(r - prevR, 2) if r is not None and prevR is not None else None
        history.append({"year": y, "ratio": r, "change": change})

    holders = result.latestHolders[:10] if result.latestHolders else []

    return (
        {
            "history": history,
            "latestHolders": holders,
        }
        if history
        else None
    )


# ── 이사회 구성 ──


@memoizedCalc
def calcBoardComposition(company, *, basePeriod: str | None = None) -> dict | None:
    """이사회 구성 -- 사외이사비율, 전체 임원 수.

    Capabilities:
        - 최신 분기 임원 수 / 등기이사 수 / 사내이사 / 사외이사 / 사외이사비율 (%).
        - 사외이사비율은 등기이사(사내이사, 사외이사, 독립이사, 기타비상무이사) 가운데
          사외이사와 독립이사의 비율이다. 미등기임원과 감사는 분모에 넣지 않는다.

    Args:
        company: 분석 대상 기업.
        basePeriod: 기준 기간 (현재 미사용).

    Returns:
        dict | None: totalCount/boardCount/registeredCount/outsideCount/outsideRatio.
        등기이사가 0명이면 outsideRatio 는 None. executive 미가용 시 None.

    Guide:
        DART report.executive 기반. EDGAR Company 는 None.

    When:
        지배구조 분석 헤더에서 이사회 한 줄 요약 표시.

    How:
        ``_safePivotExecutive`` 결과 카운트 사용 후 비율 계산.

    Requires:
        DART report.executive 수신.

    Raises:
        없음.

    Example:
        >>> calcBoardComposition(Company("005930"))
        {"totalCount": 10, "outsideRatio": 60.0, ...}

    SeeAlso:
        - ``calcIndependentDirectorQuality``: 독립성 평가

    AIContext:
        AI 답변에서 이사회 구성 한 줄 인용 시.
    """
    result = _safePivotExecutive(company)
    if result is None:
        return None

    total = result.totalCount
    board = getattr(result, "boardCount", 0) or 0
    registered = result.registeredCount
    outside = result.outsideCount
    if total == 0:
        return None

    outsideRatio = round(outside / board * 100, 1) if board > 0 else None

    return {
        "totalCount": total,
        "boardCount": board,
        "registeredCount": registered,
        "outsideCount": outside,
        "outsideRatio": outsideRatio,
    }


# ── 감사의견 시계열 ──


@memoizedCalc
def calcAuditOpinionTrend(company, *, basePeriod: str | None = None) -> dict | None:
    """감사의견 + 감사인 시계열.

    Capabilities:
        - 연도별 감사의견 + 감사법인 + 변경 플래그.

    Args:
        company: 분석 대상 기업.
        basePeriod: 기준 기간 (현재 미사용).

    Returns:
        dict | None: history 키에 year/opinion/auditor/auditorChanged 행
        리스트. audit 미가용 시 None.

    Guide:
        DART report.audit 기반. 감사인 변경 ≥ 1 회 감지.

    When:
        감사 안정성·의견 변경 (한정·부적정) 추적, 감사인 교체 빈도 점검.

    How:
        ``_safePivotAudit`` 의 years/opinions/auditors 매핑 후 직전과 비교.

    Requires:
        DART report.audit 수신.

    Raises:
        없음.

    Example:
        >>> calcAuditOpinionTrend(Company("005930"))
        {"history": [{"year": "...", "opinion": "적정", ...}]}

    SeeAlso:
        - ``calcOwnershipTrend``: 지배구조 시계열

    AIContext:
        AI 답변의 감사 안정성 인용 시.
    """
    result = _safePivotAudit(company)
    if result is None:
        return None

    cutoffMatch = re.search(r"(?:19|20)\d{2}", str(basePeriod or ""))
    cutoff = int(cutoffMatch.group()) if cutoffMatch else None
    rceptNos = list(getattr(result, "rceptNos", []) or [])
    rows = []
    for i, year in enumerate(result.years):
        yearMatch = re.search(r"(?:19|20)\d{2}", str(year or ""))
        yearNum = int(yearMatch.group()) if yearMatch else None
        if cutoff is not None and (yearNum is None or yearNum > cutoff):
            continue
        rawOpinion = result.opinions[i] if i < len(result.opinions) else None
        rows.append(
            {
                "year": year,
                "rawOpinion": rawOpinion,
                "opinion": normalizeAuditOpinion(rawOpinion),
                "status": auditOpinionStatus(rawOpinion),
                "auditor": result.auditors[i] if i < len(result.auditors) else None,
                "rceptNo": rceptNos[i] if i < len(rceptNos) else None,
            }
        )
    rows = rows[-MAX_RATIO_YEARS:]

    history = []
    for i, row in enumerate(rows):
        auditor = row["auditor"]
        prevAuditor = rows[i - 1]["auditor"] if i > 0 else None
        auditorChanged = auditor is not None and prevAuditor is not None and auditor != prevAuditor
        history.append(
            {
                "year": row["year"],
                "opinion": row["opinion"],
                "rawOpinion": row["rawOpinion"],
                "status": row["status"],
                "auditor": auditor,
                "auditorChanged": auditorChanged,
                "source": {"market": "KR", "method": "structured", "rceptNo": row["rceptNo"]},
            }
        )

    return {"history": history} if history else None


# ── 플래그 ──


# ── 임원보수 괴리 ──


@memoizedCalc
def calcExecutivePayDivergence(company, *, basePeriod: str | None = None) -> dict | None:
    """임원 총보수 5Y 증가율 vs 매출/순이익 증가율 괴리.

    Capabilities:
        - 5 년 임원 총보수 CAGR 과 매출/순이익 CAGR 비교 + 괴리 (%p) 산출.

    Args:
        company: 분석 대상 기업.
        basePeriod: 기준 기간.

    Returns:
        dict | None: history (연도별 pay/매출/NI) + cagr 3 종 + divergence
        (execPay - revenue %p). 데이터 부족 시 None.

    Guide:
        divergence > 0 이면 실적 대비 임원보수가 빠르게 증가 — 거버넌스
        경고 신호.

    When:
        지배구조 보고서에서 경영진 인센티브 정렬 점검할 때.

    How:
        ``_safePivotExecutivePay`` 의 payByTypeDf 를 연도별 합산 후 IS 매출/
        순이익 매핑 → CAGR 계산.

    Requires:
        DART report.executive (보수 섹션) + IS sales/net_profit.

    Raises:
        없음.

    Example:
        >>> calcExecutivePayDivergence(Company("005930"))
        {"history": [...], "cagr": {...}, "divergence": 4.5}

    SeeAlso:
        - ``calcBoardComposition``: 이사회 구성

    AIContext:
        AI 답변에서 경영진 인센티브 정렬 인용 시.
    """
    pay = _safePivotExecutivePay(company)
    if pay is None or pay.payByTypeDf is None:
        return None

    import polars as pl

    df = pay.payByTypeDf
    if isEmptyDf(df):
        return None

    # category 합산 → year별 전체 임원보수
    try:
        yearly = df.group_by("year").agg(pl.col("totalPay").sum().alias("total")).sort("year")
        payByYear: dict[str, float] = {str(r["year"]): float(r["total"] or 0) for r in yearly.to_dicts()}
    except (KeyError, TypeError, ValueError, pl.exceptions.PolarsError):
        return None

    if not payByYear:
        return None

    # 매출/순이익 매핑
    from dartlab.core.utils.helpers import annualColsFromPeriods, toDictBySnakeId

    parsed = toDictBySnakeId(company.select("IS", ["sales", "net_profit"]))
    if parsed is None:
        return None
    isData, periods = parsed
    yCols = annualColsFromPeriods(periods, basePeriod=basePeriod, maxYears=5)

    # 분기 컬럼 → 연도 매핑 (annual cols: "2024" 혹은 "2024Q4")
    def _yearOf(col: str) -> str:
        """기간 컬럼에서 연도 4자리 추출."""
        return col[:4]

    salesRow = isData.get("sales", {})
    niRow = isData.get("net_profit", {})

    history = []
    years = sorted(payByYear.keys())[-5:]  # 최근 5년 pay 데이터 기준
    for y in years:
        col = next((c for c in yCols if _yearOf(c) == y), None)
        rev = salesRow.get(col) if col else None
        ni = niRow.get(col) if col else None
        history.append(
            {
                "year": y,
                "execPayTotal": payByYear.get(y),
                "revenue": rev,
                "netIncome": ni,
            }
        )

    if len(history) < 2:
        return None

    def _cagr(vals: list[float | None]) -> float | None:
        """양수 값 리스트에서 CAGR 산출 (%)."""
        vv = [v for v in vals if v is not None and v > 0]
        if len(vv) < 2:
            return None
        first, last = vv[0], vv[-1]
        n = len(vv) - 1
        return round(((last / first) ** (1 / n) - 1) * 100, 2) if n > 0 else None

    cagr = {
        "execPay": _cagr([h["execPayTotal"] for h in history]),
        "revenue": _cagr([h["revenue"] for h in history]),
        "netIncome": _cagr([h["netIncome"] for h in history]),
    }

    divergence = None
    if cagr["execPay"] is not None and cagr["revenue"] is not None:
        divergence = round(cagr["execPay"] - cagr["revenue"], 2)

    return {"history": history, "cagr": cagr, "divergence": divergence}


# ── 외부이사 독립성 ──


@memoizedCalc
def calcIndependentDirectorQuality(company, *, basePeriod: str | None = None) -> dict | None:
    """외부이사 독립성 — 비율 시계열 + 독립성 플래그.

    Capabilities:
        - 사외이사 비율 + 독립성 우려 한국어 flags 산출.

    Args:
        company: 분석 대상 기업.
        basePeriod: 기준 기간 (현재 미사용).

    Returns:
        dict | None: history (단일 latest 행 list) + latest (구성) + flags
        (한국어 경고 리스트). executive 미가용 시 None.

    Guide:
        비율은 등기이사 가운데 사외이사(독립이사 포함) 비율이다. flags 기준은 25% 미만 취약,
        33% 미만 1/3 기준 미달, 사외이사 2명 이하이면서 등기이사 6명 이상이면 절대수 부족이다.
        등기이사가 0명이면 None.

    When:
        이사회 독립성 정성 평가가 필요할 때.

    How:
        ``_safePivotExecutive`` 결과 카운트 → 비율 계산 → 임계 비교.

    Requires:
        DART report.executive 수신.

    Raises:
        없음.

    Example:
        >>> calcIndependentDirectorQuality(Company("005930"))
        {"latest": {...}, "flags": [...]}

    SeeAlso:
        - ``calcBoardComposition``: 단순 비율 산출

    AIContext:
        AI 답변에서 독립성 우려 한 줄 인용 시.
    """
    from dartlab.core.utils.helpers import parseNumStr  # noqa: F401 (consistency)

    exec_ = _safePivotExecutive(company)
    if exec_ is None:
        return None

    # 최신 분기 구성만 사용한다. 등기이사(boardCount)가 0명이면 이사회 구성을 알 수 없어 분석하지 않는다.
    total = getattr(exec_, "totalCount", None)
    board = getattr(exec_, "boardCount", None)
    outside = getattr(exec_, "outsideCount", None)
    if not total or not board:
        return None
    if outside is None:
        outside = 0  # 사외이사 정보 누락은 0명으로 보고 비율 0% (보수적 신호)

    ratio = round(outside / board * 100, 1)

    flags: list[str] = []
    if ratio < 25:
        flags.append(f"사외이사비율 {ratio:.0f}%. 이사회 독립성 취약 (25% 기준)")
    elif ratio < 33:
        flags.append(f"사외이사비율 {ratio:.0f}%. 독립성 기준(1/3) 미달")
    if outside <= 2 and board >= 6:
        flags.append(f"사외이사 {outside}명. 절대수 부족 (등기이사 {board}명)")

    latest = {"total": total, "board": board, "outside": outside, "ratio": ratio}
    return {
        "history": [{"year": "latest", "total": total, "board": board, "outside": outside, "ratio": ratio}],
        "latest": latest,
        "flags": flags,
    }


def _safePivotExecutivePay(company):
    """report.executivePay를 안전하게 가져온다."""
    try:
        result = company._report.executivePay
        return result
    except (AttributeError, ValueError, KeyError, TypeError):
        return None


# ── 내부 헬퍼 ──


def _safePivotMajorHolder(company):
    """report.majorHolder를 안전하게 가져온다."""
    try:
        result = company._report.majorHolder
        if result is None:
            return None
        return result
    except (AttributeError, ValueError, KeyError, TypeError):
        return None


def _safePivotExecutive(company):
    """report.executive를 안전하게 가져온다."""
    try:
        result = company._report.executive
        if result is None:
            return None
        return result
    except (AttributeError, ValueError, KeyError, TypeError):
        return None


def _safePivotAudit(company):
    """report.audit를 안전하게 가져온다."""
    try:
        result = company._report.audit
        if result is None:
            return None
        return result
    except (AttributeError, ValueError, KeyError, TypeError):
        return None


# ── DART 전용 섹션 파이프라인 접근 ──


def _getDartStockCode(company) -> str | None:
    """DART Company에서 종목코드를 추출. EDGAR/다른 provider면 None.

    DART 전용 섹션 파이프라인(sanction, contingentLiability, relatedPartyTx)은
    사업보고서 parquet를 가정하므로 KRW 통화의 6자리 종목코드만 지원한다.
    """
    currency = getattr(company, "currency", None)
    if currency != "KRW":
        return None
    code = getattr(company, "stockCode", None)
    # KRX 단축코드 (6자리 숫자 또는 숫자 선두 영숫자, 예 0008Z0)
    if not isinstance(code, str) or not isKrStockCode(code):
        return None
    return code


# 같은 대상자를 공시마다 '종속회사(㈜미래로시스템)'·'㈜미래로시스템'처럼 달리 적어 비교 전에 지운다.
_SUBJECT_NOISE = re.compile(r"\s|종속회사|주식회사|\(주\)|㈜|[()]")

_SANCTION_COLUMNS = {
    "date": ("일자", "일시"),
    "agency": ("제재기관",),
    "subject": ("대상",),
    "action": ("조치", "처벌"),
    "amount": ("금전", "제재금액"),
    "reason": ("사유", "근거"),
}


def _sanctionColumns(header: list[str]) -> dict[str, int | None] | None:
    """제재 표 머리에서 칸 위치를 찾는다. 제재 표가 아니면 None.

    앞에 '구분' 칸이 붙은 표와 '횡령ㆍ배임 등 금액' 칸이 끼어 있는 표가 있어 칸 순서로 읽지 않는다.
    """
    keys = [re.sub(r"\s", "", h or "") for h in header]
    cols: dict[str, int | None] = {}
    for name, words in _SANCTION_COLUMNS.items():
        cols[name] = next(
            (i for i, k in enumerate(keys) if any(w in k for w in words) and "횡령" not in k),
            None,
        )
    if cols["date"] is None or cols["agency"] is None:
        return None
    return cols


def _sanctionAmount(cell: str | None, scale: int | None) -> int | None:
    """제재금액 칸을 원으로 환산한다.

    칸에 단위가 적혀 있거나 표의 단위를 찾지 못했으면 ``_parseKrwAmount`` 를 쓰고, 단위 없는 숫자는
    표 위 '(단위 : 백만원)' 칸의 배율을 곱한다(삼성전자 과태료 '0.5'는 50만원).
    """
    if not cell:
        return None
    s = cell.strip()
    if scale is None or re.search(r"[A-Za-z원억]|백만", s):
        return _parseKrwAmount(s)
    m = re.search(r"\d[\d,]*(?:\.\d+)?", s)
    if m is None:
        return None
    return int(round(float(m.group().replace(",", "")) * scale))


def _sanctionTableRows(table: list[list[str]], cols: dict[str, int | None], scale: int | None) -> list[dict]:
    """제재 표 하나를 행 dict 목록으로. 날짜로 시작하지 않는 행(합계, 빈 줄)은 버린다."""

    def _cell(row: list[str], name: str) -> str:
        i = cols[name]
        return (row[i] or "") if i is not None and i < len(row) else ""

    amountHead = re.sub(r"\s", "", _cell(table[0], "amount"))
    headScale = next((mult for unit, mult in _KRW_UNIT.items() if unit in amountHead), None)
    rows = []
    for r in table[1:]:
        date = _cell(r, "date").strip()
        if not re.match(r"\d{4}", date):
            continue
        rows.append(
            {
                "year": int(date[:4]),
                "date": date,
                "agency": _cell(r, "agency"),
                "subject": _cell(r, "subject"),
                "action": _cell(r, "action"),
                "reason": _cell(r, "reason"),
                "amountValue": _sanctionAmount(_cell(r, "amount"), headScale or scale),
            }
        )
    return rows


def _loadSanction(company):
    """제재 현황. panel '제재 등과 관련된 사항' 절의 표를 다시 읽는다. DART 외/데이터 없음 None.

    금액 단위는 표 머리가 아니라 바로 앞의 1줄짜리 '(단위 : 백만원)' 칸에 적혀 있어, 절의 칸을
    공시마다 차례대로 읽으며 마지막 단위를 다음 제재 표에 적용한다. 같은 제재가 분기·반기·
    사업보고서마다 다시 적혀 반복되므로, 최근 공시부터 읽어 날짜(숫자 8자리)·제재기관·대상자(공백,
    '종속회사', '㈜' 표기 제거)가 같은 행은 한 건으로 남긴다. 조치 문구는 보고서마다 조금씩 달라('시정명령사안'과
    '시정명령') 기준에 넣지 않는다.
    """
    code = _getDartStockCode(company)
    if not code:
        return None
    import polars as pl

    from dartlab.providers.dart.panel.text import panelTextRows, parsePanelXmlTables
    from dartlab.providers.dart.parse.amount import detectUnitScale

    texts = panelTextRows(code)
    if texts is None or texts.is_empty():
        return None
    blocks = texts.filter(pl.col("sectionLeaf").str.contains("제재"))
    order = [c for c in ("period", "rceptNo", "blockOrder") if c in blocks.columns]
    if order:
        blocks = blocks.sort(order, descending=[c != "blockOrder" for c in order])

    rows: list[dict] = []
    seen: set[tuple[str, str, str]] = set()
    filing, scale = None, None
    for block in blocks.iter_rows(named=True):
        if (block.get("period"), block.get("rceptNo")) != filing:
            filing, scale = (block.get("period"), block.get("rceptNo")), None
        raw = block.get("contentRaw") or ""
        if "단위" in raw:
            scale = detectUnitScale(re.sub(r"<[^>]+>", " ", raw)) or scale
        found = False
        for t in parsePanelXmlTables(raw) if "<TR" in raw else []:
            cols = _sanctionColumns(t[0])
            if cols is None:
                continue
            found = True
            for row in _sanctionTableRows(t, cols, scale):
                key = (
                    re.sub(r"\D", "", row["date"])[:8],
                    re.sub(r"\s", "", row["agency"]),
                    _SUBJECT_NOISE.sub("", row["subject"]),
                )
                if key not in seen:
                    seen.add(key)
                    rows.append(row)
        if found:
            scale = None
    if not rows:
        return None
    return SimpleNamespace(sanctionDf=pl.DataFrame(rows))


def _loadContingentLiability(company):
    """우발부채/지급보증 — providers.dart.panel.text.panelXmlTables(panel '우발부채' 표) 재건.

    소송(lawsuitDf)은 별도 표 부재 시 빈 DF, 지급보증(guaranteeDf)은 표 금액 best-effort 합산.
    """
    code = _getDartStockCode(company)
    if not code:
        return None
    import polars as pl

    from dartlab.providers.dart.panel.text import panelTextRows, panelXmlTables

    # 연도별 지급보증 총액 best-effort — '우발부채' 섹션 표 셀 중 원화 금액 합.
    texts = panelTextRows(code)
    guaranteeRows: list[dict] = []
    if texts is not None and not texts.is_empty():
        sub = texts.filter(pl.col("sectionLeaf").str.contains("우발"))
        for period in {p for p in sub["period"].to_list()}:
            if not (period[:4].isdigit()):
                continue
            total = 0
            for t in panelXmlTables(code, sectionPattern="우발", period=period):
                for r in t[1:]:
                    for cell in r:
                        amt = _parseKrwAmount(cell)
                        if amt and amt > 1_000_000:  # 백만원 이상만(노이즈 컷)
                            total += amt
            if total > 0:
                guaranteeRows.append({"year": int(period[:4]), "totalGuaranteeAmount": total})
    guaranteeDf = pl.DataFrame(guaranteeRows) if guaranteeRows else None
    lawsuitDf = None
    if guaranteeDf is None and lawsuitDf is None:
        return None
    return SimpleNamespace(guaranteeDf=guaranteeDf, lawsuitDf=lawsuitDf)


def _fetchLatestEquity(company, *, basePeriod: str | None = None) -> int | None:
    """BS에서 최근 연도 자기자본(total_equity)을 추출. 실패 시 None."""
    try:
        parsed = toDictBySnakeId(company.select("BS", ["total_equity"]))
    except (AttributeError, ValueError, KeyError, TypeError):
        return None
    if parsed is None:
        return None
    bsData, periods = parsed
    yCols = annualColsFromPeriods(periods, basePeriod=basePeriod, maxYears=1)
    if not yCols:
        return None
    row = bsData.get("total_equity", {})
    val = row.get(yCols[-1])
    try:
        return int(val) if val is not None else None
    except (TypeError, ValueError):
        return None


# ── 법적 이벤트 리스크 ──


# ── 오너 집중도 ──


# "대표이사실", "대표이사 직속 TF" 는 부서 이름이라 대표이사가 아니다.
_CEO_WORD = r"(대표\s*이사|대표집행임원)(?!\s*(실|직속|보좌|비서))"
_CEO_RE = re.compile(_CEO_WORD)
_CEO_DUTY_HEAD_RE = re.compile(rf"^(각자\s*|공동\s*)?(CEO\b|{_CEO_WORD})", re.IGNORECASE)
_DUTY_SPLIT_RE = re.compile(r"[ㆍ·•,/;]|兼|\s겸\s")


def _isCeoRole(title: str, duty: str) -> bool:
    """직위·직명에 대표이사가 있거나, 담당업무의 한 항목이 대표이사로 시작하면 대표이사다.

    담당업무는 "ㆍ대표이사 (DS 부문 경영전반 총괄)", "DX부문장 兼 대표이사"처럼 항목이 여럿이라
    구분 기호로 나눈 항목의 앞머리를 본다. 주요경력 열은 보지 않는다("前 ○○ 대표이사"는 과거 경력이다).
    """
    if _CEO_RE.search(title or ""):
        return True
    return any(_CEO_DUTY_HEAD_RE.match(part.strip()) for part in _DUTY_SPLIT_RE.split(duty or ""))


def _annualYear(period) -> int | None:
    """사업보고서(Q4) 기간이면 그 연도, 아니면 None."""
    if period and str(period).endswith("Q4"):
        return int(str(period)[:4])
    return None


def _lastAnnualRcept(periods: list, rcepts: list) -> dict[int, str]:
    """연도별 사업보고서의 마지막 접수번호. 정정 공시가 여럿이면 가장 늦은 접수번호 하나다."""
    lastRcept: dict[int, str] = {}
    for per, rc in zip(periods, rcepts):
        year = _annualYear(per)
        if year is not None and rc and rc > lastRcept.get(year, ""):
            lastRcept[year] = rc
    return lastRcept


def _isExecutiveTable(headerCells: list[str]) -> bool:
    header = "".join(headerCells)
    return "성명" in header or "직위" in header or "직책" in header


def _tablePeople(table: list[list[str]], year: int) -> list[dict]:
    """임원 현황 표 하나의 개인 행. 성명·성별 열이 없는 표(겸직 현황, 변동 내역)는 빈 목록이다."""
    headerCells = table[0]
    if "성명" not in headerCells or "성별" not in headerCells:
        return []
    titleIdx = [i for i, h in enumerate(headerCells) if h in ("직위", "직명")]
    dutyIdx = [i for i, h in enumerate(headerCells) if h == "담당업무"]
    people: list[dict] = []
    for r in table[1:]:
        if not r or not r[0] or r[0] == "성명":
            continue
        title = " ".join(r[i] for i in titleIdx if i < len(r))
        duty = " ".join(r[i] for i in dutyIdx if i < len(r))
        people.append({"year": year, "name": r[0], "title": title, "duty": duty, "isCeo": _isCeoRole(title, duty)})
    return people


def _loadExecutiveDocs(company):
    """임원 현황. panel '임원 및 직원' 섹션의 표를 재건한다. 표 부재 None.

    executiveDf 는 모든 공시의 임원 표 행(name, cells)이다.
    individualDf 는 사업보고서(Q4) 임원 현황 표의 연도별 개인 행(year, name, title, duty, isCeo)이다.
    성별 열이 없는 표(다른 회사 겸직 현황, 임원 변동 내역)는 개인 현황이 아니라 빼고, 같은 해
    사업보고서가 정정으로 여럿이면 마지막 접수번호 하나만 쓴다. 겸직 표를 넣으면 다른 회사의
    대표이사 직위가 이 회사 대표이사로 잡힌다.
    """
    code = _getDartStockCode(company)
    if not code:
        return None
    import polars as pl

    from dartlab.providers.dart.panel.read import readLong
    from dartlab.providers.dart.panel.text import parsePanelXmlTables

    df = readLong(code, marketNs="kr")
    if df is None or df.is_empty():
        return None
    df = df.filter(pl.col("sectionLeaf").str.contains("임원 및 직원"))
    if df.is_empty():
        return None

    periods = df["period"].to_list() if "period" in df.columns else [None] * df.height
    rcepts = df["rceptNo"].to_list() if "rceptNo" in df.columns else [None] * df.height
    lastRcept = _lastAnnualRcept(periods, rcepts)

    rows: list[dict] = []
    people: list[dict] = []
    for per, rc, cr in zip(periods, rcepts, df["contentRaw"].to_list()):
        if not cr or "<TR" not in cr:
            continue
        year = _annualYear(per)
        isAnnual = year is not None and lastRcept.get(year) == rc
        for t in parsePanelXmlTables(cr):
            if not t or not _isExecutiveTable(t[0]):
                continue
            rows.extend({"name": r[0], "cells": " ".join(r[1:])} for r in t[1:] if r and r[0])
            if isAnnual:
                people.extend(_tablePeople(t, year))
    if not rows:
        return None
    individualDf = (
        pl.DataFrame(people)
        if people
        else pl.DataFrame(
            schema={"year": pl.Int64, "name": pl.Utf8, "title": pl.Utf8, "duty": pl.Utf8, "isCeo": pl.Boolean}
        )
    )
    return SimpleNamespace(executiveDf=pl.DataFrame(rows), individualDf=individualDf)


# ── 대표이사 교체 ──


CEO_TURNOVER_WINDOW_YEARS = 5


def _loadRelatedPartyTx(company):
    """특수관계자 거래 — providers.dart.panel.text.panelXmlTables(panel '특수관계자' 표) 재건. 표 부재 None."""
    code = _getDartStockCode(company)
    if not code:
        return None
    import polars as pl

    from dartlab.providers.dart.panel.text import panelXmlTables

    entities: list[dict] = []
    for t in panelXmlTables(code, sectionPattern="특수관계자"):
        for r in t[1:]:
            ent = (r[0] or "").strip() if r else ""
            if ent and ent not in ("기초", "기말", "소계", "합계", "구분"):
                entities.append({"entity": ent})
    if not entities:
        return None
    return SimpleNamespace(revenueTxDf=pl.DataFrame(entities), guaranteeDf=None)


# ── 특수관계자 거래 집중도 ──


RELATED_PARTY_PARSER_UNIT = 1_000_000  # 사업보고서 표준 단위(백만원) → 원


LEGAL_EVENT_WINDOW_YEARS = 3


# 분리된 깊이 분석 (BC re-export)
from dartlab.analysis.financial._governanceDeep import (  # noqa: E402, F401
    calcCEOTurnover,
    calcGovernanceFlags,
    calcLegalEventRisk,
    calcOwnerConcentration,
    calcRelatedPartyIntensity,
)
