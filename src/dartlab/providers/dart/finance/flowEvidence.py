"""DART 시트 판본을 선택하고 분기 현금흐름이 실제로 사용한 원문을 연결한다."""

from __future__ import annotations

from datetime import date
from typing import Any, NamedTuple

import polars as pl

from dartlab.core.utils.period import formatPeriod
from dartlab.providers.dart.finance.pivotStandalone import QUARTER_ORDER

_OPERATING = "operating_cashflow"
_ALIAS = "net_cash_flows_from_operating_activities"
_FLOW_IDS = frozenset({_OPERATING, _ALIAS, "purchase_of_property_plant_and_equipment"})
_DEBT_IDS = (
    "dart_CurrentLoansReceived",
    "ifrs-full_CashAndCashEquivalents",
    "ifrs-full_CurrentPortionOfLongtermBorrowings",
    "ifrs-full_NoncurrentPortionOfNoncurrentBondsIssued",
    "ifrs-full_NoncurrentPortionOfNoncurrentLoansReceived",
    "ifrs-full_CurrentBorrowingsAndCurrentPortionOfNoncurrentBorrowings",
    "ifrs-full_LongtermBorrowings",
    "ifrs-full_CurrentLeaseLiabilities",
    "ifrs-full_NoncurrentLeaseLiabilities",
)


def _sourceRevision(stockCode: str) -> tuple:
    """원천 파일 교체와 panel 보완 자료 갱신을 분기 캐시 키에 반영한다."""
    from dartlab.core.dataLoader import _dataDir, resolveShardPath

    revisions = []
    for category in ("finance", "panel"):
        path = resolveShardPath(_dataDir(category), stockCode)
        try:
            stat = path.stat()
        except OSError:
            revisions.append((str(path), None))
        else:
            revisions.append((str(path), stat.st_ino, stat.st_mtime_ns, stat.st_size))
    return tuple(revisions)


def _explicitChanges(df: pl.DataFrame, keys: list[str]) -> pl.DataFrame:
    """명시적 부분 정정은 동일 시트의 직전 접수번호와 일치하는 경우에만 적용한다."""
    output = []
    for sheet in df.partition_by(keys):
        batches = sheet.sort("_availableAt", nulls_last=True).partition_by(["_availableAt", "rcept_no"])
        current = {}
        prior = None
        dates = [batch["_availableAt"][0] for batch in batches]
        valid = False
        for batch, day in zip(batches, dates, strict=True):
            rows = batch.to_dicts()
            scopes = {row.get("amendment_scope") or "full" for row in rows}
            partial = scopes == {"partial"}
            if not partial:
                current.clear()
            linked = prior and all(row.get("original_rcept_no") == prior for row in rows)
            valid = bool(day and dates.count(day) == 1 and (scopes == {"full"} or (partial and valid and linked)))
            if partial:
                valid = valid and all(row.get("account_id") and row.get("currency") == "KRW" for row in rows)
            if valid:
                for row in rows:
                    row["_priorRceptNo"] = prior
                changes: dict[tuple, list[dict]] = {}
                for row in rows:
                    changes.setdefault(_changeKey(row), []).append(row)
                current.update(changes)
            prior = rows[0]["rcept_no"]
        if valid:
            output.extend(row for group in current.values() for row in group)
        else:
            for row in sheet.to_dicts():
                row.update(dict.fromkeys(("rcept_no", "thstrm_amount", "thstrm_add_amount", "_availableAt")))
                row["_ambiguousVersion"] = True
                output.append(row)
    return pl.DataFrame(output, schema={**df.schema, "_priorRceptNo": pl.String, "_ambiguousVersion": pl.Boolean})


def _changeKey(row: dict) -> tuple:
    account = row.get("account_id")
    if not account or account == "-표준계정코드 미사용-":
        account = row.get("account_nm")
    elif account.startswith("ifrs_"):
        account = "ifrs-full_" + account[5:]
    return account, row.get("account_detail")


