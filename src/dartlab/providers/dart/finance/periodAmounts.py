"""공시 재무제표에서 최근 12개월, 석 달, 연간 금액과 기말 잔액을 계산한다. 화면, 스캔, 패키지가 함께 사용하는 정본이다."""

from __future__ import annotations

from collections.abc import Mapping

import polars as pl

from dartlab.providers.dart.finance.accounts import (
    BASIS_ACCOUNTS,
    EQ_IDS,
    EQ_NMS,
    EQ_NONCONTROLLING_IDS,
    EQ_OWNERS_IDS,
    EQ_OWNERS_NMS,
    HEADLINE_ACCOUNTS,
    INCOME_DIVS,
    LIABILITY_IDS,
    LIABILITY_NMS,
    NI_IDS,
    NI_NMS,
    NI_NONCONTROLLING_IDS,
    NI_OWNERS_IDS,
    NI_OWNERS_NMS,
    REVENUE_IDS,
    REVENUE_NMS,
    TA_IDS,
    TA_NMS,
    accountMatches,
    amountExpr,
    attributionRow,
    nameMatches,
)

_FLOW_DIVS = frozenset({"IS", "CIS", "CF"})
_ANNUAL_REPORT = "11011"
_FIRST_QUARTER_REPORT = "11013"
_QUARTER_INDEX = {"1분기": 0, "2분기": 1, "3분기": 2, "4분기": 3}

_RESTATED_RATIO = 0.01
_OWNERS_SHARES = (
    ((NI_IDS, NI_NMS), (NI_OWNERS_IDS, NI_OWNERS_NMS), NI_NONCONTROLLING_IDS, INCOME_DIVS),
    ((EQ_IDS, EQ_NMS), (EQ_OWNERS_IDS, EQ_OWNERS_NMS), EQ_NONCONTROLLING_IDS, {"BS"}),
)

AccountSpecs = Mapping[str, tuple[set[str] | tuple[str, ...], set[str], set[str]]]
_ACCOUNT_COLUMNS = frozenset({"stockCode", "bsns_year", "sj_div", "fs_nm", "account_id", "account_nm", "thstrm_amount"})


def _periodAmounts(rows: pl.DataFrame) -> pl.DataFrame:
    """공시 행마다 달력 분기, 사업보고서 여부, 연초 누적 금액, 석 달 금액과 각각의 전년 동기 금액을 추가한다.

    DART 분기·반기보고서의 손익 ``thstrm_amount`` 는 석 달 금액이고 누적은 ``thstrm_add_amount`` 다.
    현금흐름표는 ``thstrm_amount`` 가 누적이고, 사업보고서는 모든 표가 연간 금액이다. 전년 동기 금액의 열도 같은
    이유로 표마다 다르다. 석 달 칸에도 누적을 적은 반기·3분기 손익(바이오비쥬 2026년 3분기 매출 313억 원)은 석 달
    금액을 비우고 직전 분기 누적과의 차이로 계산한다.
    """
    columns = set(rows.columns)

    def _amount(name: str) -> pl.Expr:
        return amountExpr(name) if name in columns else pl.lit(None, dtype=pl.Float64)

    quarter = (
        pl.col("reprt_nm").cast(pl.Utf8).replace_strict(_QUARTER_INDEX, default=None, return_dtype=pl.Int32)
        if "reprt_nm" in columns
        else pl.lit(3, dtype=pl.Int32)
    )
    report = pl.col("reprt_code") if "reprt_code" in columns else pl.lit(None, dtype=pl.Utf8)
    isAnnual = pl.coalesce(report == _ANNUAL_REPORT, quarter == 3)
    isFirst = pl.coalesce(report == _FIRST_QUARTER_REPORT, quarter == 0)
    isIncome = pl.col("sj_div").is_in(["IS", "CIS"])
    isCash = pl.col("sj_div") == "CF"
    current = _amount("thstrm_amount")

    def _threeMonths(amount: str, total: str) -> pl.Expr:
        separate = isFirst | (isIncome & _amount(amount).ne_missing(_amount(total)))
        return pl.when(~isAnnual & (isIncome | isCash) & separate).then(_amount(amount))

    return rows.with_columns(
        (pl.col("bsns_year").cast(pl.Int32, strict=False) * 4 + quarter).alias("_period"),
        isAnnual.alias("_annual"),
        pl.when(~isIncome | isAnnual)
        .then(current)
        .when(isFirst)
        .then(pl.coalesce(_amount("thstrm_add_amount"), current))
        .otherwise(_amount("thstrm_add_amount"))
        .alias("_cumulative"),
        _threeMonths("thstrm_amount", "thstrm_add_amount").alias("_quarter"),
        pl.when(isAnnual)
        .then(_amount("frmtrm_amount"))
        .when(isIncome)
        .then(_amount("frmtrm_add_amount"))
        .when(isCash)
        .then(_amount("frmtrm_q_amount"))
        .alias("_cumulativeCompared"),
        pl.when(isFirst & isIncome)
        .then(pl.coalesce(_amount("frmtrm_q_amount"), _amount("frmtrm_add_amount")))
        .otherwise(_threeMonths("frmtrm_q_amount", "frmtrm_add_amount"))
        .alias("_quarterCompared"),
    ).filter(pl.col("_period").is_not_null())


