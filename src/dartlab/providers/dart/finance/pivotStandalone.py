"""DART finance 누적 금액을 분기 단독(standalone) 금액으로 변환한다.

``pivot.py`` 정규화 단계 가운데 누적 금액을 다루는 부분이다.

1. ``repairCfQuarterAmounts``: 현금흐름표 2·3분기 당기금액에 들어간 손익계산서 3개월
   값을 누적 값으로 수정한다(연결·별도 선택 전).
2. ``_linkRenamedAccounts``: 한 해 안에서 분기마다 계정 ID가 달라진 표준 계정을 한
   누적 계열로 연결한다.
3. ``_normalizeQ4``: IS/CIS/CF 누적 값에서 직전 분기 누적 값을 차감해 분기 단독 값을
   계산한다.
"""

from __future__ import annotations

import polars as pl

from dartlab.providers.dart.finance.mapper import AccountMapper
from dartlab.providers.dart.parse.amount import parseAmountExpr

QUARTER_ORDER = {"1분기": 1, "2분기": 2, "3분기": 3, "4분기": 4}

_STANDARD_ID_PREFIXES = ("ifrs-full_", "ifrs_", "dart_")
_LINKED_IDENTITY_PREFIX = "snake|"


def repairCfQuarterAmounts(df: pl.DataFrame) -> pl.DataFrame:
    """CF 2·3분기 당기금액에 들어간 손익계산서 3개월 값을 누적 값으로 변경한다.

    DART 원본의 많은 회사가 현금흐름표 2·3분기의 당기순이익(ifrs-full_ProfitLoss) 같은
    손익 계정 thstrm_amount에 누적이 아니라 손익계산서의 3개월 값을 넣는다(삼성전자
    2023년 3분기 이후). 현금흐름표 금액은 누적이므로, 같은 연도·보고서·fs_div에서 같은
    계정 ID를 가진 손익계산서 행의 3개월 값(thstrm_amount)과 같고 누적 값
    (thstrm_add_amount)과 다르면 그 누적 값으로 변경한다. 0과 계정 ID가 없는 사내
    계정은 대상에서 제외한다.

    Args:
        df: 연결·별도 선택 전의 DART finance frame.

    Returns:
        현금흐름표 행의 thstrm_amount를 바로잡은 frame. 필요한 컬럼이 없으면 입력 그대로.

    Raises:
        없음.

    Example:
        >>> raw = pl.DataFrame({"sj_div": ["IS", "CF"], "account_id": ["ifrs-full_ProfitLoss"] * 2,
        ...     "bsns_year": ["2024"] * 2, "reprt_nm": ["2분기"] * 2,
        ...     "thstrm_amount": ["30", "30"], "thstrm_add_amount": ["50", None]})
        >>> repairCfQuarterAmounts(raw)["thstrm_amount"].to_list()
        ['30', '50']
    """
    required = {"sj_div", "account_id", "bsns_year", "reprt_nm", "thstrm_amount", "thstrm_add_amount"}
    if not required.issubset(df.columns):
        return df
    keys = ["bsns_year", "reprt_nm", "account_id"]
    keys.extend(col for col in ("fs_div", "currency", "rcept_no") if col in df.columns)
    midYear = pl.col("reprt_nm").is_in(["2분기", "3분기"])
    accountId = pl.col("account_id").cast(pl.Utf8).fill_null("").str.strip_chars()
    standardId = ~accountId.is_in(["", "-표준계정코드 미사용-"])
    income = (
        df.filter(pl.col("sj_div").is_in(["IS", "CIS"]) & midYear & standardId)
        .select(
            *keys,
            parseAmountExpr("thstrm_amount").alias("_quarterAmount"),
            parseAmountExpr("thstrm_add_amount").alias("_yearToDate"),
            pl.col("thstrm_add_amount").cast(df.schema["thstrm_amount"]).alias("_yearToDateText"),
        )
        .filter(
            pl.col("_quarterAmount").is_not_null()
            & pl.col("_yearToDate").is_not_null()
            & (pl.col("_quarterAmount") != 0)
            & (pl.col("_quarterAmount") != pl.col("_yearToDate"))
        )
        .group_by(keys)
        .agg(
            pl.col("_quarterAmount").first(),
            pl.col("_yearToDateText").first(),
            pl.col("_quarterAmount").n_unique().alias("_quarterKinds"),
            pl.col("_yearToDate").n_unique().alias("_yearToDateKinds"),
        )
        .filter((pl.col("_quarterKinds") == 1) & (pl.col("_yearToDateKinds") == 1))
        .drop("_quarterKinds", "_yearToDateKinds")
    )
    if income.is_empty():
        return df
    joined = df.join(income, on=keys, how="left", maintain_order="left")
    repair = (
        (pl.col("sj_div") == "CF")
        & midYear
        & pl.col("_quarterAmount").is_not_null()
        & (parseAmountExpr("thstrm_amount") == pl.col("_quarterAmount"))
    )
    return joined.with_columns(
        pl.when(repair).then(pl.col("_yearToDateText")).otherwise(pl.col("thstrm_amount")).alias("thstrm_amount")
    ).drop("_quarterAmount", "_yearToDateText")


