"""DART 시트 판본을 선택하고 분기 현금흐름이 실제로 사용한 원문을 연결한다."""

from __future__ import annotations

from datetime import date
from typing import Any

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


def _selectFilingVersions(df: pl.DataFrame, asOf: str | None) -> pl.DataFrame:
    """분석일 종료 시점까지 공개된 시트 중 최종 판본 전체를 선택한다.

    정정 때 삭제된 계정을 과거 판본에서 복원하지 않는다. 접수번호의 날짜는
    일 단위이므로 같은 날 제출된 여러 판본 사이에 행 순서로 우열을 주지 않는다.
    """
    cutoff = date.fromisoformat(asOf) if asOf is not None else None
    if "rcept_no" not in df.columns:
        return _maskUnknownVersions(df) if cutoff is None else df.clear()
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
    elif df["rcept_no"].null_count():
        df = _maskUnknownVersions(df)
    keys = ["bsns_year", "reprt_nm", "sj_div"]
    if "fs_div" in df.columns:
        keys.append("fs_div")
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


def _maskUnknownVersions(df: pl.DataFrame) -> pl.DataFrame:
    """접수번호가 없는 이전 자료에서 같은 계정의 상충하는 누적액을 보류한다."""
    if "thstrm_amount" not in df.columns:
        return df
    keys = ["bsns_year", "reprt_nm", "sj_div", "account_id"]
    keys.extend(col for col in ("fs_div", "account_nm", "account_detail", "rcept_no") if col in df.columns)
    conflict = (pl.col("sj_div") == "CF") & (pl.col("thstrm_amount").drop_nulls().n_unique().over(keys) > 1)
    if "rcept_no" in df.columns:
        conflict &= pl.col("rcept_no").is_null()
    return df.with_columns(
        pl.when(~conflict).then(pl.col("thstrm_amount")).alias("thstrm_amount"),
        conflict.alias("_ambiguousAmount"),
    )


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

    __slots__ = ("debtEvidence", "flowEvidence")

    def __init__(self, quarterly: dict | None = None) -> None:
        super().__init__(BS={}, IS={}, CF={})
        self.flowEvidence: dict[str, dict[str, dict]] = getattr(quarterly, "flowEvidence", {})
        self.debtEvidence: dict[str, dict[str, dict]] = getattr(quarterly, "debtEvidence", {})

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

    def _attach(self, df: pl.DataFrame, sources: dict[tuple[str, str], int], stockCode: str | None) -> None:
        self._attachDebt(df, stockCode)
        originals = {}
        for (period, snakeId), index in sources.items():
            row = df.row(index, named=True)
            value = row["_normalized_amount"]
            # _fillSnakeIdGaps가 영업현금흐름의 결측을 동의어로 보완하는 경우에만 참조를 교체한다.
            items = self.flowEvidence.setdefault(period, {})
            key = _OPERATING if snakeId == _ALIAS else snakeId
            if key in items and (value is None or (snakeId == _ALIAS and items[key]["value"] is not None)):
                continue
            # _normalizeQ4에서 분기순으로 정렬한 같은 그룹에서 직전 행을 차감한다.
            indices = [index, index - 1] if row.get("_hasPrior") else [index]
            for i in indices:
                if i not in originals:
                    originals[i] = _operand(df.row(i, named=True), stockCode)
            current = originals[index]
            items[key] = {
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
    return "missing_comparable_prior"