def _reportScope(amounts: pl.DataFrame) -> pl.DataFrame:
    """회사마다 가장 최근 보고서의 연결·별도 구분과 통화에 속한 행만 남기고 ``_latest`` 와 ``currency`` 를 추가한다.

    구분을 회사마다 정하므로 별도만 공시하는 회사가 다른 회사 때문에 제외되지 않고, 과거에만 연결을 공시한 회사가 옛 연결
    재무제표에 고정되지 않는다. 연결을 공시하는 회사가 연결재무제표를 제출하지 않은 기간에는 종속회사가 없었으므로 그 기간의
    별도재무제표를 사용한다(휴메딕스는 2026년 3분기부터 연결). 표시 통화를 변경한 회사(두산밥캣 2023년)는 현재 통화의
    보고서만 비교한다.
    """
    consolidated = pl.col("fs_nm").str.contains("연결")
    currency = pl.col("currency").fill_null("KRW") if "currency" in amounts.columns else pl.lit("KRW")
    amounts = amounts.with_columns(currency.alias("currency"), consolidated.alias("_consolidated")).with_columns(
        pl.col("_consolidated").any().over("stockCode", "currency", "_period").alias("_filedConsolidated")
    )
    scope = (
        amounts.with_columns(pl.col("_period").max().over("stockCode").alias("_latest"))
        .filter(pl.col("_period") == pl.col("_latest"))
        .sort("_consolidated", descending=True, maintain_order=True)
        .group_by("stockCode", maintain_order=True)
        .agg(pl.col("_latest", "currency").first(), pl.col("_consolidated").first().alias("_scope"))
    )
    return amounts.join(scope, on=["stockCode", "currency"]).filter(
        pl.col("_consolidated") == (pl.col("_scope") & pl.col("_filedConsolidated"))
    )