def _linkRenamedAccounts(df: pl.DataFrame) -> pl.DataFrame:
    """분기마다 계정 ID가 달라진 표준 손익·현금흐름 계정을 한 누적 계열로 연결한다.

    KB금융은 2023년 1~3분기 연결 영업이익을 ``ifrs-full_ProfitLossFromOperatingActivities``로,
    4분기를 ``dart_OperatingIncomeLoss``로 공시한다. 계정 ID로만 계열을 나누면 4분기
    행의 직전 분기 누적 값이 없어 분기 단독 값이 비고, 같은 snakeId로 연결되는 다른
    줄('신용손실충당금 반영전 영업이익')의 값이 그 자리를 채운다.

    같은 연도·재무제표에서 표준 접두(ifrs-full_, ifrs_, dart_) 계정 ID를 다음 조건을 모두
    만족할 때만 snakeId 계열 하나로 연결한다. 계정 ID 단위로 연결하므로 같은 계정 ID의
    행은 계정명이 분기마다 달라도 한 계열에 남는다.

    1. 계정 ID의 모든 행이 계정 ID와 계정명으로 같은 snakeId 하나에 연결된다.
    2. 그 snakeId로 연결되는 표준 계정 ID가 둘 이상이고, 한 분기에는 하나뿐이다.
    3. 계정명에서 공백과 괄호 안 글자('(손실)', '(감소)')를 지운 이름이 모두 같다.
       계정명이 다르면 합계와 하위 줄처럼 다른 줄일 수 있어 연결하지 않는다.
    4. 접두를 지운 계정 ID 하나가 다른 계정 ID를 포함하지 않는다.
       ``IncreaseDecreaseInCashAndCashEquivalents``(환율변동효과 포함)와
       ``IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges``
       (환율변동효과 반영 전)처럼 한정어가 붙은 ID는 측정 범위가 다른 개념이다.

    사내 계정과 표준계정코드 미사용 행, 재무상태표는 변경하지 않는다.

    Args:
        df: ``_accountIdentity``와 ``_qOrd`` 컬럼을 계산한 finance frame.

    Returns:
        연결한 계정 ID 행의 ``_accountIdentity``를 snakeId 계열로 변경한 frame. 계정명
        컬럼이 없으면 입력 그대로.

    Raises:
        없음.

    Example:
        >>> raw = pl.DataFrame({"sj_div": ["IS", "IS"], "bsns_year": ["2023"] * 2,
        ...     "reprt_nm": ["3분기", "4분기"], "_qOrd": [3, 4],
        ...     "account_id": ["ifrs-full_ProfitLossFromOperatingActivities", "dart_OperatingIncomeLoss"],
        ...     "account_nm": ["영업이익", "영업이익(손실)"],
        ...     "_accountIdentity": ["ifrs-full_ProfitLossFromOperatingActivities", "dart_OperatingIncomeLoss"]})
        >>> _linkRenamedAccounts(raw)["_accountIdentity"].n_unique()
        1
    """
    if "account_nm" not in df.columns:
        return df
    idKey = pl.col("account_id").cast(pl.Utf8).fill_null("").str.strip_chars()
    nameKey = pl.col("account_nm").cast(pl.Utf8).fill_null("").str.strip_chars()
    lowered = idKey.str.to_lowercase()
    standardId = pl.any_horizontal([lowered.str.starts_with(prefix) for prefix in _STANDARD_ID_PREFIXES])
    flowRow = pl.col("sj_div").is_in(["IS", "CIS", "CF"]) & standardId
    flow = df.filter(flowRow).select(
        "bsns_year",
        "sj_div",
        "_qOrd",
        "_accountIdentity",
        idKey.alias("_idKey"),
        nameKey.alias("_nameKey"),
        nameKey.str.replace_all(r"\([^)]*\)", "").str.replace_all(r"\s+", "").alias("_plainName"),
    )
    if flow.is_empty():
        return df
    pairs = flow.select("_idKey", "_nameKey").unique()
    mapper = AccountMapper.get()
    concepts = [mapper.map(accountId, accountNm) for accountId, accountNm in pairs.iter_rows()]
    pairs = pairs.with_columns(pl.Series("_concept", concepts, dtype=pl.Utf8))
    flow = flow.join(pairs, on=["_idKey", "_nameKey"], how="left")
    statement = ["bsns_year", "sj_div"]
    perAccount = (
        flow.group_by([*statement, "_accountIdentity"])
        .agg(pl.col("_concept").n_unique().alias("_conceptKinds"), pl.col("_concept").first())
        .filter((pl.col("_conceptKinds") == 1) & pl.col("_concept").is_not_null())
        .drop("_conceptKinds")
    )
    mapped = flow.filter(pl.col("_concept").is_not_null())
    crowded = (
        mapped.group_by([*statement, "_concept", "_qOrd"])
        .agg(pl.col("_accountIdentity").n_unique().alias("_accounts"))
        .filter(pl.col("_accounts") > 1)
        .select(*statement, "_concept")
        .unique()
    )
    chains = (
        mapped.group_by([*statement, "_concept"])
        .agg(
            pl.col("_accountIdentity").n_unique().alias("_accounts"),
            pl.col("_plainName").n_unique().alias("_names"),
        )
        .join(
            perAccount.group_by([*statement, "_concept"]).agg(pl.len().alias("_singleConceptAccounts")),
            on=[*statement, "_concept"],
        )
        .filter(
            (pl.col("_accounts") >= 2)
            & (pl.col("_accounts") == pl.col("_singleConceptAccounts"))
            & (pl.col("_names") == 1)
        )
        .join(crowded, on=[*statement, "_concept"], how="anti")
        .select(*statement, "_concept")
    )
    if chains.is_empty():
        return df
    localIds = (
        mapped.join(chains, on=[*statement, "_concept"], how="semi")
        .select(
            *statement,
            "_concept",
            pl.col("_idKey").str.to_lowercase().str.replace(r"^(ifrs-full_|ifrs_|dart_)", "").alias("_localId"),
        )
        .unique()
        .group_by([*statement, "_concept"])
        .agg(pl.col("_localId"))
    )
    qualified = [
        (year, sj, concept)
        for year, sj, concept, ids in localIds.iter_rows()
        if any(a != b and a in b for a in ids for b in ids)
    ]
    if qualified:
        chains = chains.join(
            pl.DataFrame(qualified, schema=chains.schema, orient="row"), on=[*statement, "_concept"], how="anti"
        )
        if chains.is_empty():
            return df
    linked = perAccount.join(chains, on=[*statement, "_concept"], how="semi").select(
        *statement,
        "_accountIdentity",
        pl.concat_str([pl.lit(_LINKED_IDENTITY_PREFIX), pl.col("_concept")]).alias("_linkedIdentity"),
    )
    return (
        df.join(linked, on=[*statement, "_accountIdentity"], how="left", maintain_order="left")
        .with_columns(pl.coalesce("_linkedIdentity", "_accountIdentity").alias("_accountIdentity"))
        .drop("_linkedIdentity")
    )


