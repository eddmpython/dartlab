"""사업보고서 '우발부채 등에 관한 사항' 절에서 회사가 제공한 채무보증 표를 읽어 원으로 환산한다.

채무보증 표는 회사마다 칸 순서와 단위가 달라, 금액 칸은 머리 글자로 찾고 단위는 표 바로 앞의
'(단위 : 천USD, 천MYR, 천원)' 칸에서 원화 단위만 읽는다. 외화로만 적힌 금액과 표 앞에 단위가 없는
금액은 환율이나 단위를 추정하지 않고 줄 수만 센다. 금융기관에서 제공받은 보증, 담보, 보증보험, 보증금 표는 회사가 진 채무보증이
아니라서 읽지 않는다. 연결 범위 안 회사끼리의 보증 표와, 지주회사가 연결 표 다음에 '주요 종속회사'로
다시 적은 표는 같은 보증이라 더하지 않는다. 같은 해의 분기·반기·사업보고서는 그해 마지막 공시 하나만
사용한다(잔액 기준).
"""

from __future__ import annotations

import re

_WON_SCALE = {"십억원": 10**9, "백만원": 10**6, "천원": 10**3, "억원": 10**8, "조원": 10**12, "원": 1}
# '원화단위'의 원, '원고'의 원은 단위가 아니다. 단위 뒤에는 쉼표·괄호·빗금이 오거나 글이 끝난다.
_WON_UNIT_RE = re.compile(r"(십억|백만|천|억|조)?원(?=$|[,)/;\]])")
_CAPTION_RE = re.compile(r"\(([^()]{0,60}단위[^()]{0,60})\)|단위\s*[:：]\s*([^)\]\n<]{1,40})")

# 머리에 보증 칸이 있어도 회사가 진 채무보증이 아닌 표(담보, 보증보험, 보증금, 사용이 제한된 예금).
_NOT_GUARANTEE_HEAD = re.compile(r"담보|보험가입처|보증보험|사용제한|보증금(?!액)")
# 보증을 받은 쪽(피보증인)을 적는 칸. 이 칸이 없는 표는 보증한 회사가 아니라 받은 보증이나 요약 표다.
_BENEFICIARY_HEAD = re.compile(r"피보증|제공받은|채무자|법인명|상대방|회사명|보증받")
# 표 앞 글이 '금융기관으로부터 제공받고 있는 지급보증'처럼 받은 보증을 말하면 읽지 않는다.
_RECEIVED_HEADING = re.compile(
    r"로부터\s*(제공\s*)?받|제공\s*받고|받은\s*(지급|채무)\s*보증|받고\s*있는\s*(지급|채무)?\s*보증"
)
# '<연결실체 내 회사간 현황>'처럼 연결 범위 안의 회사끼리 선 보증. 연결 재무제표에서 이미 부채로 잡혀 더하지 않는다.
_INTRA_GROUP = re.compile(
    r"연결\s*(실체|회사|기업|대상)\s*(내|간|상호)|종속\s*(기업|회사)\s*간|회사\s*간\s*(현황|보증|채무보증)"
)
# 지주회사는 연결 표 다음에 '[주요 종속회사] ■ 회사명'으로 종속회사 표를 다시 적어, 이 머리부터는 같은 보증이다.
_SUBSIDIARY_PART = re.compile(r"주요\s*종속\s*(회사|기업)")
# 같은 보증을 '1) 당분기말', '2) 전기말' 표로 두 번 적는 회사가 있어, 표 앞 글의 마지막 시점이 전기면 읽지 않는다.
_PERIOD_WORD = re.compile(r"(당|전)\s*(?:분기|반기|기|년도|년)\s*말|[<\[(]\s*(당|전)\s*(?:분기|반기|기)\s*[>\])]")
# '합계', '총합계', '계(USD)', '단독사업 계', '정비사업 계(단독 사업+컨소시엄 사업)'처럼 합계를 적은 줄.
# '㈜신세계'처럼 계로 끝나는 회사 이름은 뺀다.
_TOTAL_CELL = re.compile(r"^(합계|총계|소계|계)(\(|$)|(합계|총계|소계)(\(.*\))?$")
_TOTAL_SUFFIX = re.compile(r"\s계(\(.*\))?$")
_CURRENCY_CELL = re.compile(r"^(?:[A-Z]{3}|US\$|\$)$")
_DATE_IN_HEAD = re.compile(r"(\d{4})[.\-/년]\s*(\d{1,2})")
_OLD_COLUMN = re.compile(r"기초|전기|전반기|전분기|증가|감소|증감")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _wonScale(caption: str | None) -> int | None:
    """단위 칸에서 원화 금액의 배율을 읽는다. '(단위 : 천USD, 천원)'은 1,000, 원화 단위가 없으면 None."""
    if not caption:
        return None
    for m in _CAPTION_RE.finditer(caption):
        part = m.group(1) or m.group(2) or ""
        won = _WON_UNIT_RE.search(re.sub(r"\s", "", part))
        if won:
            return _WON_SCALE[won.group(0)]
    return None


