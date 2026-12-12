"""사업보고서 '우발부채 등에 관한 사항' 절에서 회사가 제공한 채무보증 표를 읽어 원으로 환산한다.

채무보증 표는 회사마다 칸 순서와 단위가 달라, 금액 칸은 머리 글자로 찾고 단위는 표 바로 앞의
'(단위 : 천USD, 천MYR, 백만원)' 칸에서 원화 배율과 통화마다의 배율을 읽는다. 단위 칸이 없는 표는 같은
공시에서 앞서 읽은 단위 칸을 사용한다. 외화 금액은 그 공시 기말일의 한국은행 매매기준율(ECOS)로 원으로
환산하고, 통화나 단위를 찾지 못했거나 환율이 없는 줄은 금액에 넣지 않고 줄 수만 센다. 금융기관에서
제공받은 보증, 담보, 보증보험, 보증금 표는 회사가 진 채무보증이 아니라서 읽지 않는다. 연결 범위 안
회사끼리의 보증 표와, 지주회사가 연결 표 다음에 '주요 종속회사'로 다시 적은 표는 같은 보증이라 더하지
않는다. 같은 해의 분기·반기·사업보고서는 그해 마지막 공시 하나만 사용한다(잔액 기준).
"""

from __future__ import annotations

import logging
import re
from bisect import bisect_right
from datetime import date
from functools import lru_cache
from typing import Callable, NamedTuple

_log = logging.getLogger(__name__)

_MULT = {"십억": 10**9, "백만": 10**6, "천": 10**3, "억": 10**8, "조": 10**12}
_MULT_RE = "십억|백만|천|억|조"
# 단위 칸과 금액 칸에 나오는 통화 표기. 원은 KRW로 본다.
_CURRENCY_WORD = {
    "US$": "USD",
    "$": "USD",
    "달러": "USD",
    "미불": "USD",
    "미화": "USD",
    "엔": "JPY",
    "엔화": "JPY",
    "위안": "CNY",
    "위안화": "CNY",
    "유로": "EUR",
    "유로화": "EUR",
    "호주달러": "AUD",
    "호주불": "AUD",
    "캐나다달러": "CAD",
    "캐나다불": "CAD",
    "홍콩달러": "HKD",
    "싱가포르달러": "SGD",
    "싱가폴달러": "SGD",
    "뉴질랜드달러": "NZD",
    "대만달러": "TWD",
    "파운드": "GBP",
    "스위스프랑": "CHF",
    "인도네시아루피아": "IDR",
    "인도네시아루피": "IDR",
    "루피아": "IDR",
    "인도루피": "INR",
    "베트남동": "VND",
    "링깃": "MYR",
    "바트": "THB",
    "멕시코페소": "MXN",
    "필리핀페소": "PHP",
    "헤알": "BRL",
    "레알": "BRL",
    "포린트": "HUF",
    "즐로티": "PLN",
    "루블": "RUB",
    "원": "KRW",
    "원화": "KRW",
}
# 긴 이름부터 맞춘다('호주달러'가 '달러'보다 먼저).
_CURRENCY_RE = "|".join(re.escape(w) for w in sorted(_CURRENCY_WORD, key=len, reverse=True)) + "|[A-Z]{3}"
_CAPTION_RE = re.compile(r"\(([^()]{0,60}단위[^()]{0,60})\)|단위\s*[:：]\s*([^)\]\n<]{1,40})")
# 단위 칸의 낱말 하나: '천USD', '백만원', '천외화', '천단위'(외화 기본 배율), 'USD'.
_UNIT_TOKEN = re.compile(rf"^(?P<mult>{_MULT_RE})?(?P<unit>외화|단위|{_CURRENCY_RE})$")
# 금액 칸 하나: 통화, 숫자, 단위 접미사만 있는 칸('USD 9,822', '41,172백만', '1,000천원').
_AMOUNT_CELL = re.compile(
    rf"\(?(?P<pre>[A-Z]{{3}}|US\$|\$)?\)?\(?(?P<num>\d[\d,]*(?:\.\d+)?)\)?"
    rf"\(?(?P<mult>{_MULT_RE})?(?P<cur>{_CURRENCY_RE})?\)?"
)
_NOTE_MARK = re.compile(r"\((?:주|\*)\d*\)|\*+\d*|※")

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
_DATE_IN_HEAD = re.compile(r"(\d{4})[.\-/년]\s*(\d{1,2})")
# 기말이 아닌 칸. 마지막 칸 이름으로 보고, '증감내역(한도)/기말'처럼 위 칸 이름의 증감은 보지 않는다.
_OLD_COLUMN = re.compile(r"기초|전기|전반기|전분기|증가|감소|증감")
_OLD_PARENT = re.compile(r"기초|전기|전반기|전분기")
_FX_STALE_DAYS = 45