def _resolveRepeatedFlows(df: pl.DataFrame, groupKey: list[str]) -> pl.DataFrame:
    """피벗과 다음 분기 차감에 같은 행을 사용한다. 같은 판본에서 상충하는 금액은 보류한다."""
    keys = [*groupKey, "_qOrd"]
    flow = pl.col("sj_div").is_in(["IS", "CIS", "CF"])
    if not df.select((flow & pl.struct(keys).is_duplicated()).any()).item():
        return df

    amount = pl.col("thstrm_amount")
    cumulative = pl.col("thstrm_add_amount")
    conflict = flow & (
        (amount.drop_nulls().n_unique().over(keys) > 1) | (cumulative.drop_nulls().n_unique().over(keys) > 1)
    )
    # 동일액의 복제 행이나 빈 행은 한 번만 사용한다. 상충하는 원문은 추적을 위해 보존한다.
    df = df.with_columns(conflict.alias("_ambiguousAmount"))
    ambiguous = pl.col("_ambiguousAmount")
    return (
        df.sort([*keys, amount.is_null(), cumulative.is_null()], maintain_order=True)
        .filter(~flow | ambiguous | pl.struct(keys).is_first_distinct())
        .with_columns(
            pl.when(~ambiguous | (pl.col("sj_div") != "CF")).then(amount).alias("thstrm_amount"),
            pl.when(~ambiguous).then(cumulative).alias("thstrm_add_amount"),
        )
    )