def _labelOwners(
    amounts: pl.DataFrame,
    total: tuple[set[str], set[str]],
    owners: tuple[set[str], set[str]],
    other: set[str],
    divs: set[str],
) -> pl.DataFrame:
    """지배주주 몫을 표준계정코드 없이 적은 보고서에 지배주주 행을 지정한다.

    같은 이름의 행이 순이익과 총포괄손익에 반복되므로, 비지배지분과 합쳐 전체 금액이 되는 행을 선택한다(이글루의
    "지배기업소유지분"). 비지배지분만 적은 보고서는 전체 금액에서 차감한 행을 추가한다. 연결재무제표를 제출하지 않은 기간은
    비지배지분이 없으므로 전체 금액이 지배주주 몫이다.
    """
    keys = ["stockCode", "_period"]
    code, name = pl.col("account_id"), pl.col("account_nm")
    rows = amounts.with_row_index("_row").filter(pl.col("sj_div").is_in(divs))

    def _matching(spec: tuple[set[str], set[str]]) -> pl.DataFrame:
        found = rows.filter(accountMatches(*spec) & pl.col("_cumulative").is_not_null())
        return found.sort(code.is_in(spec[0]), descending=True, maintain_order=True).unique(
            keys, keep="first", maintain_order=True
        )

    whole = _matching(total).join(_matching(owners), on=keys, how="anti")
    parts = rows.filter(attributionRow()).join(whole.select(*keys, pl.col("_cumulative").alias("_whole")), on=keys)
    minority = name.str.contains("비지배") | code.is_in(other)
    pairs = (
        parts.filter(~minority)
        .join(parts.filter(minority).select(*keys, pl.col("_cumulative").alias("_minority")), on=keys)
        .filter(
            (pl.col("_cumulative") + pl.col("_minority") - pl.col("_whole")).abs()
            <= pl.col("_whole").abs() * _RESTATED_RATIO
        )
        .sort((pl.col("_cumulative") + pl.col("_minority") - pl.col("_whole")).abs(), "_row")
        .unique(keys, keep="first", maintain_order=True)
    )
    label = min(owners[0], key=len)
    amounts = (
        amounts.with_row_index("_row")
        .with_columns(
            pl.when(pl.col("_row").is_in(pairs["_row"].implode()))
            .then(pl.lit(label))
            .otherwise(code)
            .alias("account_id")
        )
        .drop("_row")
    )
    columns = ["_cumulative", "_quarter", "_cumulativeCompared", "_quarterCompared"]
    minorities = [pl.col(c).alias(f"{c}Minority") for c in columns]
    stated = parts.filter(code.is_in(other)).unique(keys, keep="first", maintain_order=True)
    alone = whole.filter(pl.col("_scope") & ~pl.col("_consolidated")).with_columns(
        pl.lit(0.0).alias(c) for c in columns
    )
    derived = (
        whole.join(pairs, on=keys, how="anti")
        .join(pl.concat([stated.select(*keys, *minorities), alone.select(*keys, *minorities)]), on=keys)
        .with_columns(pl.lit(label).alias("account_id"), *[pl.col(c) - pl.col(f"{c}Minority") for c in columns])
        .select(amounts.columns)
    )
    return pl.concat([amounts, derived])


def _dropMisfiledReports(amounts: pl.DataFrame) -> pl.DataFrame:
    """금액의 단위나 부호를 잘못 제출한 보고서를 제외한다.

    총자산이 직전, 직후 보고서 모두와 500배 이상 차이 나는 보고서는 천원이나 백만원 금액을 원 단위로 제출한 것이다(2021년
    이후 11개). 첫 보고서는 다음 보고서보다 클 때만 제외하고, 마지막 보고서는 비교할 다음 보고서가 없어 제외하지 않는다.
    금액의 크기로 판단하지 않으므로 실적이 급증한 회사의 보고서는 그대로 사용한다. 누적 매출이 음수인 보고서는 매출 행만
    제외한다(참좋은여행 2026년 3분기 매출 -590억 원). 자산총계와 부채총계를 0으로 제출한 행도 제외한다(사조동아원 2026년 3분기).
    """
    revenue = accountMatches(REVENUE_IDS, REVENUE_NMS) & (pl.col("_cumulative") < 0)
    totals = accountMatches(TA_IDS | LIABILITY_IDS, TA_NMS | LIABILITY_NMS) & (pl.col("_cumulative") == 0)
    amounts = amounts.filter(~(revenue | totals).fill_null(False))
    assets = (
        amounts.filter((pl.col("sj_div") == "BS") & accountMatches(TA_IDS, TA_NMS))
        .group_by("stockCode", "_period")
        .agg(pl.col("_cumulative").first().alias("assets"))
        .filter(pl.col("assets") > 0)
        .sort("stockCode", "_period")
        .with_columns(
            (pl.col("assets") / pl.col("assets").shift(1).over("stockCode")).alias("before"),
            (pl.col("assets") / pl.col("assets").shift(-1).over("stockCode")).alias("after"),
        )
    )
    tooLarge = (pl.col("before").fill_null(500) >= 500) & (pl.col("after") >= 500)
    tooSmall = (pl.col("before") <= 1 / 500) & (pl.col("after") <= 1 / 500)
    return amounts.join(assets.filter(tooLarge | tooSmall), on=["stockCode", "_period"], how="anti")


def _accountAmount(accountSpecs: AccountSpecs, name: str, column: str) -> pl.Expr:
    """한 보고서의 행 묶음에서 계정 금액 하나를 선택한다.

    표준계정코드가 있는 행을 먼저 사용한다. 같은 이름의 행이 주당이익이나 소계인 회사가 있다.
    """
    ids, names, divisions = accountSpecs[name]
    amount = pl.col(column)
    usable = pl.col("sj_div").is_in(divisions) & amount.is_not_null()
    codes = [[code] for code in ids] if isinstance(ids, tuple) else [ids]
    return pl.coalesce(
        *[amount.filter(usable & pl.col("account_id").is_in(group)).first() for group in codes],
        amount.filter(usable & nameMatches(names)).first(),
    )


