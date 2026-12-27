"""지배주주 기준 가치평가 입력.

연결 재무제표의 순이익과 자본총계에는 비지배지분 몫이 들어 있다. 주당 가치는 지배기업
주주의 몫이라 RIM, 상대가치(PER, PBR), DCF 지분가치는 지배주주 순이익과 지배주주 자본을
써야 한다. 자회사 지분율이 낮은 회사(예: CJ제일제당의 CJ대한통운 지분 40%대)는 연결 기준으로
계산하면 주당 가치가 크게 부풀어 오른다.

공시마다 지배주주 순이익 계정 이름이 갈라져 있다(사업보고서의 '당기순이익'과 분기보고서의
'분기순이익'이 다른 snakeId로 들어온다). 이 모듈은 이름이 다른 행을 열마다 합쳐 한 행으로
읽고, 그래도 없는 열은 순이익에서 비지배 순이익을 빼거나 자본 비율로 나눈다.
"""

from __future__ import annotations

from dartlab.core.utils.extract import getAnnualValues, getLatest

PARENT_PROFIT = "profit_attributable_to_owners_of_parent"
NCI_PROFIT = "profit_attributable_to_noncontrolling_interests"

# 앞의 것이 먼저다. 정식 이름 다음은 계정 매핑에서 이름이 붙어 버린 같은 뜻의 행이다.
_PARENT_PROFIT_KEYS = (
    PARENT_PROFIT,
    "net_incomenet_loss_for_the_year_attributable_toowners_of_parent_equity",
    "net_incomenet_loss_for_the_year_attributable_toowners_of_parent_equityconsol",
    "net_profitowners_of_parent_equity",
)
_PARENT_CONTINUING = "profit_from_continuing_operations_attributable_to_owners_of_parent"
_PARENT_DISCONTINUED = "profit_from_discontinued_operations_attributable_to_owners_of_parent"
_NCI_PROFIT_KEYS = (
    NCI_PROFIT,
    "net_incomenet_loss_for_the_year_attributable_tononcontrolling_interests_equity",
    "net_incomenet_loss_from_noncontrolling_interests_equity",
)
_NET_PROFIT_KEYS = ("net_profit", "net_income")


def _width(rows: dict, keys: tuple[str, ...]) -> int:
    return max((len(rows.get(k) or []) for k in keys), default=0)


def _firstPerColumn(rows: dict, keys: tuple[str, ...], width: int) -> list[float | None]:
    """열마다 keys 순서로 처음 나온 값."""
    out: list[float | None] = []
    for i in range(width):
        value = None
        for key in keys:
            vals = rows.get(key) or []
            if i < len(vals) and vals[i] is not None:
                value = vals[i]
                break
        out.append(value)
    return out


def parentProfitRow(isRows: dict) -> list[float | None] | None:
    """손익계산서 행 사전에서 열마다 지배주주 순이익.

    1. 지배주주 순이익 행(이름이 갈라진 행 포함)의 값.
    2. 없으면 계속영업과 중단영업의 지배주주 몫의 합.
    3. 없으면 순이익에서 비지배 순이익을 뺀 값.
    셋 다 없는 열은 None 이다. 지배주주 순이익 행이 하나도 없으면 None 을 낸다.
    """
    if not isinstance(isRows, dict):
        return None
    keys = _PARENT_PROFIT_KEYS + (_PARENT_CONTINUING, _PARENT_DISCONTINUED) + _NCI_PROFIT_KEYS
    width = _width(isRows, keys + _NET_PROFIT_KEYS)
    if width == 0 or not any(isRows.get(k) for k in keys):
        return None
    direct = _firstPerColumn(isRows, _PARENT_PROFIT_KEYS, width)
    cont = _firstPerColumn(isRows, (_PARENT_CONTINUING,), width)
    disc = _firstPerColumn(isRows, (_PARENT_DISCONTINUED,), width)
    nci = _firstPerColumn(isRows, _NCI_PROFIT_KEYS, width)
    net = _firstPerColumn(isRows, _NET_PROFIT_KEYS, width)
    out: list[float | None] = []
    for parent, continuing, discontinued, profit, minority in zip(direct, cont, disc, net, nci, strict=True):
        if parent is not None:
            out.append(parent)
        elif continuing is not None:
            out.append(continuing + (discontinued or 0))
        elif profit is not None and minority is not None:
            out.append(profit - minority)
        else:
            out.append(None)
    if all(v is None for v in out):
        return None
    return out


def fillParentProfit(series: dict | None) -> None:
    """series["IS"] 에 지배주주 순이익 정식 행을 채운다(제자리 변경).

    분기 시계열에 먼저 채워야 최근 4분기 합(TTM)이 분기마다 다른 이름의 행을 합칠 수 있다.
    """
    if not isinstance(series, dict):
        return
    rows = series.get("IS")
    if not isinstance(rows, dict):
        return
    row = parentProfitRow(rows)
    if row is not None:
        rows[PARENT_PROFIT] = row


