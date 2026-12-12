"""사업보고서 '제재 등과 관련된 사항' 절의 표를 제재 행으로 읽고, 공시 금액 칸을 원으로 환산한다.

제재 표는 회사와 공시마다 칸 순서와 금액 단위가 달라, 칸 위치는 머리 글자로 찾고 단위는 표 바로 앞의
'(단위 : 백만원)' 칸에서 읽는다. 우발부채 절의 채무보증 표는 ``_guaranteeTable`` 이 따로 읽는다.
"""

from __future__ import annotations

import re

_KRW_UNIT = {"백만원": 1_000_000, "백만": 1_000_000, "억원": 100_000_000, "억": 100_000_000, "천원": 1_000}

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


def _parseKrwAmount(cell: str | None) -> int | None:
    """제재/보증 금액 셀 → 원 단위 int. 외화(USD/UZS 등)·'-'·비숫자는 None."""
    if not cell:
        return None
    s = cell.strip()
    if s in ("-", ""):
        return None
    if re.search(r"[A-Za-z]", s):  # 외화 표기(USD/UZS/JPY ...)는 환율 없이 환산하지 않는다.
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


def _sanctionRows(texts) -> list[dict]:
    """panel 본문 칸(panelTextRows)에서 제재 절의 표를 읽어 중복 없는 제재 행 목록을 만든다.

    금액 단위는 표 머리가 아니라 바로 앞의 1줄짜리 '(단위 : 백만원)' 칸에 적혀 있어, 절의 칸을
    공시마다 차례대로 읽으며 마지막 단위를 다음 제재 표에 적용한다. 같은 제재가 분기·반기·
    사업보고서마다 다시 적혀 반복되므로, 최근 공시부터 읽어 날짜(숫자 8자리)·제재기관·대상자(공백,
    '종속회사', '㈜' 표기 제거)가 같은 행은 한 건으로 남긴다. 조치 문구는 보고서마다 조금씩 달라
    ('시정명령사안'과 '시정명령') 기준에 넣지 않는다.
    """
    import polars as pl

    from dartlab.providers.dart.panel.text import parsePanelXmlTables
    from dartlab.providers.dart.parse.amount import detectUnitScale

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
    return rows