def _captionOf(text: str) -> str | None:
    """글 칸에 '단위' 표기가 있으면 그 글을 단위 칸으로 돌려준다."""
    return text if "단위" in text else None


def _norm(cell: str | None) -> str:
    return re.sub(r"\s", "", cell or "")


def _headerRows(table: list[list[str]]) -> int:
    """머리 행 수. 위아래로 합친 머리 칸은 첫 칸이 같은 글로 채워져 있어, 첫 칸이 같은 행까지 머리로 본다."""
    first = _norm(table[0][0]) if table[0] else ""
    n = 1
    while n < min(3, len(table) - 1) and table[n] and _norm(table[n][0]) == first:
        n += 1
    return n


def _columnNames(table: list[list[str]], headRows: int) -> list[str]:
    """머리 행의 칸 이름을 위아래로 이어 붙인다('보증한도/원화금액')."""
    names = []
    for i in range(len(table[0])):
        parts: list[str] = []
        for r in range(headRows):
            cell = _norm(table[r][i] if i < len(table[r]) else "")
            if cell and cell not in parts:
                parts.append(cell)
        names.append("/".join(parts))
    return names


def _amountRank(name: str) -> int | None:
    """금액 칸의 우선순위. 보증금액(0) > 보증한도(1) > 한도(2) > 금액(3) > 실행·사용·잔액(4). 금액 칸이 아니면 None.

    보증한도와 보증금액 칸이 함께 있으면 회사가 실제로 보증한 보증금액만 사용한다. PF 표의
    '보증한도(전체)'는 사업 전체의 대출 한도라 회사 부담분이 아니다.
    """
    if re.search(r"기간|일$|일/|율|률|통화|관계|내용|목적|비고|채권자|기관|종류|사항|책임준공", name):
        return None
    if re.search(r"실행|사용|잔액|채무금액|대출", name) and "보증금액(잔액)" not in name:
        return 4
    if "보증" in name and "한도" in name:
        return 1
    if "보증" in name and "금액" in name:
        return 0
    if "한도" in name:
        return 2
    if "금액" in name:
        return 3
    return None


def _latestColumns(names: list[str], cols: list[int]) -> list[int]:
    """기초·전기말·증감 칸을 빼고, 날짜가 적힌 칸은 가장 최근 날짜만 남긴다."""
    kept = [i for i in cols if not _OLD_COLUMN.search(names[i])] or cols
    dated = {i: _DATE_IN_HEAD.search(names[i]) for i in kept}
    if any(dated.values()):
        latest = max((int(m.group(1)), int(m.group(2))) for m in dated.values() if m)
        kept = [i for i in kept if dated[i] and (int(dated[i].group(1)), int(dated[i].group(2))) == latest]
    won = [i for i in kept if "원화" in names[i]]
    if won:
        return won
    return [i for i in kept if "외화" not in names[i]] or kept