def _normalizeQ4(df: pl.DataFrame) -> pl.DataFrame:
    """IS/CIS/CF 누적값 → standalone(분기 단독) 변환.

    DART 원본 데이터 구조:
    - thstrm_amount: 당기금액 (IS/CIS: 누적, CF: 누적, BS: 시점잔액)
    - thstrm_add_amount: 당기추가금액 (IS/CIS Q4 사업보고서 전용 — 연간 누적)

    Standalone 변환 로직:
    - BS: 시점 잔액이므로 thstrm_amount 그대로
    - CF: Q1은 그대로, Q2~Q4는 전분기 thstrm_amount 차분. 취득액의 부호가 보고서마다 다르면(LG화학 2025년
      1~3분기 음수, 연간 양수) 최신 보고서의 부호에 맞추어 차분한다
    - IS/CIS:
      - Q1: thstrm_amount 그대로 (없으면 thstrm_add_amount fallback)
      - Q2~Q3: thstrm_add_amount - 전분기 thstrm_add_amount
        (thstrm_amount가 null이거나 thstrm_add_amount와 같으면 누적 기반)
      - Q4 특수: thstrm_add_amount가 없으면 thstrm_amount를 Q4 누적으로 간주
        → thstrm_amount - 전분기 thstrm_add_amount로 standalone 추출

    Fallback 경로:
    - thstrm_add_amount null + Q4 IS/CIS → thstrm_amount로 대체 후 차분
    - 전분기 값 null → None (standalone 계산 불가)
    """
    df = df.with_columns(pl.col("reprt_nm").replace(QUARTER_ORDER).cast(pl.Int32).alias("_qOrd"))

    # 문자열 금액 → Float64 변환 (빈 문자열, "-" → null)
    for col in ["thstrm_amount", "thstrm_add_amount"]:
        if col in df.columns:
            df = df.with_columns(parseAmountExpr(col).alias(col))
        else:
            df = df.with_columns(pl.lit(None).cast(pl.Float64).alias(col))

    accountId = pl.col("account_id").cast(pl.Utf8).fill_null("").str.strip_chars()
    if "account_nm" in df.columns:
        detail = (
            pl.col("account_detail").cast(pl.Utf8).fill_null("").str.strip_chars()
            if "account_detail" in df.columns
            else pl.lit("")
        )
        df = df.with_columns(
            pl.when(accountId.is_in(["", "-표준계정코드 미사용-"]))
            .then(
                pl.concat_str(
                    [accountId, pl.col("account_nm").cast(pl.Utf8).fill_null("").str.strip_chars(), detail],
                    separator="|",
                )
            )
            .otherwise(accountId)
            .alias("_accountIdentity")
        )
    else:
        df = df.with_columns(accountId.alias("_accountIdentity"))

    df = _linkRenamedAccounts(df)
    if "currency" in df.columns:
        df = df.with_columns(pl.col("currency").cast(pl.String).str.strip_chars())
    elif "rcept_no" in df.columns:
        df = df.with_columns(pl.lit(None, dtype=pl.String).alias("currency"))
    if "currency" in df.columns:
        # 통화를 확인할 수 없는 손익은 분기·누적·연간 계산에서 모두 보류한다.
        unknownCurrency = pl.col("sj_div").is_in(["IS", "CIS"]) & (pl.col("currency").fill_null("") == "")
        df = df.with_columns(
            pl.when(~unknownCurrency).then(pl.col(name)).alias(name) for name in ("thstrm_amount", "thstrm_add_amount")
        )
    # 연결이 없는 분기에 별도를 표시하더라도 두 기준의 누적액을 차감할 수 없다.
    groupKey = ["bsns_year", "sj_div", "_accountIdentity"]
    groupKey.extend(col for col in ("fs_div", "currency") if col in df.columns)
    # 같은 계열·분기에 행이 둘 이상이면 원본 순서를 유지해야 피벗이 매번 같은 행을 선택한다.
    df = df.sort(groupKey + ["_qOrd"], maintain_order=True)

    # Q4 IS/CIS: thstrm_add_amount가 null이면 thstrm_amount를 연간 누적으로 간주
    df = df.with_columns(
        pl.when(
            pl.col("sj_div").is_in(["IS", "CIS"])
            & (pl.col("reprt_nm") == "4분기")
            & pl.col("thstrm_add_amount").is_null()
        )
        .then(pl.col("thstrm_amount"))
        .otherwise(pl.col("thstrm_add_amount"))
        .alias("thstrm_add_amount")
    )

    df = _resolveRepeatedFlows(df, groupKey)
    # 실제 직전 분기만 차감한다. 존재하는 바로 앞 행을 사용하면 Q2 결손 시
    # Q3에서 Q1을 빼는 잘못된 standalone 값이 만들어진다.
    df = df.with_columns(
        pl.col("_qOrd").shift(1).over(groupKey).alias("_prevQOrd"),
        pl.col("thstrm_add_amount").shift(1).over(groupKey).alias("_previousAddCandidate"),
        pl.col("thstrm_amount").shift(1).over(groupKey).alias("_previousAmountCandidate"),
    )  # polars-streaming-unsupported: over
    df = df.with_columns(
        (pl.col("_prevQOrd") == pl.col("_qOrd") - 1).fill_null(False).alias("_hasPrior"),
        pl.when(pl.col("_prevQOrd") == pl.col("_qOrd") - 1)
        .then(pl.col("_previousAddCandidate"))
        .otherwise(None)
        .alias("_prevAdd"),
        pl.when(pl.col("_prevQOrd") == pl.col("_qOrd") - 1)
        .then(pl.col("_previousAmountCandidate"))
        .otherwise(None)
        .alias("_prevAmount"),
    )  # polars-streaming-unsupported: over

    df = df.with_columns(
        pl.when(pl.col("_ambiguousAmount") if "_ambiguousAmount" in df.columns else pl.lit(False))
        .then(None)
        # BS: 시점 잔액 그대로
        .when(pl.col("sj_div") == "BS")
        .then(pl.col("thstrm_amount"))
        # CF: Q1 그대로, Q2~Q4 전분기 차분
        .when(pl.col("sj_div") == "CF")
        .then(
            pl.when((pl.col("currency").fill_null("") != "KRW") if "currency" in df.columns else pl.lit(False))
            .then(None)
            .when(pl.col("_qOrd") == 1)
            .then(pl.col("thstrm_amount"))
            .when(pl.col("_prevAmount").is_null())
            .then(None)
            .when(accountId.str.contains("_PurchaseOf") & (pl.col("thstrm_amount") * pl.col("_prevAmount") < 0))
            .then(pl.col("thstrm_amount") + pl.col("_prevAmount"))
            .otherwise(pl.col("thstrm_amount") - pl.col("_prevAmount"))
        )
        # IS/CIS Q1: thstrm_amount null이면 thstrm_add_amount fallback
        .when((pl.col("reprt_nm") == "1분기") & pl.col("thstrm_amount").is_null())
        .then(pl.col("thstrm_add_amount"))
        # IS/CIS Q2~Q4: 누적 기반 차분 (thstrm_amount가 null이거나 add와 같으면)
        .when(
            (pl.col("reprt_nm") != "1분기")
            & (pl.col("thstrm_amount").is_null() | (pl.col("thstrm_amount") == pl.col("thstrm_add_amount")))
        )
        .then(
            pl.when(pl.col("_prevAdd").is_null()).then(None).otherwise(pl.col("thstrm_add_amount") - pl.col("_prevAdd"))
        )
        # IS/CIS Q4: thstrm_add_amount null fallback — thstrm_amount에서 차분
        .when((pl.col("reprt_nm") == "4분기") & pl.col("thstrm_add_amount").is_null())
        .then(pl.when(pl.col("_prevAdd").is_null()).then(None).otherwise(pl.col("thstrm_amount") - pl.col("_prevAdd")))
        # 기본: thstrm_amount 사용 (IS/CIS Q1 정상 경로)
        .otherwise(pl.col("thstrm_amount"))
        .alias("_normalized_amount")
    )

    df = df.drop(
        [
            "_prevQOrd",
            "_previousAddCandidate",
            "_previousAmountCandidate",
            "_prevAdd",
            "_prevAmount",
            "_qOrd",
            "_accountIdentity",
        ]
    )

    return df
