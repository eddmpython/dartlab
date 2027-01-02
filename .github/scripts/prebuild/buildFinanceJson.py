"""finance.parquet → landing/static/dashboards/finance.json, quarters.json (전 상장사 재무 요약).

finance.json 은 최근 5개 사업연도의 연간 금액, quarters.json 은 최근 20개 분기의 석 달 금액과 분기말 잔액이다.
금액은 조원이고 백만원 단위까지 보존한다. 외화로 공시하는 회사(예: 두산밥캣 USD)는 원화로 표시할 수 없어 제외한다.
최근 12개월 금액은 산업지도 노드(map/ecosystem.json)의 ``latest`` 가 소유한다.

출력 shape::

    finance.json
    {
      "version": "v17",
      "years": ["2021", ..., "2025"],
      "companies": {
        "005930": {
          "is":  {"sales": [...5], "op": [...5], "net": [...5], "opMargin": [...5]},
          "bs":  {"assets": {...}, "liab": {...}, "totals": {...}},
          "cf":  {"opening", "op", "inv", "fin", "fx", "closing"},   # 마지막 사업연도
          "ratios": {"roe": [...5], "debtRatio": [...5]},
          "macroExposure": {...}
        }
      }
    }

    quarters.json
    {
      "version": "v20",
      "periods": ["21Q4", ..., "26Q3"],
      "companies": {"005930": {"is": {...}, "cf": {"ocf", "icf"}, "bs": {...}}}
    }

실행::

    uv run python -X utf8 .github/scripts/prebuild/buildFinanceJson.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import polars as pl

from dartlab.providers.dart.finance.accounts import (
    AP_IDS,
    AP_NMS,
    AR_IDS,
    AR_NMS,
    CA_IDS,
    CA_NMS,
    CL_IDS,
    CL_NMS,
    FINCF_IDS,
    FINCF_NMS,
    ICF_IDS,
    ICF_NMS,
    INV_IDS,
    INV_NMS,
    LIABILITY_IDS,
    LIABILITY_NMS,
    OCF_IDS,
    OCF_NMS,
    PPE_IDS,
    PPE_NMS,
)
from dartlab.providers.dart.finance.periodAmounts import (
    AccountSpecs,
    annualAccountValues,
    coveredPeriods,
    quarterAccountValues,
)
from dartlab.scan.financial.profitability import PROFIT_ACCOUNTS, profitRatios
from dartlab.scan.io.parquet import financeAccountRows

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = ROOT / "landing" / "static" / "dashboards"
MACRO_OBS = {
    "ecos": ROOT / "data" / "macro" / "ecos" / "observations.parquet",
    "fred": ROOT / "data" / "macro" / "fred" / "observations.parquet",
}
KIND_LIST = ROOT / "data" / "kindList" / "corpList.parquet"
PRODUCT_INDEX = ROOT / "data" / "dart" / "scan" / "productIndex.parquet"

YEAR_COUNT = 5
QUARTER_COUNT = 20

# 재무상태표 세부 항목: 출력 이름 → (표준계정코드, 계정명)
BALANCE_ITEMS = {
    "assets": {
        "cash": ({"ifrs-full_CashAndCashEquivalents"}, {"현금및현금성자산"}),
        "recv": (AR_IDS, AR_NMS),
        "inv": (INV_IDS, INV_NMS),
        "tang": (PPE_IDS, PPE_NMS),
        "intan": (
            {"ifrs-full_IntangibleAssetsOtherThanGoodwill", "ifrs-full_IntangibleAssetsAndGoodwill"},
            {"무형자산"},
        ),
    },
    "liab": {
        "pay": (AP_IDS, AP_NMS),
        "shortDebt": ({"ifrs-full_ShorttermBorrowings"}, {"단기차입금"}),
        "longDebt": (
            {
                "dart_LongTermBorrowingsGross",
                "ifrs-full_LongtermBorrowings",
                "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived",
            },
            {"장기차입금"},
        ),
        "bonds": ({"ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued"}, {"사채"}),
    },
}


# 두 파일이 사용하는 계정. 합계와 손익은 스캔과 같은 정본을 사용한다.
ACCOUNTS: AccountSpecs = {
    **PROFIT_ACCOUNTS,
    "_liabilities": (LIABILITY_IDS, LIABILITY_NMS, {"BS"}),
    "_currentAssets": (CA_IDS, CA_NMS, {"BS"}),
    "_currentLiabilities": (CL_IDS, CL_NMS, {"BS"}),
    "_ocf": (OCF_IDS, OCF_NMS, {"CF"}),
    "_icf": (ICF_IDS, ICF_NMS, {"CF"}),
    "_fincf": (FINCF_IDS, FINCF_NMS, {"CF"}),
    "_opening": ({"dart_CashAndCashEquivalentsAtBeginningOfPeriodCf"}, {"기초현금및현금성자산"}, {"CF"}),
    "_closing": ({"dart_CashAndCashEquivalentsAtEndOfPeriodCf"}, {"기말현금및현금성자산"}, {"CF"}),
    **{name: (*keys, {"BS"}) for group in BALANCE_ITEMS.values() for name, keys in group.items()},
}


def trillion(value: float | None) -> float | None:
    """원 → 조원. 큰 금액은 유효숫자 6자리, 작은 금액은 백만원 단위까지 남긴다."""
    return None if value is None else round(float(f"{value / 1e12:.6g}"), 6)


def series(rows: dict, periods: list, name: str) -> list[float | None]:
    return [trillion(rows[period][name]) if period in rows else None for period in periods]


def annualCompany(rows: dict[int, dict], years: list[int]) -> dict:
    """한 회사의 사업연도별 행을 finance.json 형식으로 정리한다."""
    last = rows.get(years[-1], {})
    cash = {
        name: trillion(last.get(key))
        for name, key in {
            "op": "_ocf",
            "inv": "_icf",
            "fin": "_fincf",
            "opening": "_opening",
            "closing": "_closing",
        }.items()
    }
    movement = [cash["op"], cash["inv"], cash["fin"], cash["opening"], cash["closing"]]
    cash["fx"] = None
    if None not in movement:
        cash["fx"] = round(cash["closing"] - cash["opening"] - cash["op"] - cash["inv"] - cash["fin"], 6)

    def ratio(name: str) -> list[float | None]:
        return [rows[year][name] if year in rows else None for year in years]

    return {
        "is": {
            "sales": series(rows, years, "_revenue"),
            "op": series(rows, years, "_operatingIncome"),
            "net": series(rows, years, "_netIncome"),
            "opMargin": ratio("opMargin"),
        },
        "bs": {
            **{group: {name: series(rows, years, name) for name in items} for group, items in BALANCE_ITEMS.items()},
            "totals": {
                "totalAsset": series(rows, years, "_assets"),
                "totalLiab": series(rows, years, "_liabilities"),
                "totalEquity": series(rows, years, "_equity"),
                "currAsset": series(rows, years, "_currentAssets"),
                "currLiab": series(rows, years, "_currentLiabilities"),
            },
        },
        "cf": cash,
        "ratios": {"roe": ratio("roe"), "debtRatio": ratio("debtRatio")},
    }


def quarterCompany(rows: dict[str, dict], periods: list[str]) -> dict:
    """한 회사의 분기별 행을 quarters.json 형식으로 정리한다."""
    return {
        "is": {
            "sales": series(rows, periods, "_revenue"),
            "op": series(rows, periods, "_operatingIncome"),
            "net": series(rows, periods, "_netIncome"),
        },
        "cf": {"ocf": series(rows, periods, "_ocf"), "icf": series(rows, periods, "_icf")},
        "bs": {
            "totalAsset": series(rows, periods, "_assets"),
            "totalLiab": series(rows, periods, "_liabilities"),
            "totalEquity": series(rows, periods, "_equity"),
            "cash": series(rows, periods, "cash"),
        },
    }


def rowsByCompany(table: pl.DataFrame, period: str) -> dict[str, dict]:
    companies: dict[str, dict] = {}
    for row in table.iter_rows(named=True):
        companies.setdefault(row["stockCode"], {})[row[period]] = row
    return companies


def buildFinance(rows: pl.DataFrame) -> dict:
    """계정 행에서 finance.json 을 만든다. 매크로 민감도는 :func:`addMacroExposure` 가 추가한다."""
    debtRatio = pl.when(pl.col("_equity") > 1e6).then((pl.col("_liabilities") / pl.col("_equity") * 100).round(1))
    amounts = annualAccountValues(rows, ACCOUNTS).filter(pl.col("currency") == "KRW")
    annual = profitRatios(amounts).with_columns(debtRatio.alias("debtRatio"))
    years = coveredPeriods(annual.filter(pl.col("_assets").is_not_null())["year"], YEAR_COUNT)

    def company(rows: dict[int, dict]) -> dict:
        """3월이나 6월에 결산하는 회사는 다음 해 사업보고서를 먼저 공시한다. 그 회사의 연도는 회사 안에 따로 기록한다."""
        ahead = max(0, max(rows) - years[-1])
        own = [year + ahead for year in years]
        return annualCompany(rows, own) | ({"years": [str(year) for year in own]} if ahead else {})

    companies = rowsByCompany(annual.filter(pl.col("year") >= years[0]), "year")
    return {
        "version": "v17",
        "years": [str(year) for year in years],
        "companies": {code: company(companies[code]) for code in sorted(companies)},
    }


def buildQuarters(rows: pl.DataFrame) -> dict:
    """계정 행에서 quarters.json 을 만든다."""
    names = ("_revenue", "_operatingIncome", "_netIncome", "_ocf", "_icf", "_assets", "_liabilities", "_equity", "cash")
    quarters = quarterAccountValues(rows, {name: ACCOUNTS[name] for name in names})
    quarters = quarters.filter(pl.col("currency") == "KRW")
    periods = coveredPeriods(quarters.filter(pl.col("_assets").is_not_null())["asOf"], QUARTER_COUNT)
    companies = rowsByCompany(quarters.filter(pl.col("asOf").is_in(periods)), "asOf")
    return {
        "version": "v20",
        "periods": [period[2:] for period in periods],
        "companies": {code: quarterCompany(companies[code], periods) for code in sorted(companies)},
    }


def _loadMacroAnnual() -> dict[tuple[str, str], dict[int, float]]:
    """로컬 macro observation parquet → (source, seriesId)별 연평균 맵."""
    annual: dict[tuple[str, str], dict[int, float]] = {}
    for source, path in MACRO_OBS.items():
        if not path.exists():
            print(f"  ⚠ macro observations missing: {path}", flush=True)
            continue
        grouped = (
            pl.read_parquet(path, columns=["seriesId", "date", "value"])
            .with_columns(pl.col("date").cast(pl.Date).dt.year().alias("year"))
            .group_by("seriesId", "year")
            .agg(pl.col("value").mean())
            .drop_nulls()
        )
        for seriesId, year, value in grouped.iter_rows():
            annual.setdefault((source, str(seriesId)), {})[int(year)] = float(value)
    return annual


def _loadCompanyMeta() -> dict[str, dict[str, str | None]]:
    """로컬 캐시만 사용해 종목별 업종/제품 텍스트를 로드한다."""
    meta: dict[str, dict[str, str | None]] = {}
    if KIND_LIST.exists():
        kind = pl.read_parquet(KIND_LIST)
        if {"종목코드", "업종", "주요제품"}.issubset(kind.columns):
            for code, industry, product in kind.select("종목코드", "업종", "주요제품").iter_rows():
                meta[str(code).zfill(6)] = {"industry": industry, "product": product}
    if PRODUCT_INDEX.exists():
        products = pl.read_parquet(PRODUCT_INDEX)
        if {"stockCode", "product"}.issubset(products.columns):
            for code, product in products.select("stockCode", "product").iter_rows():
                if product:
                    meta.setdefault(str(code).zfill(6), {"industry": None, "product": None})["product"] = product
    return meta


def addMacroExposure(finance: dict) -> None:
    """회사별 연매출과 거시지표 연평균의 회귀 결과를 추가한다."""
    from dartlab.analysis.financial.macroExposure import calcMacroExposureFromAnnualRevenue

    macroAnnual = _loadMacroAnnual()
    companyMeta = _loadCompanyMeta()
    print(f"  macro annual series: {len(macroAnnual)}, company meta: {len(companyMeta)}", flush=True)
    for code, company in finance["companies"].items():
        meta = companyMeta.get(code, {})
        company["macroExposure"] = calcMacroExposureFromAnnualRevenue(
            stockCode=code,
            years=company.get("years", finance["years"]),
            revenue=company["is"]["sales"],
            macroAnnual=macroAnnual,
            industry=meta.get("industry"),
            product=meta.get("product"),
        )


def main() -> int:
    # prebuild = offline only.
    from dartlab.core.offlineGuard import enforceOffline

    enforceOffline()

    started = time.time()
    rows = financeAccountRows(ACCOUNTS).filter(pl.col("stockCode").str.len_chars() == 6)
    print(f"[재무 요약] 계정 행 {rows.height:,}개, {time.time() - started:.1f}초", flush=True)
    finance = buildFinance(rows)
    addMacroExposure(finance)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, payload in {"finance.json": finance, "quarters.json": buildQuarters(rows)}.items():
        path = OUT_DIR / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        periods = payload.get("years") or payload["periods"]
        print(
            f"  {name}: {len(payload['companies'])}사, {periods[0]}~{periods[-1]}, "
            f"{path.stat().st_size / 1024 / 1024:.1f}MB, {time.time() - started:.0f}초",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