FxRate = Callable[[str, str], "float | None"]


class _Units(NamedTuple):
    """단위 칸에서 읽은 배율. won은 원화 배율, fx는 통화마다의 배율, fxDefault는 나머지 외화의 배율."""

    won: int | None
    fx: dict[str, int]
    fxDefault: int | None

    def single(self) -> str | None:
        """원화 단위가 없고 외화가 하나만 적힌 단위 칸('천US$', '천달러')의 그 통화."""
        return next(iter(self.fx)) if self.won is None and len(self.fx) == 1 else None

    def scale(self, currency: str) -> int | None:
        """그 통화 금액의 배율. 원화는 원화 배율, 외화는 그 통화 배율이고 없으면 외화 기본 배율이다."""
        return self.won if currency == "KRW" else self.fx.get(currency, self.fxDefault)


_NO_UNITS = _Units(None, {}, None)


def _currencyCode(text: str | None) -> str | None:
    """'USD', 'US$', '달러', '원' 같은 통화 표기를 통화코드로 바꾼다. 통화 표기가 아니면 None."""
    s = _CURRENCY_WORD.get(_norm(text), _norm(text))
    return s if re.fullmatch(r"[A-Z]{3}", s) else None


def _captionUnits(caption: str | None) -> _Units:
    """단위 칸에서 원화와 외화 배율을 읽는다.

    '(단위 : 천USD, 천원)'은 원화 1,000, USD 1,000이다. '(원화단위: 백만원, 외화단위: 천단위)'와 '(단위: 천외화)'의
    천은 모든 외화의 배율이고, '(단위: 천원,USD,HUF)'처럼 낱말마다 앞의 배율을 따로 읽는다. '원화 단위'처럼
    띄어 쓴 머리와 '천호주불'처럼 한글로 적은 통화도 읽는다. 적힌 외화의 배율이 모두 같으면 적히지 않은
    외화('천USD, 천SAR 등')도 그 배율로 본다.
    """
    won, fx, default = None, {}, None
    for m in _CAPTION_RE.finditer(caption or ""):
        part = re.sub(r"\s*[:：]\s*", ":", m.group(1) or m.group(2) or "")
        part = re.sub(rf"({_MULT_RE})\s+", r"\1", part)
        part = re.sub(r"\s+(?=단위)", "", part)  # '원화 단위:백만원'을 한 낱말로 읽는다
        for token in re.split(r"[,/;·\s]+", part):
            prefix, body = re.match(r"^(?:([가-힣]*)단위:)?(.*)$", token).groups()
            if body in _MULT and prefix in ("원화", "외화"):  # '원화단위: 백만', '외화단위: 천'
                if prefix == "원화" and won is None:
                    won = _MULT[body]
                elif prefix == "외화" and default is None:
                    default = _MULT[body]
                continue
            t = _UNIT_TOKEN.match(body)
            if t is None:
                continue
            scale = _MULT.get(t["mult"] or "", 1)
            unit = t["unit"]
            if unit in ("외화", "단위"):
                if t["mult"] and default is None:
                    default = scale
                continue
            code = _currencyCode(unit)
            if code == "KRW":
                won = won if won is not None else scale
            elif code:
                fx.setdefault(code, scale)
    if default is None and fx and len(set(fx.values())) == 1:
        default = next(iter(fx.values()))
    return _Units(won, fx, default)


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
    """금액 칸의 우선순위. 보증금액(0) > 보증한도·거래내역(1) > 한도(2) > 금액(3) > 실행·사용·잔액(4).

    보증한도와 보증금액 칸이 함께 있으면 회사가 실제로 보증한 보증금액만 사용한다. PF 표의
    '보증한도(전체)'는 사업 전체의 대출 한도라 회사 부담분이 아니다. 채무보증 표의 '거래내역'·'증감내역'
    기말 칸은 보증한 금액이고 그 옆 '채무금액'은 보증받은 회사의 차입 금액이라 거래내역을 먼저 사용한다.
    금액 칸이 아니면 None.
    """
    if re.search(r"기간|일$|일/|율|률|통화|관계|내용|목적|비고|채권자|기관|종류|사항|책임준공", name):
        return None
    if re.search(r"실행|사용|잔액|채무금액|대출", name) and "보증금액(잔액)" not in name:
        return 4
    if "보증" in name and "한도" in name:
        return 1
    if "보증" in name and "금액" in name:
        return 0
    if re.search(r"거래내역|증감내역", name):
        return 1
    if "한도" in name:
        return 2
    if "금액" in name:
        return 3
    return None


def _isOldColumn(name: str) -> bool:
    *parents, last = name.split("/")
    return bool(_OLD_COLUMN.search(last) or any(_OLD_PARENT.search(p) for p in parents))