def _selectFilingVersions(df: pl.DataFrame, asOf: str | None) -> pl.DataFrame:
    """분석일 종료 시점까지 공개된 시트 중 최종 판본 전체를 선택한다.

    정정 때 삭제된 계정을 과거 판본에서 복원하지 않는다. 접수번호의 날짜는
    일 단위이므로 같은 날 제출된 여러 판본 사이에 행 순서로 우열을 주지 않는다.
    """
    cutoff = date.fromisoformat(asOf) if asOf is not None else None
    if "rcept_no" not in df.columns:
        return df if cutoff is None else df.clear()
    receipt = pl.col("rcept_no").cast(pl.String).str.strip_chars()
    reported = receipt.str.extract(r"^(\d{8})\d{6}$", 1)
    if "rcept_dt" in df.columns:
        reported = pl.col("rcept_dt").cast(pl.String).str.replace_all("-", "").fill_null(reported)
    df = df.with_columns(
        receipt.alias("rcept_no"),
        reported.str.strptime(pl.Date, "%Y%m%d", strict=False).alias("_availableAt"),
    )
    if cutoff is not None:
        df = df.filter(pl.col("_availableAt") <= cutoff)
    keys = ["bsns_year", "reprt_nm", "sj_div"]
    if "fs_div" in df.columns:
        keys.append("fs_div")
    if "stock_code" in df.columns:
        keys.append("stock_code")
    if "amendment_scope" in df.columns and df["amendment_scope"].drop_nulls().len():
        return _explicitChanges(df, keys)
    # 시트별 판본 목록만 정렬하므로 계정 행의 기존 우선순위는 보존한다.
    versions = df.select(*keys, "rcept_no", "_availableAt").unique()
    if versions.height == versions.n_unique(subset=keys):
        return df
    versions = (
        versions.sort("_availableAt", "rcept_no", nulls_last=True)
        .group_by(keys)
        .agg(
            pl.col("rcept_no").last(),
            pl.col("rcept_no").shift(1).last().alias("_priorRceptNo"),
            (
                (pl.len() > 1)
                & (
                    pl.col("_availableAt").last().is_null()
                    | (pl.col("_availableAt") == pl.col("_availableAt").max()).sum().gt(1)
                )
            ).alias("_ambiguousVersion"),
        )
    )
    selected = df.join(versions, on=[*keys, "rcept_no"], how="inner", nulls_equal=True, maintain_order="left")
    # 판본을 결정할 수 없으면 금액과 참조를 모두 보류하되 해당 분기 열은 남긴다.
    return selected.with_columns(
        pl.when(~pl.col("_ambiguousVersion")).then(pl.col(col)).alias(col)
        for col in ("rcept_no", "_priorRceptNo", "_availableAt", "thstrm_amount", "thstrm_add_amount")
        if col in selected.columns
    )


class _FlowSource(NamedTuple):
    """분기 피벗이 채택한 원문 한 행의 계산 기준과 누적액."""

    period: str
    fsDiv: str | None
    currency: str | None
    rceptNo: str | None
    accountId: str | None
    accountNm: str | None
    quarter: float | None
    reported: float | None


class _FlowTotal(NamedTuple):
    """손익 누적액 또는 합계에 실제 적용한 분기 기준."""

    value: float | None
    method: str
    sources: tuple[_FlowSource, ...]


def _flowTotal(
    statement: str,
    values: list[float | None],
    indices: tuple[int, ...],
    sources: list[_FlowSource | None] | None,
) -> _FlowTotal:
    """공시 누적액을 우선하고 같은 기준의 연속 분기만 합산한다."""
    if not indices or max(indices) >= len(values):
        return _FlowTotal(None, "missing_period", ())
    rows = tuple(row for i in indices if sources is not None and (row := sources[i]) is not None)
    last = sources[indices[-1]] if sources is not None else None
    if statement == "IS" and last is not None and last.reported is not None and len(indices) > 1:
        return _FlowTotal(last.reported, "reported", (last,))
    if sources is not None and len(rows) != len(indices):
        return _FlowTotal(None, "missing_source", rows)
    if len({(row.fsDiv, row.currency) for row in rows}) > 1:
        return _FlowTotal(None, "incomparable_basis", rows)
    total = 0.0
    for i in indices:
        amount = values[i]
        if amount is None:
            return _FlowTotal(None, "missing_amount", rows)
        total += amount
    return _FlowTotal(total, "quarter_sum", rows)


def _operand(row: dict, stockCode: str | None) -> dict[str, Any]:
    available = row.get("_availableAt")
    amount = row.get("thstrm_amount")
    multiplier = int(row.get("_docScale") or 1)
    return {
        "stockCode": stockCode or row.get("stock_code"),
        "market": "KR",
        "period": formatPeriod(row["bsns_year"], QUARTER_ORDER[row["reprt_nm"]]),
        "rceptNo": row.get("rcept_no"),
        "priorRceptNo": row.get("_priorRceptNo"),
        "availableAt": available.isoformat() if available else None,
        "fsDiv": row.get("fs_div"),
        "accountId": row.get("account_id"),
        "accountNm": row.get("_docLabel") or row.get("account_nm"),
        "amount": amount,
        "rawAmount": float(row["_docRaw"]) if row.get("_docRaw") is not None else amount,
        "currency": row.get("currency"),
        "multiplier": multiplier,
    }