def _restated(filed: str, later: str) -> pl.Expr:
    """두 보고서가 같은 기간에 공시한 금액이 1%보다 크게 다른지. 한쪽이 없으면 ``None`` 이다."""
    return _restatedRatio(filed, later).abs() > _RESTATED_RATIO


def _restatedRatio(filed: str, later: str) -> pl.Expr:
    """나중 보고서가 금액을 재작성한 비율."""
    return (pl.col(later) - pl.col(filed)) / pl.max_horizontal(pl.col(filed).abs(), pl.col(later).abs(), pl.lit(1.0))


def _comparableCumulative(table: pl.DataFrame, flows: list[str]) -> pl.DataFrame:
    """분기마다 그 사업연도의 사업보고서 금액에서 뺄 수 있는 누적(``<이름>Cumulative``)을 추가한다.

    사업을 분할하거나 매각하면 그다음 보고서부터 그 사업을 제외하므로 분기보고서의 누적과 사업보고서의 기준이 다르다.
    삼성바이오로직스는 2025년 3분기 누적 매출 4.25조 원을 2026년 보고서에서 3.27조 원으로 재작성했다. 원래 누적을 빼면 2025년
    4분기가 0.31조 원이 된다. 사업보고서가 먼저 기준을 변경했으면 그 전년 금액도 같은 비율로 재작성하므로, 사업보고서가 전년
    금액을 재작성한 비율에서 분기보고서가 이미 반영한 비율을 뺀 값이 이번 재작성의 절반을 넘으면 재작성한 누적을 사용한다.

    계정마다 따로 판단하면 매출과 영업이익의 기준이 달라진다(AK홀딩스). 매출, 영업이익, 당기순이익 가운데 재작성한 첫 계정으로
    회사와 기간마다 한 번 판단한다. 누적 매출이 연간 매출보다 크면 재작성한 누적을 사용하고, 부호만 반대로 제출한 계정은
    나중 금액을 사용한다(카프로). 다음 해 1분기 보고서가 전년 매출을 재작성하지 않았고 남은 기간의 매출이 원래 누적의 속도에
    더 가까우면, 사업보고서가 나온 다음에 재작성한 것이므로 원래 누적을 사용한다(한국첨단솔루션 2025년).
    """
    basis = list(BASIS_ACCOUNTS)
    columns = [f"{name}{kind}" for name in basis for kind in ("", "Later")]

    def _shifted(offset: int, tag: str) -> pl.DataFrame:
        return table.select("stockCode", pl.col("_period") + offset, *[pl.col(c).alias(f"{c}{tag}") for c in columns])

    annual = table.filter("_annual")
    quarters = (
        table.filter(~pl.col("_annual"))
        .join(
            pl.concat(
                annual.select(
                    "stockCode",
                    pl.col("_period") - back,
                    pl.lit(4 - back).alias("_elapsed"),
                    *[pl.col(c).alias(f"{c}Annual") for c in columns],
                )
                for back in (1, 2, 3)
            ),
            on=["stockCode", "_period"],
        )
        .join(_shifted(4, "Before"), on=["stockCode", "_period"], how="left")
        .join(
            pl.concat(
                annual.select(
                    "stockCode", pl.col("_period") + 4 - back, *[pl.col(c).alias(f"{c}AnnualBefore") for c in columns]
                )
                for back in (1, 2, 3)
            ),
            on=["stockCode", "_period"],
            how="left",
        )
        .join(
            pl.concat(
                table.select(
                    "stockCode",
                    pl.col("_period") + elapsed - 1,
                    pl.lit(elapsed).alias("_elapsed"),
                    pl.col("~revenue", "~revenueLater").name.suffix("First"),
                )
                for elapsed in (1, 2, 3)
            ),
            on=["stockCode", "_period", "_elapsed"],
            how="left",
        )
    )

    def _applied(name: str) -> pl.Expr:
        ahead = _restatedRatio(f"{name}AnnualBefore", f"{name}LaterAnnualBefore").fill_null(0)
        known = _restatedRatio(f"{name}Before", f"{name}LaterBefore").fill_null(0)
        return (ahead - known).abs() > _restatedRatio(name, f"{name}Later").abs() / 2

    decided = pl.coalesce(
        *[pl.when(_restated(name, f"{name}Later")).then(_applied(name)) for name in basis], pl.lit(False)
    )
    filed, later, whole = pl.col("~revenue"), pl.col("~revenueLater"), pl.col("~revenueAnnual")
    exceeded = ((filed > whole) & (later <= whole)).fill_null(False)

    def _paceGap(amount: pl.Expr) -> pl.Expr:
        rest = amount * (4 - pl.col("_elapsed")) / pl.col("_elapsed")
        return pl.when(amount > 0).then((whole - amount - rest).abs() / rest)

    restatedAfterward = (_restatedRatio("~revenueFirst", "~revenueLaterFirst").abs() <= _RESTATED_RATIO) & (
        _paceGap(filed) < _paceGap(later)
    )
    applied = exceeded | (decided & ~restatedAfterward.fill_null(False))
    chosen = quarters.select("stockCode", "_period", applied.alias("_laterBasis"))

    def _choose(name: str) -> pl.Expr:
        own, next_ = pl.col(name), pl.col(f"{name}Later")
        reversed_ = _restated(name, f"{name}Later") & ((own + next_).abs() <= own.abs() * _RESTATED_RATIO)
        return (
            pl.when(pl.col("_laterBasis").fill_null(False) | reversed_.fill_null(False))
            .then(pl.coalesce(next_, own))
            .otherwise(pl.coalesce(own, next_))
            .alias(f"{name}Cumulative")
        )

    return (
        table.join(chosen, on=["stockCode", "_period"], how="left")
        .with_columns(map(_choose, flows))
        .drop("_laterBasis")
    )


