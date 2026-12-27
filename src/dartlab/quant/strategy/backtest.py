"""Vectorized backtest 엔진 — long-only, next-bar 시가 체결.

numpy/polars 만 사용. vectorbt/zipline/backtrader 의존 0.

처리:
    - entry/exit boolean 시계열 → trades(entry_idx, exit_idx, pnl)
    - 다음 봉 시가 체결, 수수료 15bp, 슬리피지 5bp
    - sizing/stop 은 Rule 에 명시된 경우만 적용
    - position 은 현금 포함 포트폴리오의 실제 long exposure

출력: BacktestResult dataclass — equity/returns/trades/sharpe/sortino/mdd/dsr/.../

walkForward ruleFactory 경로는 OOS 지표를, 고정 룰 cpcv 경로는 temporal stress를 산출한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, cast

import numpy as np
import polars as pl

from dartlab.core.polarsUtil import isEmptyDf

from .metrics import (
    dsr,
    expectancy,
    exposure,
    mdd,
    profitFactor,
    sharpe,
    sortino,
    winrate,
)
from .rule import Rule

# 체결/비용 상수
DEFAULT_FEE_BPS = 15.0  # 양방향 합산 (진입 + 청산)
DEFAULT_SLIP_BPS = 5.0
# ADV 비례 슬리피지: 거래량의 X% 이상 진입 시 추가 충격 비용 (bp/% impact)
DEFAULT_IMPACT_BPS_PER_PCT = 2.0


@dataclass(frozen=True)
class BacktestResult:
    """백테스트 결과 — equity/trades/metrics + overfitting guards."""

    # 시계열
    equity: np.ndarray = field(default_factory=lambda: np.array([], dtype=np.float64))
    returns: np.ndarray = field(default_factory=lambda: np.array([], dtype=np.float64))
    positions: np.ndarray = field(default_factory=lambda: np.array([], dtype=np.float64))
    trades: pl.DataFrame | None = None

    # 표준 메트릭
    sharpe: float = 0.0
    sortino: float = 0.0
    mdd: float = 0.0
    winrate: float = 0.0
    profitFactor: float = 0.0
    expectancy: float = 0.0
    turnover: float = 0.0
    exposure: float = 0.0  # time in market: |position| > 0 인 관측 비율
    averageExposure: float = 0.0  # 실제 평균 gross capital exposure

    # Overfitting guards
    dsr: float | None = None
    pbo: float | None = None

    # 메타
    style: str | None = None
    period: tuple[date | None, date | None] = (None, None)
    oos: bool = False
    validation: dict | None = None
    cpcv: dict | None = None  # legacy alias for validation/portfolio diagnostics
    scanContext: dict | None = None  # scanBacktest 호출 시 universe 출처 추적

    # NotApplicable sentinel (KR-only style on US)
    status: str = "ok"  # "ok" | "not_applicable" | "error"
    reason: str | None = None

    def __repr__(self) -> str:
        if self.status != "ok":
            return f"BacktestResult(status={self.status!r}, reason={self.reason!r})"
        dsr_text = "n/a" if self.dsr is None else f"{self.dsr:.2f}"
        return (
            f"BacktestResult(style={self.style}, sharpe={self.sharpe:+.2f}, "
            f"mdd={self.mdd * 100:+.1f}%, dsr={dsr_text}, "
            f"trades={self.trades.height if self.trades is not None else 0}, "
            f"oos={self.oos})"
        )

    @classmethod
    def notApplicable(cls, *, style: str, reason: str) -> "BacktestResult":
        """KR-only 스타일을 US 에서 호출 시 sentinel.

        Example:
            >>> BacktestResult.notApplicable(style="kr_flow", reason="US 미지원")

        Requires:
            style/reason 문자열.

        Raises:
            없음.
        """
        return cls(status="not_applicable", reason=reason, style=style)


# ── 핵심 백테스트 ───────────────────────────────────────────────────────────


def _dateValidationError(dates: list, expectedLength: int) -> str | None:
    """백테스트 날짜축을 단일 종류의 엄격한 오름차순으로 검증한다."""
    if len(dates) != expectedLength:
        return f"invalid dates: expected {expectedLength} values"

    dateKeys: list[tuple[str, str | float]] = []
    for value in dates:
        if isinstance(value, date):
            dateKeys.append(("date", value.isoformat()))
        elif isinstance(value, np.datetime64):
            dateKeys.append(("date", np.datetime_as_string(value)))
        elif isinstance(value, str):
            dateKeys.append(("text", value))
        elif isinstance(value, (int, float)) and not isinstance(value, bool) and np.isfinite(value):
            dateKeys.append(("number", float(value)))
        else:
            return "invalid dates: strict ascending order required"

    if not dateKeys or any(key[0] != dateKeys[0][0] for key in dateKeys):
        return "invalid dates: strict ascending order required"
    if dateKeys[0][0] == "number":
        numericValues = [float(key[1]) for key in dateKeys]
        strictlyIncreasing = all(numericValues[idx] < numericValues[idx + 1] for idx in range(expectedLength - 1))
    else:
        textValues = [str(key[1]) for key in dateKeys]
        strictlyIncreasing = all(textValues[idx] < textValues[idx + 1] for idx in range(expectedLength - 1))
    if not strictlyIncreasing:
        return "invalid dates: strict ascending order required"
    return None


@dataclass(frozen=True, slots=True)
class _Bars:
    close: np.ndarray
    opening: np.ndarray | None
    high: np.ndarray | None
    low: np.ndarray | None
    dates: list | None

    def validationError(self) -> str | None:
        """시가와 종가의 고가·저가 범위 및 달력 일관성을 검사한다."""
        prices = (self.close,) if self.opening is None else (self.close, self.opening)
        for high, limit in ((True, self.high), (False, self.low)):
            if limit is None:
                continue
            for price in prices:
                outside = limit < price if high else limit > price
                if np.any(outside & ~np.isclose(limit, price, rtol=1e-4, atol=1e-8)):
                    return "invalid OHLC: high below open/close" if high else "invalid OHLC: low above open/close"
        if self.high is not None and self.low is not None and np.any(self.high < self.low):
            return "invalid OHLC: high below low"
        return _dateValidationError(self.dates, len(self.close)) if self.dates is not None else None


def _normalizeBars(
    close: np.ndarray, rule: Rule, nTrials: int | None, dates: list | None, **columns: np.ndarray | None
) -> _Bars | str:
    """입력 순서대로 검증해 최초 오류 또는 정규화된 체결 가격을 반환한다."""
    try:
        close = np.asarray(close, dtype=np.float64)
    except (TypeError, ValueError):
        return "invalid close: numeric series required"
    if close.ndim != 1 or len(close) < 30 or not np.all(np.isfinite(close)) or np.any(close <= 0):
        return "invalid close: finite positive 1D series required"
    n = len(close)
    validTrials = nTrials is None or (isinstance(nTrials, int) and not isinstance(nTrials, bool) and nTrials >= 1)
    ruleLength = len(rule) if isinstance(rule, Rule) else None
    if ruleLength != n or not validTrials:
        return f"invalid backtest input: close={n}, rule={ruleLength}, nTrials={nTrials}"

    for name, raw in columns.items():
        if raw is None:
            continue
        try:
            values = np.asarray(raw, dtype=np.float64)
        except (TypeError, ValueError):
            return f"invalid {name}: numeric series required"
        valid = np.all(np.isfinite(values)) and (np.all(values >= 0) if name == "volume" else np.all(values > 0))
        if values.ndim != 1 or len(values) != n or not valid:
            return f"invalid {name}: expected {n} finite {'nonnegative' if name == 'volume' else 'positive'} values"
        columns[name] = values
    bars = _Bars(close, columns["open_"], columns["high"], columns["low"], dates)
    return bars.validationError() or bars


@dataclass(frozen=True, slots=True)
class _Costs:
    feeBps: float
    slipBps: float
    impactBpsPerPct: float
    capitalPctOfAdv: float

    def validationError(self) -> str | None:
        """수수료, 슬리피지와 시장 충격 비용의 입력값이 유한한 비음수인지 검사한다."""
        try:
            values = np.asarray(
                [self.feeBps, self.slipBps, self.impactBpsPerPct, self.capitalPctOfAdv], dtype=np.float64
            )
        except (TypeError, ValueError):
            return "invalid cost inputs: numeric values required"
        if not np.all(np.isfinite(values)) or np.any(values < 0):
            return "invalid cost inputs: finite nonnegative values required"
        return None

    def oneSide(self, exposure: float) -> float:
        """진입 규모 또는 청산 직전 노출 비중에 해당하는 거래비용을 계산한다."""
        base = (self.feeBps + self.slipBps) / 1e4 / 2.0
        impact = self.capitalPctOfAdv * exposure * self.impactBpsPerPct if self.capitalPctOfAdv > 0 else 0.0
        return base + impact / 1e4 / 2.0


@dataclass(frozen=True, slots=True)
class _Entry:
    index: int
    raw: float
    price: float
    size: float
    cost: float

    def settle(self, index: int, raw: float, reason: str, costs: _Costs, dates: list | None) -> dict:
        """신호·손절·만기 청산에 같은 비용 및 손익 원장을 적용한다."""
        gross = self.size * float(raw) / self.price
        before = (1.0 - self.size) + gross
        cost = costs.oneSide(gross / before if before > 0 else self.size)
        price = raw * (1 - cost)
        pnl = (price - self.price) / self.price
        return {
            "entry_idx": self.index,
            "exit_idx": index,
            "entry_date": str(dates[self.index]) if dates is not None else None,
            "exit_date": str(dates[index]) if dates is not None else None,
            "entry_raw": self.raw,
            "exit_raw": raw,
            "entry_price": self.price,
            "exit_price": price,
            "size": self.size,
            "asset_pnl": pnl,
            "pnl": self.size * pnl,
            "bars_held": index - self.index,
            "exit_reason": reason,
            "cost_bps": (self.cost + cost) * 1e4,
        }


def _executeTrades(bars: _Bars, rule: Rule, sizing: np.ndarray, costs: _Costs, mode: str) -> list[dict]:
    """주문 시점과 가격을 결정한다. 청산 봉에서는 재진입하지 않는다."""
    offset = 0 if mode == "close" else 1
    prices = bars.opening if offset and bars.opening is not None else bars.close
    stops = None
    if rule.stop and bars.high is not None and bars.low is not None:
        stops = _buildStopSeries(bars.close, bars.high, bars.low, rule.stop)
    position: _Entry | None = None
    trades = []
    for t in range(len(bars.close) - 1):
        index = t + offset
        if position is None:
            if rule.entry_expr[t] and sizing[t] > 0:
                size = float(sizing[t])
                cost = costs.oneSide(size)
                position = _Entry(index, float(prices[index]), prices[index] * (1 + cost), size, cost)
            continue
        if stops is not None and not np.isnan(stops[t]) and bars.low is not None and bars.low[t] <= stops[t]:
            # 시가가 손절가보다 낮으면 시가를 적용한다.
            price = float(stops[t])
            if bars.opening is not None:
                price = min(price, float(bars.opening[t]))
            trades.append(position.settle(t, price, "stop", costs, bars.dates))
        elif rule.exit_expr[t]:
            trades.append(position.settle(index, prices[index], "signal", costs, bars.dates))
        else:
            continue
        position = None
    if position is not None:
        trades.append(position.settle(len(bars.close) - 1, float(bars.close[-1]), "force_close", costs, bars.dates))
    return trades


def vectorBacktest(
    close: np.ndarray,
    rule: Rule,
    *,
    open_: np.ndarray | None = None,
    high: np.ndarray | None = None,
    low: np.ndarray | None = None,
    volume: np.ndarray | None = None,
    dates: list | None = None,
    feeBps: float = DEFAULT_FEE_BPS,
    slipBps: float = DEFAULT_SLIP_BPS,
    impactBpsPerPct: float = DEFAULT_IMPACT_BPS_PER_PCT,
    capitalPctOfAdv: float = 0.0,
    style: str | None = None,
    nTrials: int | None = None,
    execMode: str = "next_open",
) -> BacktestResult:
    """단일 룰 백테스트 — long-only, 정밀 체결 모델.

    체결 모델 (정밀화 v2):
    - **next_open**: entry[t] True → t+1 시가 체결 (default)
      (open 미제공 시 합성·sanity 용도로 close를 명시적 fallback)
    - **close**: entry[t] True → t 종가 체결 (테스트/sanity)
    - **gap 처리**: next-open 체결가 자체로 전일 종가 대비 갭을 반영
    - **ADV impact**: capital_pct_of_adv > 0 시 거래량 비율에 비례한 충격 비용
    - **intrabar stop**: stop level 이 [low[t], high[t]] 안에 있으면 stop 가격 정확 체결
    - **last bar 청산**: 열린 포지션은 close[-1] 강제 마감

    Capabilities:
        - long-only 정밀 체결 + 실제 갭 체결 + ADV impact + intrabar stop + last-bar 강제 청산
        - equal/fixed/Kelly/신호시점 vol-target 고정 size의 cash + units 자기금융 원장
        - DSR 정정 (multiple trials) + Sharpe/MDD/turnover/exposure 메타

    Args:
        close: 일별 종가.
        rule: Rule 객체. sizing은 equal, fixed, kelly, vol_target_at_entry,
            risk_budget_at_entry를 지원한다. 동적 vol_target은 지원하지 않는다.
        open_/high/low: 정밀 체결 / 갭 / intrabar stop 용.
        volume: ADV impact 계산.
        dates: period 메타.
        feeBps: 양방향 수수료 (bps).
        slipBps: 기본 슬리피지 (bps).
        impactBpsPerPct: 1% ADV 진입 시 추가 bps.
        capitalPctOfAdv: 진입 자본의 거래량 대비 비율.
        style: 스타일 식별자.
        nTrials: DSR 정정용 실제 전략/파라미터 탐색 횟수. None이면 DSR 미산출.
        execMode: ``"next_open"`` | ``"close"``.

    Returns:
        BacktestResult — sharpe/mdd/dsr/trades/oos/cpcv etc.

    Guide:
        Strategy 백테스트 표준 엔진. exec_mode="next_open" + intrabar stop 으로
        realistic 시뮬레이션. n_trials 명시로 DSR multiple testing 정정.

    When:
        Strategy 평가 + AI 백테스트 결과 답변.

    How:
        next_open/close 체결 분기 → 체결별 비용 → intrabar stop → EOD equity 시계열.

    Requires:
        close 길이 ≥ 30, Rule·OHLCV·dates 길이와 값, 비용, 체결 모드가 유효해야 한다.

    Raises:
        없음 — 짧으면 error sentinel.

    Example:
        >>> vectorBacktest(close, rule).sharpe
        1.18

    See Also:
        - walkForward : OOS sliding
        - cpcv : 고정 룰 CPCV path 구조 temporal stress

    AIContext:
        "이 룰 백테스트 결과" 답변 시 sharpe + mdd + trades 인용.
    """
    bars = _normalizeBars(close, rule, nTrials, dates, open_=open_, high=high, low=low, volume=volume)
    if isinstance(bars, str):
        return BacktestResult(status="error", reason=bars, style=style)
    costs = _Costs(feeBps, slipBps, impactBpsPerPct, capitalPctOfAdv)
    if reason := costs.validationError():
        return BacktestResult(status="error", reason=reason, style=style)
    if execMode not in {"next_open", "close"}:
        return BacktestResult(status="error", reason=f"invalid execMode: {execMode}", style=style)
    if rule.stop and (bars.high is None or bars.low is None):
        return BacktestResult(status="error", reason="stop contract requires high and low series", style=style)
    sizing, reason = _buildSizingSeries(bars.close, rule.sizing)
    if reason is not None:
        return BacktestResult(status="error", reason=reason, style=style)
    maxCost = (feeBps + slipBps + capitalPctOfAdv * float(np.max(sizing)) * impactBpsPerPct) / 1e4 / 2.0
    if maxCost >= 1.0:
        return BacktestResult(
            status="error", reason="invalid cost inputs: one-side cost must stay below 100%", style=style
        )

    trades = _executeTrades(bars, rule, sizing, costs, execMode)
    daily_ret, equity, pos, to = _replayTrades(bars.close, trades)
    if not np.all(np.isfinite(equity)) or np.any(equity <= 0):
        return BacktestResult(status="error", reason="portfolio equity depleted under sizing leverage", style=style)

    # trades DataFrame
    trades_df = (
        pl.DataFrame(trades)
        if trades
        else pl.DataFrame(
            schema={
                "entry_idx": pl.Int64,
                "exit_idx": pl.Int64,
                "entry_date": pl.Utf8,
                "exit_date": pl.Utf8,
                "entry_raw": pl.Float64,
                "exit_raw": pl.Float64,
                "entry_price": pl.Float64,
                "exit_price": pl.Float64,
                "size": pl.Float64,
                "asset_pnl": pl.Float64,
                "pnl": pl.Float64,
                "bars_held": pl.Int64,
                "exit_reason": pl.Utf8,
                "cost_bps": pl.Float64,
            }
        )
    )

    pnls = np.array([t["pnl"] for t in trades], dtype=np.float64)

    sh = sharpe(daily_ret)
    so = sortino(daily_ret)
    md = mdd(equity)
    wr = winrate(pnls)
    pf = profitFactor(pnls)
    ex = expectancy(pnls)
    expo = exposure(pos.astype(np.float64))
    average_exposure = float(np.mean(np.abs(pos))) if len(pos) else 0.0
    ds = None if nTrials is None else dsr(sh, daily_ret, nTrials=nTrials)

    period = (None, None)
    if dates is not None and len(dates) >= 2:
        period = (dates[0], dates[-1])
    sizing_method = str((rule.sizing or {}).get("method", "equal"))
    validation = {
        "execution_mode_requested": execMode,
        "execution_mode_effective": "close_fallback" if execMode == "next_open" and open_ is None else execMode,
        "open_fallback": execMode == "next_open" and open_ is None,
        "sizing_method": sizing_method,
        "sizing_semantics": "fixed_at_entry",
        "impact_model": "explicit_adv_ratio_scaled_by_trade_exposure",
    }

    return BacktestResult(
        equity=equity,
        returns=daily_ret,
        positions=pos.astype(np.float64),
        trades=trades_df,
        sharpe=sh,
        sortino=so,
        mdd=md,
        winrate=wr,
        profitFactor=pf,
        expectancy=ex,
        turnover=to,
        exposure=expo,
        averageExposure=average_exposure,
        dsr=ds,
        style=style,
        period=period,
        oos=False,
        validation=validation,
    )


def _replayTrades(close: np.ndarray, trades: list[dict]) -> tuple[np.ndarray, np.ndarray, np.ndarray, float]:
    """유효 체결가와 진입 size에서 현금·수량·EOD wealth 원장을 재생한다."""
    n = len(close)
    equity = np.ones(n, dtype=np.float64)
    positions = np.zeros(n, dtype=np.float64)
    last_exit = -1
    turnover = 0.0

    for trade in trades:
        entry = int(trade["entry_idx"])
        exit_ = int(trade["exit_idx"])
        entry_price = float(trade["entry_price"])
        exit_price = float(trade["exit_price"])
        entry_raw = float(trade.get("entry_raw", entry_price))
        exit_raw = float(trade.get("exit_raw", exit_price))
        size = float(trade.get("size", 1.0))
        previous_capital = float(equity[last_exit]) if last_exit >= 0 else 1.0
        if entry > last_exit + 1:
            equity[last_exit + 1 : entry] = previous_capital
        capital = float(equity[entry - 1]) if entry > 0 else 1.0
        units = capital * size / entry_price
        turnover += abs(units * entry_raw) / capital

        if entry == exit_:
            equity[entry] = capital * (1.0 + size * (exit_price / entry_price - 1.0))
            pre_exit_equity = capital * (1.0 - size) + units * exit_raw
            turnover += abs(units * exit_raw) / pre_exit_equity
            last_exit = exit_
            continue

        cash = capital * (1.0 - size)
        for bar in range(entry, exit_):
            equity[bar] = cash + units * float(close[bar])
            if equity[bar] != 0:
                positions[bar] = units * float(close[bar]) / equity[bar]
        equity[exit_] = cash + units * exit_price
        pre_exit_equity = cash + units * exit_raw
        turnover += abs(units * exit_raw) / pre_exit_equity
        last_exit = exit_

    if last_exit + 1 < n:
        equity[last_exit + 1 :] = float(equity[last_exit]) if last_exit >= 0 else 1.0
    previous = np.r_[1.0, equity[:-1]]
    returns = equity / previous - 1.0
    return returns, equity, positions, float(turnover)


def _buildSizingSeries(close: np.ndarray, sizingSpec: dict | None) -> tuple[np.ndarray, str | None]:
    """Rule sizing을 signal-close 시점까지의 정보만 쓰는 position size로 정규화한다."""
    sizes = np.ones(len(close), dtype=np.float64)
    if sizingSpec is None:
        return sizes, None
    if not isinstance(sizingSpec, dict):
        return sizes, "invalid sizing contract: dict required"
    method = sizingSpec.get("method")
    kwargs = sizingSpec.get("kwargs", {})
    if not isinstance(method, str) or not isinstance(kwargs, dict):
        return sizes, "invalid sizing contract: method and kwargs required"

    key = method.strip().lower()
    if key == "equal":
        return sizes, None
    if key == "fixed":
        rawWeight = kwargs.get("weight")
        try:
            weight = float(cast(Any, rawWeight))
        except (TypeError, ValueError):
            return sizes, "invalid fixed sizing: weight required"
        if not 0.0 <= weight <= 1.0:
            return sizes, "invalid fixed sizing: weight must be between 0 and 1"
        sizes.fill(weight)
        return sizes, None
    if key == "kelly":
        win_prob = kwargs.get("winProb", kwargs.get("p"))
        win_loss = kwargs.get("winLossRatio", kwargs.get("b"))
        fraction = kwargs.get("fraction", kwargs.get("k", 1.0))
        try:
            win_prob = float(cast(Any, win_prob))
            win_loss = float(cast(Any, win_loss))
            fraction = float(cast(Any, fraction))
        except (TypeError, ValueError):
            return sizes, "invalid kelly sizing: winProb and winLossRatio required"
        if not (0.0 < win_prob < 1.0) or win_loss <= 0 or not (0.0 <= fraction <= 1.0):
            return sizes, "invalid kelly sizing parameters"
        full = (win_prob * win_loss - (1.0 - win_prob)) / win_loss
        sizes.fill(max(0.0, min(1.0, full * fraction)))
        return sizes, None

    if key in {"vol_target", "risk_budget"}:
        return sizes, f"unsupported sizing method: {method}; use {method}_at_entry for fixed trade sizing"
    if key not in {"vol_target_at_entry", "risk_budget_at_entry"}:
        return sizes, f"unknown sizing method: {method}"

    target_keys = (
        ("targetVol", "target", "target_vol")
        if key == "vol_target_at_entry"
        else ("riskBudget", "target", "risk_budget")
    )
    target = next((kwargs[name] for name in target_keys if name in kwargs), 0.10)
    window = kwargs.get("window", 60)
    min_periods = kwargs.get("minPeriods", kwargs.get("min_periods", 30))
    max_leverage = kwargs.get("maxLeverage", kwargs.get("max_leverage", 1.0))
    try:
        target = float(cast(Any, target))
        window = int(cast(Any, window))
        min_periods = int(cast(Any, min_periods))
        max_leverage = float(cast(Any, max_leverage))
    except (TypeError, ValueError):
        return sizes, f"invalid {key} sizing parameters"
    if target <= 0 or window < 2 or min_periods < 2 or min_periods > window or not 0 < max_leverage <= 1:
        return sizes, f"invalid {key} sizing: window/minPeriods/target/maxLeverage"

    sizes.fill(0.0)
    for idx in range(1, len(close)):
        start = max(0, idx - window)
        history = close[start : idx + 1]
        history_returns = history[1:] / history[:-1] - 1.0
        if len(history_returns) < min_periods:
            continue
        realized_vol = float(np.std(history_returns, ddof=1) * np.sqrt(252.0))
        if realized_vol > 0 and np.isfinite(realized_vol):
            sizes[idx] = min(max_leverage, target / realized_vol)
    return sizes, None


def _buildStopSeries(close, high, low, stopSpec) -> np.ndarray:
    """rule.stop dict → 시계열 stop level."""
    method = stopSpec.get("method", "atr")
    kw = stopSpec.get("kwargs", {})
    if method == "atr":
        from dartlab.quant.signal.generator import vAtrTrailingStop

        k = kw.get("k", 3.0)
        period = kw.get("period", 14)
        return vAtrTrailingStop(close, high, low, atrPeriod=period, multiplier=k)
    if method == "fixed_pct":
        pct = kw.get("pct", 0.05)
        return close * (1 - pct)
    return np.full(len(close), np.nan, dtype=np.float64)


# ── Walk-forward + CPCV ─────────────────────────────────────────────────────


# ── walkForward + multiAssetBacktest + cpcv → _backtestAdvanced.py 분리 ──

from dartlab.quant.strategy._backtestAdvanced import (  # noqa: E402, F401
    cpcv,
    multiAssetBacktest,
    walkForward,
)