def _amountColumns(names: list[str]) -> list[int]:
    """합산할 금액 칸. 가장 우선하는 종류의 기말 칸만 고르고, 국내·해외처럼 이름이 다른 칸은 함께 더한다."""
    ranked = [(r, i) for i, n in enumerate(names) if (r := _amountRank(n)) is not None]
    if not ranked:
        return []
    best = min(r for r, _ in ranked)
    return _latestColumns(names, [i for r, i in ranked if r == best])


def _rowCurrency(row: list[str], names: list[str], col: int) -> str | None:
    """그 줄의 통화. '통화' 칸이나 같은 이름 칸 왼쪽의 통화 글자(USD 40,000)를 읽는다."""
    for i, n in enumerate(names):
        if re.search(r"통화|환종", n) and i < len(row) and _CURRENCY_CELL.match(row[i].strip()):
            return row[i].strip()
    for i in range(col - 1, -1, -1):
        if names[i].split("/")[0] != names[col].split("/")[0]:
            break
        if i < len(row) and _CURRENCY_CELL.match(row[i].strip()):
            return row[i].strip()
    return None


def _cellWon(cell: str, scale: int | None, currency: str | None, wonColumn: bool) -> tuple[int | None, bool]:
    """금액 칸 하나를 원으로 환산한다. 돌려주는 값은 (원 금액, 환산하지 못한 외화·단위 미상 금액 여부)."""
    s = (cell or "").strip()
    m = _NUMBER.search(s)
    if m is None or s in ("-", "0"):
        return None, False
    value = float(m.group().replace(",", ""))
    if value == 0:
        return None, False
    explicit = _WON_UNIT_RE.search(_norm(s))
    if explicit:
        return int(round(value * _WON_SCALE[explicit.group(0)])), False
    foreign = re.search(r"[A-Za-z$]", s) and "KRW" not in s
    if not wonColumn and (foreign or (currency and currency != "KRW")):
        return None, True
    if scale is None:
        return None, True
    return int(round(value * scale)), False


def _readsHeading(heading: str, caption: str | None = None) -> bool:
    """표 앞 글로 그 표를 읽을지 정한다. 받은 보증, 연결 범위 안 회사끼리의 보증, 전기말 표는 읽지 않는다.

    시점은 표 바로 앞 문장에서만 보고, '(전기말 170,350백만원)'처럼 숫자를 비교한 괄호는 지운다.
    '당분기말과 전기말 현재'처럼 두 시점을 함께 적은 표는 읽고 기말 칸은 ``_latestColumns`` 가 고른다.
    """
    if _RECEIVED_HEADING.search(heading) or _INTRA_GROUP.search(f"{heading} {caption or ''}"):
        return False
    sentences = [s for s in re.split(r"(?<=[다음함임])\.", heading) if s.strip()]
    last = re.sub(r"\([^()]*\d[^()]*\)", "", sentences[-1]) if sentences else ""
    words = _PERIOD_WORD.findall(last)
    return not words or any("당" in w for w in words)


def _isTotalRow(row: list[str]) -> bool:
    """합계 줄인지 본다. 앞 칸 3개가 같은 글로 합쳐진 줄이 '계'로 끝나면('단독사업계') 합계 줄이다."""
    if any(_TOTAL_CELL.search(_norm(c)) or _TOTAL_SUFFIX.search((c or "").strip()) for c in row[:3]):
        return True
    first = _norm(row[0]) if row else ""
    merged = len(row) >= 3 and first and first == _norm(row[1]) == _norm(row[2])
    return bool(merged and re.search(r"계(\(.*\))?$", first))