def _periodTable(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사와 분기마다 한 행으로 계정 금액을 정리한다.

    보고서가 수집되지 않은 기간은 다음 해 보고서에 함께 공시된 전년 금액을 사용한다. 두 금액은 약 96% 일치하고 나머지는 재작성
    금액이다.

    - ``<이름>``: 흐름 계정은 보고서의 연초 누적이나 연간 금액, 잔액 계정은 기말 금액.
    - ``<이름>Later``: 다음 해 보고서에 공시된 이 기간의 금액.
    - ``<이름>Cumulative``: 사업보고서에서 뺄 누적. :func:`_comparableCumulative` 를 따른다.
    - ``<이름>Quarter``: 석 달 금액. 다음 해에 재작성했으면 재작성한 금액이므로, 다음 해 같은 분기와 기준이 같다.
    - ``<이름>QuarterYearAgo``: 전년 같은 분기의 석 달 금액. 기준이 같은 금액이 공시되지 않았으면 ``None`` 이다.
    """
    if not accountSpecs:
        raise ValueError("accountSpecs는 비어 있을 수 없습니다")
    for name, (_ids, _names, divisions) in accountSpecs.items():
        if not divisions or (divisions & _FLOW_DIVS and divisions - _FLOW_DIVS):
            raise ValueError(f"{name}: 흐름과 잔액 중 한쪽의 sj_div만 지정해야 합니다: {divisions}")
    missing = sorted(_ACCOUNT_COLUMNS - set(rows.columns))
    if missing:
        raise ValueError(f"계정 금액 계산에 필요한 컬럼이 없습니다: {', '.join(missing)}")

    amounts = _dropMisfiledReports(_reportScope(_periodAmounts(rows)))
    for total, owners, other, divs in _OWNERS_SHARES:
        if any(owners[0] & set(spec[0]) for spec in accountSpecs.values()):
            amounts = _labelOwners(amounts, total, owners, other, divs)
    accountSpecs = {**accountSpecs, **BASIS_ACCOUNTS}
    names = list(accountSpecs)
    flows = [name for name in names if accountSpecs[name][2] & _FLOW_DIVS]
    sources = {name: (name, "_cumulative") for name in names} | {f"{n}Quarter": (n, "_quarter") for n in flows}
    reported = amounts.group_by("stockCode", "_period", maintain_order=True).agg(
        pl.col("_annual").any(),
        *[_accountAmount(accountSpecs, name, source).alias(c) for c, (name, source) in sources.items()],
        *[
            _accountAmount(accountSpecs, name, f"{source}Compared").alias(f"{c}Later")
            for c, (name, source) in sources.items()
        ],
    )
    laterNames = [f"{c}Later" for c in sources]
    later = reported.select(
        "stockCode", pl.col("_period") - 4, pl.col("_annual").alias("_annualLater"), *laterNames
    ).filter(pl.any_horizontal(pl.col(laterNames).is_not_null()))
    table = (
        reported.drop(laterNames)
        .join(later, on=["stockCode", "_period"], how="full", coalesce=True)
        .with_columns(pl.coalesce("_annual", "_annualLater").alias("_annual"))
        .drop("_annualLater")
        .join(amounts.select("stockCode", "currency", "_latest").unique(), on="stockCode")
    )
    stocks = [name for name in names if name not in flows]
    table = _comparableCumulative(table, flows).with_columns(
        *[pl.coalesce(f"{name}Later", name).alias(name) for name in stocks],
        *[pl.coalesce(name, f"{name}Later").alias(name) for name in flows],
    )

    def _beside(offset: int, columns: list[str], tag: str) -> pl.DataFrame:
        """같은 회사의 ``offset`` 분기 전 금액을 각 행에 추가한다."""
        moved = table.select("stockCode", pl.col("_period") + offset, *[pl.col(c).alias(f"{c}{tag}") for c in columns])
        return table.join(moved, on=["stockCode", "_period"], how="left")

    cumulative = [f"{name}{kind}" for name in flows for kind in ("", "Later", "Cumulative")]
    table = _beside(1, ["_annual", *cumulative], "Previous").with_columns(
        pl.when("_annual")
        .then(pl.col(name) - pl.col(f"{name}CumulativePrevious"))
        .otherwise(
            pl.coalesce(
                f"{name}QuarterLater",
                pl.when(~pl.col("_annualPrevious")).then(pl.col(f"{name}Later") - pl.col(f"{name}LaterPrevious")),
                f"{name}Quarter",
                pl.when(~pl.col("_annualPrevious")).then(pl.col(name) - pl.col(f"{name}Previous")),
            )
        )
        .alias(f"{name}Quarter")
        for name in flows
    )
    table = _beside(4, [f"{name}{kind}" for name in flows for kind in ("", "Later", "Quarter")], "YearAgo")
    return table.with_columns(
        pl.when(~(pl.col("_annual") & _restated(f"{name}YearAgo", f"{name}LaterYearAgo")).fill_null(False))
        .then(f"{name}QuarterYearAgo")
        .alias(f"{name}QuarterYearAgo")
        for name in flows
    ).sort("stockCode", "_period")


def _quarterLabel() -> pl.Expr:
    """``_period`` 정수를 ``"2026Q3"`` 형식으로 변환한다."""
    return pl.format("{}Q{}", pl.col("_period") // 4, pl.col("_period") % 4 + 1)


def latestAccountValues(
    rows: pl.DataFrame,
    accountSpecs: AccountSpecs,
    *,
    yearsBack: int = 0,
    window: str = "year",
) -> pl.DataFrame:
    """회사마다 최신 보고서 기준의 계정값을 한 행으로 만든다. 흐름은 최근 12개월, 잔액은 최신 기말이다.

    최근 12개월은 ``당해 누적 + 직전 사업보고서 연간 - 전년 동기 누적`` 이다. 세 금액 중 하나라도 없으면 ``None`` 이다.
    한 분기 금액이나 누적 금액으로 대체하지 않는다.

    Args:
        rows: 재무제표 행. ``stockCode``, ``bsns_year``, ``sj_div``, ``fs_nm``, ``account_id``, ``account_nm``,
            ``thstrm_amount`` 가 필요하다. 기간 열이 없으면 모두 사업보고서로 계산한다.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``. ``sj_divs`` 는 흐름 표나 재무상태표 중
            한쪽만 담는다.
        yearsBack: 최신 보고서에서 몇 년 전 같은 분기를 기준으로 계산할지.
        window: ``"year"`` 는 최근 12개월, ``"quarter"`` 는 그 분기 석 달 금액, ``"quarterYearAgo"`` 는 그 보고서에 함께
            공시된 전년 같은 분기의 석 달 금액이다.

    Returns:
        ``stockCode``, ``currency`` (공시 통화), ``asOf`` (예: ``"2026Q3"``) 와 ``accountSpecs`` 이름의 금액 열.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.

    Example:
        >>> latestAccountValues(rows, {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})})  # doctest: +SKIP
    """
    suffix = {"year": "", "quarter": "Quarter", "quarterYearAgo": "QuarterYearAgo"}.get(window)
    if suffix is None:
        raise ValueError(f"window는 'year', 'quarter', 'quarterYearAgo' 중 하나여야 합니다: {window!r}")
    if not suffix:
        return (
            trailingAccountValues(rows, accountSpecs)
            .filter(pl.col("_period") == pl.col("_latest") - 4 * yearsBack)
            .drop("_period", "_latest")
        )
    flows = [name for name, spec in accountSpecs.items() if spec[2] & _FLOW_DIVS]
    return (
        _periodTable(rows, accountSpecs)
        .filter(pl.col("_period") == pl.col("_latest") - 4 * yearsBack)
        .select(
            "stockCode",
            "currency",
            _quarterLabel().alias("asOf"),
            *[pl.col(f"{name}{suffix}" if name in flows else name).alias(name) for name in accountSpecs],
        )
    )


def trailingAccountValues(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사와 분기마다 그 분기까지의 최근 12개월 금액과 분기말 잔액을 한 행으로 만든다.

    Args:
        rows: :func:`latestAccountValues` 와 같은 재무제표 행.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``.

    Returns:
        ``stockCode``, ``currency``, ``asOf``, ``_period`` (분기 순번), ``_latest`` (회사의 최신 분기 순번)와
        ``accountSpecs`` 이름의 금액 열. 12개월을 계산할 수 없는 금액은 ``None`` 이다.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.

    Example:
        >>> trailingAccountValues(rows, {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})})  # doctest: +SKIP
    """
    table = _periodTable(rows, accountSpecs)
    flows = [name for name, spec in accountSpecs.items() if spec[2] & _FLOW_DIVS]
    yearAgo = table.filter(~pl.col("_annual")).select(
        "stockCode", pl.col("_period") + 4, *[pl.col(f"{name}Cumulative").alias(f"{name}Subtracted") for name in flows]
    )
    annual = table.filter("_annual")
    lastAnnual = (
        pl.concat(
            annual.select(
                "stockCode",
                pl.col("_period") + ahead,
                pl.lit(ahead).alias("_ahead"),
                *[pl.col(name).alias(f"{name}Annual") for name in flows],
            )
            for ahead in (1, 2, 3)
        )
        .sort("_ahead")
        .unique(subset=["stockCode", "_period"], keep="first", maintain_order=True)
        .drop("_ahead")
    )

    def _rolling(name: str) -> pl.Expr:
        total = pl.col(name) + pl.col(f"{name}Annual") - pl.col(f"{name}Subtracted")
        if accountSpecs[name][0] == REVENUE_IDS:
            total = pl.when(total >= pl.col(name)).then(total)
        return pl.when("_annual").then(pl.coalesce(f"{name}Later", name)).otherwise(total).alias(name)

    return (
        table.join(yearAgo, on=["stockCode", "_period"], how="left")
        .join(lastAnnual, on=["stockCode", "_period"], how="left")
        .select(
            "stockCode",
            "currency",
            _quarterLabel().alias("asOf"),
            "_period",
            "_latest",
            *[_rolling(name) if name in flows else pl.col(name) for name in accountSpecs],
        )
        .sort("stockCode", "_period")
    )