def _latestColumns(names: list[str], cols: list[int]) -> list[int]:
    """기초·전기말·증감 칸을 빼고, 날짜가 적힌 칸은 가장 최근 날짜만 남긴다."""
    kept = [i for i in cols if not _isOldColumn(names[i])] or cols
    dated = {i: _DATE_IN_HEAD.search(names[i]) for i in kept}
    if any(dated.values()):
        latest = max((int(m.group(1)), int(m.group(2))) for m in dated.values() if m)
        kept = [i for i in kept if dated[i] and (int(dated[i].group(1)), int(dated[i].group(2))) == latest]
    won = [i for i in kept if "원화" in names[i]]
    if won:
        return won
    return [i for i in kept if "외화" not in names[i]] or kept


def _amountColumns(names: list[str]) -> list[int]:
    """합산할 금액 칸. 가장 우선하는 종류의 기말 칸만 고르고, 국내·해외처럼 이름이 다른 칸은 함께 더한다.

    같은 종류에 '채무잔액'과 '채무보증잔액'이 함께 있으면 보증 칸만 사용한다(같은 보증을 두 번 더하지 않는다).
    """
    ranked = [(r, i) for i, n in enumerate(names) if (r := _amountRank(n)) is not None]
    if not ranked:
        return []
    best = min(r for r, _ in ranked)
    cols = [i for r, i in ranked if r == best]
    cols = [i for i in cols if "보증" in names[i]] or cols
    return _latestColumns(names, cols)


def _rowCurrency(row: list[str], names: list[str], col: int) -> str | None:
    """그 줄의 통화. 금액 칸과 위 칸 이름이 같은 '통화' 칸, 다른 '통화'·'환종' 칸, 같은 이름 칸 왼쪽의 통화 글자 순서로 읽는다."""
    parent = names[col].split("/")[0]
    currencyCols = [i for i, n in enumerate(names) if re.search(r"통화|환종", n)]
    currencyCols.sort(key=lambda i: names[i].split("/")[0] != parent)
    for i in currencyCols:
        if i < len(row) and (code := _currencyCode(row[i])):
            return code
    for i in range(col - 1, -1, -1):
        if names[i].split("/")[0] != parent:
            break
        if i < len(row) and (code := _currencyCode(row[i])):
            return code
    return None


def _parseAmount(cell: str | None) -> tuple[float, str | None, int | None, bool] | None:
    """금액 칸을 (숫자, 칸에 적힌 통화, 칸에 적힌 배율, 통화 없이 배율만 적힘)으로 읽는다. 금액 칸이 아니면 None."""
    s = _NOTE_MARK.sub("", _norm(cell))
    m = _AMOUNT_CELL.fullmatch(s)
    if m is None:
        return None
    value = float(m["num"].replace(",", ""))
    currency = _currencyCode(m["pre"] or m["cur"])
    if m["mult"]:
        return value, currency, _MULT[m["mult"]], m["cur"] is None and m["pre"] is None
    return value, currency, 1 if m["cur"] == "원" else None, False


def _cellWon(
    cell: str, units: _Units, rowCurrency: str | None, wonColumn: bool, rate: Callable[[str], float | None]
) -> tuple[int | None, bool]:
    """금액 칸 하나를 원으로 환산한다. 돌려주는 값은 (원 금액, 환산하지 못한 금액 여부).

    통화는 칸의 통화 글자, 줄의 통화 칸, 단위 칸 순서로 정한다. '41,172백만'처럼 통화 없이 배율만 적힌 칸은
    원화다. 단위 칸에 원화 단위가 없고 외화가 하나만 적혀 있으면('천US$') 통화가 없는 줄은 그 외화다.
    """
    parsed = _parseAmount(cell)
    if parsed is None or parsed[0] == 0:
        return None, False
    value, cellCurrency, explicit, bareMult = parsed
    if wonColumn:
        currency = "KRW"
    else:
        currency = cellCurrency or rowCurrency
        if currency is None:
            currency = "KRW" if bareMult or units.won is not None else units.single()
    if currency is None:
        return None, True
    scale = explicit or units.scale(currency)
    if scale is None:
        return None, True
    if currency == "KRW":
        return int(round(value * scale)), False
    perUnit = rate(currency)
    if perUnit is None:
        return None, True
    return int(round(value * scale * perUnit)), False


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