def _netProfitValues(series: dict) -> list[float | None]:
    """열마다 연결 순이익. 열마다 net_profit 을 먼저 읽고 비었으면 net_income 을 읽는다.

    공시마다 순이익 행 이름이 갈라져 있다. 현대자동차 분기 시계열은 2분기 값만 net_income 에 들어와
    한 행만 읽으면 해마다 2분기가 비고 최근 4분기 합을 구할 수 없었다.
    """
    primary = list(getAnnualValues(series, "IS", "net_profit"))
    other = getAnnualValues(series, "IS", "net_income")
    out: list[float | None] = []
    for i in range(max(len(primary), len(other))):
        value = primary[i] if i < len(primary) else None
        if value is None and i < len(other):
            value = other[i]
        out.append(value)
    return out


def _hasParentEquity(series: dict) -> bool:
    return getLatest(series, "BS", "owners_of_parent_equity") is not None


def parentEquityValues(series: dict) -> list[float | None]:
    """열마다 지배주주 자본. 지배주주 자본 행이 없는 회사는 자본총계를 그대로 쓴다."""
    total = getAnnualValues(series, "BS", "total_stockholders_equity")
    if not _hasParentEquity(series):
        return total
    parent = list(getAnnualValues(series, "BS", "owners_of_parent_equity"))
    nci = getAnnualValues(series, "BS", "noncontrolling_interests_equity")
    for i, (value, equity) in enumerate(zip(parent, total, strict=False)):
        if value is None and equity is not None:
            minority = nci[i] if i < len(nci) else None
            parent[i] = equity - (minority or 0)
    return parent


def parentEquityLatest(series: dict) -> float | None:
    """최근 지배주주 자본. 지배주주 자본 행이 없으면 자본총계."""
    if _hasParentEquity(series):
        return getLatest(series, "BS", "owners_of_parent_equity")
    return getLatest(series, "BS", "total_stockholders_equity")


def _parentShare(series: dict, i: int | None = None) -> float | None:
    """자본총계 가운데 지배주주 자본의 비율. 열 i 가 비었으면 최근 값."""
    total = getAnnualValues(series, "BS", "total_stockholders_equity")
    parent = getAnnualValues(series, "BS", "owners_of_parent_equity")
    if i is not None and i < len(total) and i < len(parent):
        t, p = total[i], parent[i]
        if t and p and t > 0 and 0 < p <= t:
            return p / t
    t = getLatest(series, "BS", "total_stockholders_equity")
    p = getLatest(series, "BS", "owners_of_parent_equity")
    if t and p and t > 0 and 0 < p <= t:
        return p / t
    return None


def parentProfitValues(series: dict, warnings: list[str] | None = None) -> list[float | None]:
    """열마다 지배주주 순이익. 자본과 같은 기준이 되도록 맞춘다.

    지배주주 자본 행이 없는 회사는 연결 순이익을 그대로 쓴다(자본도 자본총계를 쓴다).
    지배주주 자본은 있는데 지배주주 순이익이 빈 열은 연결 순이익에 그 열의 지배주주 자본
    비율을 곱하고 warnings 에 한 줄을 남긴다.
    """
    net = list(_netProfitValues(series))
    if not _hasParentEquity(series):
        return net
    rows = series.get("IS") if isinstance(series, dict) else None
    parent = parentProfitRow(rows) if isinstance(rows, dict) else None
    width = max(len(net), len(parent or []))
    out: list[float | None] = []
    estimated = False
    for i in range(width):
        p = parent[i] if parent and i < len(parent) else None
        if p is None and i < len(net) and (netProfit := net[i]) is not None:
            share = _parentShare(series, i)
            if share is not None:
                p = netProfit * share
                estimated = True
        out.append(p)
    if estimated and warnings is not None:
        warnings.append("지배주주 순이익이 빈 기간은 연결 순이익에 지배주주 자본 비율을 곱해 추정")
    return out


def parentProfitLatest(series: dict, warnings: list[str] | None = None) -> float | None:
    """최근 지배주주 순이익. getTTM 과 같이 읽는다.

    연간 시계열(``AnnualSeries``)이면 마지막 값(결산 전 연도면 이미 최근 4분기 합)이고,
    분기 시계열이면 끝의 빈 분기를 지운 다음 최근 4개 분기가 모두 있을 때의 합이다.
    """
    vals = list(parentProfitValues(series, warnings))
    while vals and vals[-1] is None:
        vals.pop()
    if not vals:
        return None
    if getattr(series, "isAnnual", False):
        return vals[-1]
    lastFour = [v for v in vals[-4:] if v is not None]
    if len(lastFour) == 4:
        return float(sum(lastFour))
    return None


def nciLatest(series: dict) -> float:
    """최근 비지배지분 장부가. 기업가치에서 지배주주 지분가치로 넘어갈 때 뺀다. 없으면 0."""
    rows = series.get("BS", {})
    nci = (rows.get("noncontrolling_interests_equity") or [None])[-1]
    if nci is not None:
        return float(nci)
    total = (rows.get("total_stockholders_equity") or [None])[-1]
    parent = (rows.get("owners_of_parent_equity") or [None])[-1]
    if total is not None and parent is not None and total > parent:
        return float(total - parent)
    return 0.0