def companyAmounts(filed: pl.DataFrame, fiscalMonth: int = 12) -> pl.DataFrame:
    """한 회사의 공시 재무제표에서 분기마다 최근 12개월 금액과 분기말 잔액을 구한다.

    산업지도와 스캔이 사용하는 계산과 같으므로 패키지의 재무비율이 화면과 일치한다.

    Args:
        filed: 회사의 ``dart/finance`` 원본 frame.
        fiscalMonth: 결산월. :func:`dartlab.providers.dart.finance.fiscal.filedFiscalMonth` 의 값이다.

    Returns:
        ``asOf`` (예: ``"2026Q3"``)와 ``HEADLINE_ACCOUNTS`` 이름의 금액 열. 계산할 수 없으면 빈 표다.

    Raises:
        없음.

    Example:
        >>> companyAmounts(pl.DataFrame()).is_empty()
        True
    """
    from dartlab.providers.dart.finance.fiscal import calendarizeFiscalColumns

    if filed.is_empty() or not (_ACCOUNT_COLUMNS - {"stockCode", "fs_nm"}) <= set(filed.columns):
        return pl.DataFrame(schema={"asOf": pl.Utf8, **dict.fromkeys(HEADLINE_ACCOUNTS, pl.Float64)})
    consolidated = pl.when(pl.col("fs_div") == "CFS").then(pl.lit("연결재무제표")).otherwise(pl.lit("재무제표"))
    rows = (
        filed.with_columns(pl.col(pl.Categorical).cast(pl.Utf8))
        .filter(pl.col("sj_div").is_in([*_FLOW_DIVS, "BS"]))
        .with_columns(pl.lit("").alias("stockCode"), consolidated.alias("fs_nm"))
    )
    rows = calendarizeFiscalColumns(rows, fiscalMonth)
    if rows.is_empty():
        return pl.DataFrame(schema={"asOf": pl.Utf8, **dict.fromkeys(HEADLINE_ACCOUNTS, pl.Float64)})
    return trailingAccountValues(rows, HEADLINE_ACCOUNTS).select("asOf", *HEADLINE_ACCOUNTS)


