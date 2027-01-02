"""산업지도와 재무 요약 파일의 숫자를 발행 전에 검사한다. 하나라도 맞지 않으면 1을 반환해 발행을 중단한다.

2026년에 발행된 파일은 매출이 93% 비어 있었고, 분기 자료가 세 분기 전에서 끝났고, 매출 증가율이 1분기끼리 비교한
값이었지만 형식 검사만 있어 매일 그대로 발행됐다. 이 검사는 형식이 아니라 값을 확인한다.

- 보유율: 최신 연도와 최신 분기에 금액이 있는 회사의 비율
- 기준 기간: 제출 기한이 지난 가장 최근 보고서까지 포함하는지
- 공시 금액: 대표 회사의 금액이 공시 원문과 일치하는지
- 파일 간 일치: 산업지도의 최근 12개월 매출과 증가율이 분기 파일에서 다시 계산한 값과 일치하는지
- 전 회사 공시 대조: 산업지도의 12개월 금액, 자본, ROE가 공시 행에서 따로 계산한 금액과 일치하는지

실행::

    uv run python -X utf8 .github/scripts/prebuild/checkDashboardNumbers.py --market kr
    uv run python -X utf8 .github/scripts/prebuild/checkDashboardNumbers.py --market us
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable
from datetime import date, timedelta
from pathlib import Path

STATIC = Path(__file__).resolve().parents[3] / "landing" / "static"

# 공시 원문의 연결 금액(원). 접수번호로 https://dart.fss.or.kr/dsaf001/main.do?rcpNo=<번호> 에서 확인할 수 있다.
# 손익계산서를 따로 제출하는 회사, 포괄손익계산서 하나로 제출하는 회사, 영업적자 회사, 매출이 없는 금융지주를 하나씩 둔다.
FILED = [
    ("005930", "2025", "20260310002820", 333_605_938_000_000, 43_601_051_000_000, 45_206_805_000_000),
    ("005930", "26Q3", "20261116001482", 195_253_209_000_000, 107_440_482_000_000, 75_136_138_000_000),
    ("000660", "2025", "20260317000635", 97_146_675_000_000, 47_206_319_000_000, 42_947_902_000_000),
    ("000660", "26Q3", "20261116001715", 104_615_483_000_000, 83_333_818_000_000, 39_775_593_000_000),
    ("006400", "2025", "20260310002954", 13_266_730_679_499, -1_722_360_788_760, -584_875_358_534),
    ("006400", "26Q3", "20261116002248", 4_685_585_759_008, 407_780_328_153, 647_982_895_900),
    ("105560", "2025", "20260619000667", None, 8_517_709_000_000, 5_840_715_000_000),
    ("105560", "26Q3", "20261116002225", None, 2_367_293_000_000, 1_764_589_000_000),
]

# 분기·반기보고서는 45일, 사업보고서는 90일 안에 제출한다. 수집과 사전 계산에 열흘을 더 준다.
_DEADLINES = [(5, 15, 1), (8, 14, 2), (11, 14, 3), (3, 31, 4)]
_GRACE = timedelta(days=10)


def expectedQuarter(today: date) -> str:
    """제출 기한이 지난 가장 최근 보고서의 기간. 2027-01-01 이면 ``"2026Q3"`` 이다."""
    due = [
        (date(year, month, day) + _GRACE, f"{year - 1 if quarter == 4 else year}Q{quarter}")
        for year in (today.year - 1, today.year)
        for month, day, quarter in _DEADLINES
    ]
    return max(item for item in due if item[0] <= today)[1]


def expectedYear(today: date) -> str:
    """사업보고서 제출 기한이 지난 가장 최근 사업연도."""
    return str(today.year - 1 if today >= date(today.year, 3, 31) + _GRACE else today.year - 2)


def _share(values: Iterable[object]) -> float:
    values = list(values)
    return sum(value is not None for value in values) / len(values) if values else 0.0


def _last(series: dict[str, list], key: str) -> float | None:
    return series[key][-1] if series.get(key) else None


def _filedLatest(companies: dict[str, dict]) -> list[dict]:
    """최신 기간의 재무상태표를 제출한 회사. 분기 파일은 총자산이 ``bs`` 바로 아래에 있다."""
    return [c for c in companies.values() if _last(c["bs"].get("totals", c["bs"]), "totalAsset") is not None]


def _agreement(pairs: Iterable[tuple[float | None, float | None]], tolerance: float) -> float:
    """두 값이 모두 있는 쌍 가운데 차이가 tolerance 이내인 비율."""
    both = [(a, b) for a, b in pairs if a is not None and b is not None]
    return sum(abs(a - b) <= tolerance for a, b in both) / len(both) if both else 0.0


def checkFinance(finance: dict, quarters: dict, today: date) -> list[str]:
    """finance.json 과 quarters.json 의 기준 기간, 보유율, 대표 회사 공시 금액을 검사한다."""
    failures = []
    year, quarter = expectedYear(today), expectedQuarter(today)[2:]
    if finance["years"][-1] < year:
        failures.append(f"finance.json 마지막 연도 {finance['years'][-1]}, 필요 {year}")
    if quarters["periods"][-1] < quarter:
        failures.append(f"quarters.json 마지막 분기 {quarters['periods'][-1]}, 필요 {quarter}")
    for name, companies in (("finance.json", finance["companies"]), ("quarters.json", quarters["companies"])):
        filed = _filedLatest(companies)
        if len(filed) < 2_000:
            failures.append(f"{name} 최신 기간의 재무상태표가 있는 회사 {len(filed)}개, 필요 2,000개")
        for key, label, needed in (("sales", "매출", 0.85), ("op", "영업이익", 0.9), ("net", "순이익", 0.9)):
            share = _share(_last(c["is"], key) for c in filed)
            if share < needed:
                failures.append(f"{name} 최신 기간 {label} 보유율 {share:.1%}, 필요 {needed:.0%}")
    for code, period, receipt, *filedAmounts in FILED:
        source, periods = (quarters, quarters["periods"]) if "Q" in period else (finance, finance["years"])
        if period not in periods:
            continue
        income = source["companies"].get(code, {}).get("is", {})
        for key, filedAmount in zip(("sales", "op", "net"), filedAmounts, strict=True):
            shown = income[key][periods.index(period)] if income.get(key) else None
            wanted = None if filedAmount is None else filedAmount / 1e12
            # 파일은 조 단위 유효숫자 여섯 자리다.
            if (shown is None) != (wanted is None) or (wanted is not None and abs(shown / wanted - 1) > 1e-5):
                failures.append(f"{code} {period} {key} {shown}조, 공시 {wanted}조(접수번호 {receipt})")
    return failures


def checkMap(ecosystem: dict, quarters: dict, today: date) -> list[str]:
    """ecosystem.json 의 기준 분기와 보유율을 검사하고, 12개월 매출과 증가율을 quarters.json 으로 다시 계산해 대조한다."""
    failures = []
    nodes = ecosystem["nodes"]
    if len(nodes) < 2_000:
        failures.append(f"ecosystem.json 회사 {len(nodes)}개, 필요 2,000개")
    for key, label, needed in (
        ("latest", "최신 재무", 0.9),
        ("market", "시장 구분", 0.9),
        ("revenueYoyPct", "매출 증가율", 0.8),
    ):
        share = _share(node.get(key) for node in nodes)
        if share < needed:
            failures.append(f"ecosystem.json {label} 보유율 {share:.1%}, 필요 {needed:.0%}")
    asOf = Counter(node["latest"]["asOf"] for node in nodes if node.get("latest"))
    common = asOf.most_common(1)[0][0] if asOf else "없음"
    if common < expectedQuarter(today):
        failures.append(f"ecosystem.json 기준 분기 {common}, 필요 {expectedQuarter(today)}")

    last = quarters["periods"][-1]
    year, growth = [], []
    for node in nodes:
        latest, company = node.get("latest") or {}, quarters["companies"].get(node["id"])
        if not company or latest.get("asOf", "")[2:] != last or latest.get("currency") != "KRW":
            continue
        sales = company["is"].get("sales") or [None] * 5
        recent = sales[-4:]
        if None not in recent and sum(recent) > 0:
            shown = node.get("revenue")
            year.append((None if shown is None else shown / 1e12 / sum(recent), 1.0))
        if sales[-1] is not None and sales[-5]:
            growth.append((node.get("revenueYoyPct"), (sales[-1] / sales[-5] - 1) * 100))
    # 같은 해 안에서 이전 분기를 재작성한 회사는 네 분기의 합이 12개월 합계와 다르다(2026년 3분기 기준 1.8%).
    for label, pairs, tolerance, needed in (
        ("최근 12개월 매출", year, 0.01, 0.95),
        ("매출 증가율", growth, 0.5, 0.99),
    ):
        share = _agreement(pairs, tolerance)
        if share < needed:
            failures.append(f"ecosystem.json {label}이 분기 합계와 일치하는 회사 {share:.1%}, 필요 {needed:.0%}")
    return failures


_FILED_FLOWS = {
    "ifrs-full_Revenue": "revenue",
    "dart_OperatingIncomeLoss": "operatingIncome",
    "ifrs-full_ProfitLoss": "netIncome",
    "ifrs-full_ProfitLossAttributableToOwnersOfParent": "ownersNetIncome",
}
_FILED_BALANCES = {
    "ifrs-full_Assets": "assets",
    "ifrs-full_Equity": "equity",
    "ifrs-full_EquityAttributableToOwnersOfParent": "ownersEquity",
}
_MISMATCH_LIMIT = 0.01
_QUARTERS = {"1분기": 1, "2분기": 2, "3분기": 3, "4분기": 4}


def _amount(text: object) -> float | None:
    try:
        return float(str(text).replace(",", ""))
    except ValueError:
        return None


def readFiledAmounts(financePath: Path, since: int) -> dict[str, dict[tuple, tuple[float | None, float | None]]]:
    """회사마다 ``(재무제표 구분, 분기 순번, 항목)`` 에 공시한 누적 금액과 같은 보고서의 전년 누적 금액."""
    import polars as pl

    income = pl.col("sj_div").is_in(["IS", "CIS"]) & pl.col("account_id").is_in(list(_FILED_FLOWS))
    balance = (pl.col("sj_div") == "BS") & pl.col("account_id").is_in(list(_FILED_BALANCES))
    rows = (
        pl.scan_parquet(financePath)
        .filter((income | balance) & (pl.col("bsns_year").cast(pl.Int32, strict=False) >= since))
        .select(
            "stockCode",
            "bsns_year",
            "reprt_nm",
            "reprt_code",
            "fs_nm",
            "account_id",
            "thstrm_amount",
            "thstrm_add_amount",
            "frmtrm_amount",
            "frmtrm_add_amount",
        )
        .collect()
    )
    filed: dict[str, dict[tuple, tuple[float | None, float | None]]] = {}
    for code, year, quarter, report, scope, account, amount, added, prior, priorAdded in rows.iter_rows():
        if quarter not in _QUARTERS:
            continue
        period = int(year) * 4 + _QUARTERS[quarter] - 1
        if account in _FILED_BALANCES:
            key, value = ("연결" in scope, period, _FILED_BALANCES[account]), (_amount(amount), None)
        else:
            annual, first = report == "11011", report == "11013"
            current = amount if annual else (added if _amount(added) is not None or not first else amount)
            key = ("연결" in scope, period, _FILED_FLOWS[account])
            value = (_amount(current), _amount(prior if annual else priorAdded))
        filed.setdefault(code, {}).setdefault(key, value)
        filed[code].setdefault(("annual", period), (1.0 if report == "11011" else 0.0, None))
    return filed


def filedTrailing(amounts: dict[tuple, tuple], scope: bool, period: int, name: str) -> dict[str, float]:
    """기준마다 계산한 12개월 금액. 전년 누적을 재작성하지 않았으면 원래 기준(``filed``)과 재작성 기준(``restated``)이 같다."""
    current = amounts.get((scope, period, name))
    if current is None or current[0] is None:
        return {}
    if amounts.get(("annual", period), (0.0, None))[0]:
        return {"filed": current[0]}
    last = next((p for p in range(period - 1, period - 4, -1) if amounts.get(("annual", p), (0.0, None))[0]), None)
    whole = amounts.get((scope, last, name)) if last is not None else None
    if whole is None or whole[0] is None:
        return {}
    own = amounts.get((scope, period - 4, name))
    priors = {"filed": own[0] if own else None, "restated": current[1]}
    return {basis: current[0] + whole[0] - prior for basis, prior in priors.items() if prior is not None}


def checkFilings(ecosystem: dict, filed: dict[str, dict[tuple, tuple]], today: date) -> list[str]:
    """산업지도의 모든 회사를 공시 행과 대조한다.

    금액이 공시와 다르거나, 한 회사의 손익 항목이 서로 다른 기준으로 계산됐거나, ROE가 지배주주 금액과 맞지 않거나,
    12개월을 계산하지 못한 회사에 다른 기간의 매출이 표시되면 불일치다.
    """
    wrong: dict[str, list[str]] = {}
    compared: Counter[str] = Counter()
    stale = []
    for node in ecosystem["nodes"]:
        code, latest = node["id"], node.get("latest") or {}
        if node.get("revenue") is not None and node["revenue"] != latest.get("revenue"):
            wrong.setdefault("표시 매출", []).append(code)
        if not latest or code not in filed:
            continue
        if latest["asOf"] < expectedQuarter(today):
            stale.append(code)
        year, quarter = latest["asOf"].split("Q")
        period, amounts = int(year) * 4 + int(quarter) - 1, filed[code]
        scope = any(key[0] is True and key[1] == period for key in amounts if len(key) == 3)
        bases = set()
        for name in (*_FILED_FLOWS.values(), *_FILED_BALANCES.values()):
            shown = latest.get(name)
            if name in _FILED_BALANCES.values():
                value = amounts.get((scope, period, name), (None, None))[0]
                wanted = {} if value is None else {"filed": value}
            else:
                wanted = filedTrailing(amounts, scope, period, name)
            if shown is None or not wanted:
                continue
            compared[name] += 1
            matched = {basis for basis, value in wanted.items() if abs(shown - value) <= max(abs(shown) * 1e-3, 2)}
            if not matched:
                wrong.setdefault(name, []).append(code)
            elif len(wanted) == 2 and len(matched) == 1:
                bases |= matched
        if len(bases) > 1:
            wrong.setdefault("재작성 기준 혼용", []).append(code)
        whole, share = latest.get("equity"), latest.get("ownersEquity")
        if latest.get("ownersNetIncome") is None and None not in (whole, share, latest.get("netIncome")):
            if abs(whole - share) > abs(whole) * 0.05:
                wrong.setdefault("지배주주순이익 누락", []).append(code)
        owners = latest.get("ownersNetIncome") is not None and latest.get("ownersEquity") is not None
        income = latest.get("ownersNetIncome" if owners else "netIncome")
        equity = latest.get("ownersEquity" if owners else "equity")
        roe = income / equity * 100 if income is not None and equity is not None and equity > 1e6 else None
        compared["roe"] += roe is not None
        if (roe is None) != (node.get("roe") is None) or (roe is not None and abs(roe - node["roe"]) > 0.06):
            wrong.setdefault("roe", []).append(code)
    failures = []
    for name, codes in wrong.items():
        share = len(codes) / compared[name] if compared[name] else 0.0
        print(f"[공시 대조] {name}: 불일치 {len(codes)}개 {', '.join(codes[:20])}")
        if name in ("표시 매출", "roe", "재작성 기준 혼용") or share > _MISMATCH_LIMIT or len(codes) > 20:
            failures.append(f"ecosystem.json {name} 공시 불일치 {len(codes)}개({', '.join(codes[:10])})")
    for name, least in (("revenue", 2_000), ("netIncome", 2_200), ("equity", 2_200), ("roe", 2_200)):
        if compared[name] < least:
            failures.append(f"공시와 대조한 {name} {compared[name]}개, 필요 {least:,}개")
    print(f"[공시 대조] 최신 분기가 반영되지 않은 회사 {len(stale)}개 {', '.join(stale[:30])}")
    return failures


def checkFinanceUs(finance: dict, today: date) -> list[str]:
    """finance-us.json 의 마지막 연도와 보유율을 검사한다."""
    failures = []
    year = expectedYear(today)
    if finance["years"][-1] < year:
        failures.append(f"finance-us.json 마지막 연도 {finance['years'][-1]}, 필요 {year}")
    filed = _filedLatest(finance["companies"])
    if len(filed) < 3_000:
        failures.append(f"finance-us.json 최신 연도의 재무상태표가 있는 회사 {len(filed)}개, 필요 3,000개")
    for key, label, needed in (("sales", "매출", 0.9), ("net", "순이익", 0.9)):
        share = _share(_last(c["is"], key) for c in filed)
        if share < needed:
            failures.append(f"finance-us.json 최신 연도 {label} 보유율 {share:.1%}, 필요 {needed:.0%}")
    zero = sum(_last(c["bs"]["totals"], "totalAsset") == 0 for c in filed)
    if zero > len(filed) * 0.01:
        failures.append(f"finance-us.json 총자산이 0으로 반올림된 회사 {zero}개, 허용 {len(filed) // 100}개")
    return failures


def main() -> int:
    from dartlab.core.offlineGuard import enforceOffline

    enforceOffline()  # 발행할 파일만 읽는다
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--market", choices=["kr", "us"], required=True)
    parser.add_argument("--static", type=Path, default=STATIC, help="map/ 과 dashboards/ 가 있는 폴더")
    parser.add_argument("--finance", type=Path, help="전 회사 공시 재무제표(dart/scan/finance.parquet)")
    args = parser.parse_args()
    if args.market == "kr" and args.finance is None:
        from dartlab.core.dataLoader import _dataDir

        args.finance = Path(_dataDir("scan")) / "finance.parquet"

    def load(name: str) -> dict:
        return json.loads((args.static / name).read_text(encoding="utf-8"))

    today = date.today()
    if args.market == "us":
        failures = checkFinanceUs(load("dashboards/finance-us.json"), today)
    else:
        quarters = load("dashboards/quarters.json")
        failures = checkFinance(load("dashboards/finance.json"), quarters, today)
        ecosystem = load("map/ecosystem.json")
        failures += checkMap(ecosystem, quarters, today)
        failures += checkFilings(ecosystem, readFiledAmounts(args.finance, today.year - 3), today)
        companies = len(list((args.static / "map" / "companies").glob("*.json")))
        if companies < 2_000:
            failures.append(f"companies 폴더의 회사 {companies}개, 필요 2,000개")
        for name in ("map/atlas.json", "map/industryStats.json", "map/search-index.json", "map/meta.json"):
            if not load(name):
                failures.append(f"{name} 내용 없음")
    for failure in failures:
        print(f"::error::{failure}")
    print(f"[숫자 검사] {args.market} {'중단: ' + str(len(failures)) + '건 불일치' if failures else '통과'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