def _guaranteeTableTotal(table: list[list[str]], caption: str | None) -> tuple[int, int, int] | None:
    """채무보증 표 하나의 (원 금액 합계, 환산한 줄 수, 환산하지 못한 줄 수). 채무보증 표가 아니면 None."""
    if table and all("단위" in (c or "") for c in table[0] if c):
        caption, table = " ".join(table[0]), table[1:]
    if len(table) < 2:
        return None
    headRows = _headerRows(table)
    names = _columnNames(table, headRows)
    head = "".join(names)
    if "보증" not in head or _NOT_GUARANTEE_HEAD.search(head) or not _BENEFICIARY_HEAD.search(head):
        return None
    cols = _amountColumns(names)
    if not cols:
        return None
    scale = _wonScale(caption)
    total, lines, unconverted = 0, 0, 0
    for row in table[headRows:]:
        if _isTotalRow(row):
            continue
        rowWon, rowForeign = 0, False
        for col in cols:
            if col >= len(row):
                continue
            won, foreign = _cellWon(row[col], scale, _rowCurrency(row, names, col), "원화" in names[col])
            rowWon += won or 0
            rowForeign = rowForeign or foreign
        if rowWon:
            total += rowWon
            lines += 1
        elif rowForeign:
            unconverted += 1
    return total, lines, unconverted


def guaranteeTotals(texts) -> list[dict]:
    """panel 본문 칸(panelTextRows)에서 연도마다 마지막 공시의 채무보증 합계를 만든다.

    Returns:
        연도별 dict 목록. ``year``, ``period``, ``totalGuaranteeAmount``(원, 환산한 금액이 없으면 None),
        ``lineCount``(원으로 환산한 보증 줄 수), ``unconvertedLineCount``(외화이거나 단위를 찾지 못해 환산하지 못한 줄 수).
        채무보증 표가 없는 해는 넣지 않는다. 다만 가장 최근 해에 표가 없고 이전 해에 표가 있었으면 그해를
        금액 None, 줄 수 0으로 넣어, 오래된 해의 금액이 최신 값으로 쓰이지 않게 한다.
    """
    import polars as pl

    from dartlab.providers.dart.panel.text import parsePanelXmlTables

    if texts is None or texts.is_empty():
        return []
    sub = texts.filter(pl.col("sectionLeaf").str.contains("우발"))
    lastPeriod: dict[int, str] = {}
    for period in sub["period"].unique().to_list():
        if period and period[:4].isdigit():
            year = int(period[:4])
            lastPeriod[year] = max(lastPeriod.get(year, period), period)

    rows = []
    for year, period in sorted(lastPeriod.items()):
        blocks = sub.filter(pl.col("period") == period)
        if "rceptNo" in blocks.columns:
            blocks = blocks.filter(pl.col("rceptNo") == blocks["rceptNo"].max())
        if "blockOrder" in blocks.columns:
            blocks = blocks.sort("blockOrder")
        caption, heading = None, ""
        total, lines, unconverted, found = 0, 0, 0, False
        for block in blocks.iter_rows(named=True):
            raw = block.get("contentRaw") or ""
            tables = parsePanelXmlTables(raw) if "<TR" in raw else []
            if not tables:
                text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw)).strip()
                if found and _SUBSIDIARY_PART.search(text):
                    break
                caption = _captionOf(text) or caption
                if "단위" not in text or len(text) > 80:
                    heading = text[-120:]
                continue
            for table in tables:
                result = _guaranteeTableTotal(table, caption) if _readsHeading(heading, caption) else None
                caption = None
                if result is None:
                    continue
                found = True
                total += result[0]
                lines += result[1]
                unconverted += result[2]
        if found and (lines or unconverted):
            rows.append(
                {
                    "year": year,
                    "period": period,
                    "totalGuaranteeAmount": total if lines else None,
                    "lineCount": lines,
                    "unconvertedLineCount": unconverted,
                }
            )
    latestYear = max(lastPeriod, default=None)
    if rows and rows[-1]["year"] != latestYear:
        rows.append(
            {
                "year": latestYear,
                "period": lastPeriod[latestYear],
                "totalGuaranteeAmount": None,
                "lineCount": 0,
                "unconvertedLineCount": 0,
            }
        )
    return rows