def annualAccountValues(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사마다 사업보고서의 연간 금액과 기말 잔액을 연도별 한 행으로 만든다.

    Args:
        rows: :func:`latestAccountValues` 와 같은 재무제표 행.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``.

    Returns:
        ``stockCode``, ``currency`` (공시 통화), ``year`` (보고 기간이 끝난 해, 정수. 2026년 3월에
        끝나는 사업연도는 2026)와 ``accountSpecs`` 이름의 금액 열.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.

    Example:
        >>> annualAccountValues(rows, {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})})  # doctest: +SKIP
    """
    return (
        _periodTable(rows, accountSpecs)
        .filter("_annual")
        .select(
            "stockCode",
            "currency",
            (pl.col("_period") // 4).alias("year"),
            *[pl.coalesce(f"{name}Later", name).alias(name) for name in accountSpecs],
        )
    )


def quarterAccountValues(rows: pl.DataFrame, accountSpecs: AccountSpecs) -> pl.DataFrame:
    """회사와 분기마다 석 달 금액과 분기말 잔액을 한 행으로 만든다.

    Args:
        rows: :func:`latestAccountValues` 와 같은 재무제표 행.
        accountSpecs: 이름 → ``(account_ids, account_names, sj_divs)``.

    Returns:
        ``stockCode``, ``currency`` (공시 통화), ``asOf`` (예: ``"2026Q3"``) 와 ``accountSpecs`` 이름의 금액 열.
        사업보고서가 있는 분기의 석 달 금액은 연간에서 직전 누적을 차감한 금액이다.

    Raises:
        ValueError: ``accountSpecs`` 가 비었거나, 필요한 열이 없거나, 흐름과 잔액을 섞은 spec 인 경우.

    Example:
        >>> quarterAccountValues(rows, {"revenue": (REVENUE_IDS, REVENUE_NMS, {"IS", "CIS"})})  # doctest: +SKIP
    """
    flows = {name for name, spec in accountSpecs.items() if spec[2] & _FLOW_DIVS}
    return _periodTable(rows, accountSpecs).select(
        "stockCode",
        "currency",
        _quarterLabel().alias("asOf"),
        *[pl.col(f"{name}Quarter" if name in flows else name).alias(name) for name in accountSpecs],
    )


def coveredPeriods(filed: pl.Series, limit: int) -> list:
    """회사마다 공시한 기간을 모은 열에서, 가장 많이 공시된 기간의 절반 이상을 확보한 최근 ``limit`` 개를 선택한다.

    결산월이 다른 몇 개 회사만 공시한 해나 분기를 시장 전체의 마지막 기간으로 표시하지 않는다.

    Args:
        filed: 회사와 기간마다 한 행인 표의 기간 열.
        limit: 반환할 기간 수.

    Returns:
        오래된 기간부터 정렬한 목록.

    Raises:
        없음.

    Example:
        >>> coveredPeriods(pl.Series("year", [2024, 2024, 2025, 2025, 2026]), 2)
        [2025, 2026]
    """
    counts = filed.value_counts()
    if counts.is_empty():
        return []
    enough = counts.filter(pl.col("count") >= pl.col("count").max() * 0.5)
    return sorted(enough[filed.name].to_list())[-limit:]