def _guaranteeTableTotal(
    table: list[list[str]],
    caption: str | None,
    rate: Callable[[str], float | None] | None = None,
    fallbackCaption: str | None = None,
) -> tuple[int, int, int] | None:
    """채무보증 표 하나의 (원 금액 합계, 환산한 줄 수, 환산하지 못한 줄 수). 채무보증 표가 아니면 None.

    ``rate`` 는 통화코드를 받아 1단위당 원 환율을 돌려준다(없으면 외화 줄은 환산하지 못한 줄이다).
    ``caption`` 에서 단위를 읽지 못하면 ``fallbackCaption`` (같은 공시에서 앞서 읽은 단위 칸)을 사용한다.
    """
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
    units = _captionUnits(caption)
    if units == _NO_UNITS:
        units = _captionUnits(fallbackCaption)
    rate = rate or (lambda _currency: None)
    total, lines, unconverted = 0, 0, 0
    for row in table[headRows:]:
        if _isTotalRow(row):
            continue
        rowWon, rowUnconverted = 0, False
        for col in cols:
            if col >= len(row):
                continue
            won, missed = _cellWon(row[col], units, _rowCurrency(row, names, col), "원화" in names[col], rate)
            rowWon += won or 0
            rowUnconverted = rowUnconverted or missed
        if rowWon:
            total += rowWon
            lines += 1
        elif rowUnconverted:
            unconverted += 1
    return total, lines, unconverted


def _periodEnd(period: str) -> date:
    """'2026Q3' 같은 공시 기간의 기말일. 분기가 없으면 12월 31일이다."""
    quarter = re.search(r"Q([1-4])", period)
    month = 3 * int(quarter.group(1)) if quarter else 12
    return date(int(period[:4]), month, 30 if month in (6, 9) else 31)


@lru_cache(maxsize=1)
def _ecosFxSeries() -> dict[str, tuple[list[date], list[float]]]:
    """ECOS 관측값에서 통화마다 (관측일, 1단위당 원) 목록을 읽는다. 읽지 못하면 빈 dict(외화 줄은 환산하지 않는다)."""
    try:
        import polars as pl

        from dartlab.core.dataLoader import loadData
        from dartlab.gather.ecos.catalog import fxSeries

        series = fxSeries()
        byId = {seriesId: (currency, per) for currency, (seriesId, per) in series.items()}
        df = loadData(
            "observations",
            category="macroEcos",
            columns=["seriesId", "date", "value"],
            predicate=pl.col("seriesId").is_in(list(byId)),
        )
        df = df.with_columns(pl.col("date").cast(pl.Date)).drop_nulls(["date", "value"]).sort("seriesId", "date")
    except Exception as exc:  # 환율이 없어도 원화 줄은 계산한다
        _log.warning("ECOS 환율을 읽지 못해 외화 채무보증을 환산하지 않음: %s: %s", type(exc).__name__, exc)
        return {}
    out: dict[str, tuple[list[date], list[float]]] = {}
    for (seriesId,), part in df.group_by("seriesId", maintain_order=True):
        currency, per = byId[seriesId]
        out[currency] = (part["date"].to_list(), [v / per for v in part["value"].to_list()])
    return out


def ecosFxRate(currency: str, period: str) -> float | None:
    """그 공시 기간 기말일 이전의 마지막 매매기준율(1단위당 원). 45일 넘게 앞선 값밖에 없으면 None."""
    found = _ecosFxSeries().get(currency)
    if not found:
        return None
    dates, values = found
    end = _periodEnd(period)
    i = bisect_right(dates, end) - 1
    if i < 0 or (end - dates[i]).days > _FX_STALE_DAYS:
        return None
    return values[i]


def guaranteeTotals(texts, fxRate: FxRate | None = None) -> list[dict]:
    """panel 본문 칸(panelTextRows)에서 연도마다 마지막 공시의 채무보증 합계를 만든다.

    Args:
        texts: panelTextRows 결과.
        fxRate: (통화코드, 공시 기간)을 받아 1단위당 원 환율을 돌려주는 함수. 기본은 ECOS 매매기준율(``ecosFxRate``).

    Returns:
        연도별 dict 목록. ``year``, ``period``, ``totalGuaranteeAmount``(원, 환산한 금액이 없으면 None),
        ``lineCount``(원으로 환산한 보증 줄 수), ``unconvertedLineCount``(통화·단위·환율을 찾지 못해 환산하지 못한 줄 수).
        채무보증 표가 없는 해는 넣지 않는다. 다만 가장 최근 해에 표가 없고 이전 해에 표가 있었으면 그해를
        금액 None, 줄 수 0으로 넣어, 오래된 해의 금액이 최신 값으로 쓰이지 않게 한다.
    """
    import polars as pl

    from dartlab.providers.dart.panel.text import parsePanelXmlTables

    if texts is None or texts.is_empty():
        return []
    fxRate = fxRate or ecosFxRate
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
        rate = lambda currency, _period=period: fxRate(currency, _period)  # noqa: E731
        caption, lastCaption, heading = None, None, ""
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
                result = (
                    _guaranteeTableTotal(table, caption, rate, lastCaption) if _readsHeading(heading, caption) else None
                )
                if _captionUnits(caption) != _NO_UNITS:
                    lastCaption = caption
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