class _FinanceSeries(dict[str, dict[str, list[float | None]]]):
    """기존 시트 키를 유지하고 계산에 사용한 분기 원문만 별도로 보존한다."""

    __slots__ = ("aggregateEvidence", "debtEvidence", "flowEvidence", "quarterSources")

    def __init__(self, quarterly: dict | None = None) -> None:
        super().__init__(BS={}, IS={}, CF={})
        self.flowEvidence: dict[str, dict[str, dict]] = getattr(quarterly, "flowEvidence", {})
        self.debtEvidence: dict[str, dict[str, dict]] = getattr(quarterly, "debtEvidence", {})
        self.quarterSources: dict[tuple[str, str], list[_FlowSource | None]] = getattr(quarterly, "quarterSources", {})
        self.aggregateEvidence: dict[tuple[str, str, str], _FlowTotal] = {}

    def _attachDebt(self, df: pl.DataFrame, stockCode: str | None) -> None:
        """같은 '차입금' 이름에 묶이는 유동·비유동 부채를 공시 계정 ID로 구별한다."""
        selected = df.filter((pl.col("sj_div") == "BS") & pl.col("account_id").is_in(_DEBT_IDS))
        for row in selected.iter_rows(named=True):
            item = _operand(row, stockCode)
            period = self.debtEvidence.setdefault(item["period"], {})
            account = item["accountId"]
            item["reason"] = _missingReason(row) if item["amount"] is None else None
            if account in period:
                item.update(amount=None, rawAmount=None, reason="duplicate_account")
            period[account] = item

    def _attach(
        self, df: pl.DataFrame, sources: dict[tuple[str, str, int], int], periods: list[str], stockCode: str | None
    ) -> None:
        self._attachDebt(df, stockCode)
        columns = (
            "fs_div",
            "currency",
            "rcept_no",
            "account_id",
            "account_nm",
            "_normalized_amount",
            "thstrm_add_amount",
        )
        # 전체 공시 frame을 캐시에 보관하지 않고 채택한 원문에서 필요한 필드만 분리한다.
        rows = df.select(pl.col(k) if k in df.columns else pl.lit(None).alias(k) for k in columns).rows()
        originals = {}
        for (statement, snakeId, slot), index in sources.items():
            period = periods[slot]
            key = statement, snakeId
            if key not in self.quarterSources:
                self.quarterSources[key] = [None] * len(periods)
            self.quarterSources[key][slot] = _FlowSource(period, *rows[index])
            if statement != "CF" or snakeId not in _FLOW_IDS:
                continue
            row = df.row(index, named=True)
            value = row["_normalized_amount"]
            # _fillSnakeIdGaps가 영업현금흐름의 결측을 동의어로 보완하는 경우에만 참조를 교체한다.
            items = self.flowEvidence.setdefault(period, {})
            name = _OPERATING if snakeId == _ALIAS else snakeId
            if name in items and (value is None or (snakeId == _ALIAS and items[name]["value"] is not None)):
                continue
            # _normalizeQ4에서 분기순으로 정렬한 같은 그룹에서 직전 행을 차감한다.
            indices = [index, index - 1] if row.get("_hasPrior") else [index]
            for i in indices:
                if i not in originals:
                    originals[i] = _operand(df.row(i, named=True), stockCode)
            current = originals[index]
            items[name] = {
                "fsDiv": current["fsDiv"],
                "currency": current["currency"],
                "value": value,
                "operands": [originals[i] for i in indices],
                "reason": _missingReason(row) if value is None else None,
            }


def _missingReason(row: dict) -> str:
    if row.get("_ambiguousVersion") or row.get("_ambiguousAmount"):
        return "ambiguous_filing"
    if row.get("thstrm_amount") is None:
        return "missing_amount"
    if "currency" in row and not row["currency"]:
        return "missing_currency"
    if row.get("currency") not in (None, "KRW") and (row.get("reprt_nm") == "1분기" or row.get("_hasPrior")):
        return "foreign_currency"
    return "missing_comparable_prior"
