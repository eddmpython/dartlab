"""Mean-CVaR Portfolio Optimization — Rockafellar-Uryasev (2000).

Mean-Variance 의 부족: variance 는 양/음 변동 동등 페널티. 실무는 *손실* 만 회피.

CVaR (Conditional Value at Risk) :
    CVaR_α(R) = E[ R | R ≤ VaR_α ]

Rockafellar-Uryasev (2000) Linear Programming 으로 해결.

dartlab 단순화 (numpy-only) :
    Sample-based scenario CVaR 최적화 — historical returns sample 사용,
    가중평균 손실 분포의 left tail expected value 최소화.

대안: optimizeMeanVar (variance 기반) — 정상 분포 가정 잘 안 맞을 때 CVaR 우위.
"""

from __future__ import annotations

import numpy as np


def optimizeMeanCVaR(
    returns: np.ndarray,
    *,
    alpha: float = 0.05,
    targetReturn: float | None = None,
    longOnly: bool = True,
    maxWeight: float = 0.25,
) -> dict:
    """Mean-CVaR 최적화 — Rockafellar-Uryasev sample-based.

    Capabilities:
        - 샘플 시나리오 기반 CVaR 최소화 (95% / 99% tail 평균 손실)
        - long-only + max weight 제약
        - target return constraint (optional)
        - numpy-only (cvxpy 의존 없이 projected gradient + barrier)

    AIContext:
        - Sprint 5 portfolio — variance 대체 risk metric
        - dartlab 판단 서사: "VaR 5% 일 때 CVaR -3.2% — 평균 -2% 손실 허용"

    Args:
        returns: T × N 일별 수익률 매트릭스 (N 종목, T 관측).
        alpha: tail 비율. 기본 ``0.05`` (95% CVaR).
        targetReturn: 최소 기대수익률 (일별). None 이면 무제약 (min CVaR).
        longOnly: long-only 강제.
        maxWeight: 단일 종목 max 비중. 기본 ``0.25``.

    Returns:
        dict
            weights : np.ndarray — 최적 비중 (합=1)
            expectedReturn : float — 일별 (annualized × 252)
            cvar : float — α-CVaR (음수, 손실)
            var : float — α-VaR
            interpretation : str

    Notes:
        - Projected Gradient + soft barrier — 정확한 LP 아님, 근사. cvxpy 미사용.
        - 결과는 sample CVaR (overfit 위험). out-of-sample 검증 필수.

    Guide:
        Rockafellar-Uryasev — variance 대체 tail-aware risk. T ≥ 252 권장
        (sample CVaR 신뢰성).

    When:
        Portfolio + AI tail risk 최소화 답변.

    How:
        샘플 수익률 → α 분위 = VaR → tail 평균 = CVaR → projected gradient +
        barrier 로 비중 최적화.

    Requires:
        returns T×N (N ≥ 2, T ≥ 30).

    Raises:
        없음 — shape mismatch 시 error 키.

    Example:
        >>> r = optimizeMeanCVaR(returns)
        >>> r["cvar"]
        -0.032

    See Also:
        - blackLittermanPosterior : 뷰 기반
        - optimizeNCO : cluster 기반
    """
    R = np.asarray(returns, dtype=np.float64)
    if R.ndim != 2 or R.shape[1] < 2:
        return {"error": "returns must be T × N with N ≥ 2"}
    T, N = R.shape
    if T < 30:
        return {"error": "T < 30 — too few scenarios"}

    mu = R.mean(axis=0)

    # 초기화: Equal Weight
    w = np.ones(N) / N

    def cvar(weights: np.ndarray) -> float:
        """포트폴리오 weights 의 CVaR (alpha 분위 tail loss 평균).

        Capabilities:
            - alpha 하위 quantile 의 평균 손실 (Expected Shortfall) 계산
            - 음수 부호 → 손실 양수화 (큰 값 = 위험)

        Args:
            weights: 가중치 벡터.

        Returns:
            float — CVaR (양수, 손실).

        Guide:
            Rockafellar-Uryasev 2000 CVaR. alpha=0.05 → 5% 최악 시나리오 평균 손실.

        When:
            CVaR optimization 내부 objective + AI tail risk 답변.

        How:
            R @ w 포트 수익률 → quantile → tail mask 평균.

        Requires:
            R 매트릭스 (T × N) 외부 closure.

        Raises:
            없음 — 빈 tail 시 0.

        Example:
            >>> cvar(np.array([0.5, 0.5]))
            0.012

        SeeAlso:
            - optimizeCVaR : 외부 wrapper
            - risk.var : VaR

        AIContext:
            "5% 최악 손실 평균" 답변에 인용.
        """
        returns = R @ weights
        tail = returns[returns <= np.quantile(returns, alpha)]
        return -float(tail.mean()) if tail.size else 0.0

    # Projected gradient descent (단순)
    lr = 0.005
    n_iter = 500
    best_w = w.copy()
    best_obj = float("inf")

    for _it in range(n_iter):
        port = R @ w
        var_thresh = np.quantile(port, alpha)
        tail_mask = port <= var_thresh

        # gradient of CVaR ≈ -mean(R[tail_mask], axis=0)
        if tail_mask.sum() > 0:
            grad = -R[tail_mask].mean(axis=0)
        else:
            grad = -mu

        # target return constraint (penalty)
        if targetReturn is not None and (w @ mu < targetReturn):
            grad -= 2.0 * (targetReturn - w @ mu) * mu

        w = w - lr * grad
        # project: long-only + max weight + sum=1
        w = np.clip(w, 0 if longOnly else -maxWeight, maxWeight)
        s = w.sum()
        if s > 0:
            w = w / s
        else:
            w = np.ones(N) / N

        obj = cvar(w)
        if obj < best_obj:
            best_obj = obj
            best_w = w.copy()

    port = R @ best_w
    var_thresh = float(np.quantile(port, alpha))
    tail = port[port <= var_thresh]
    cvar_val = float(tail.mean()) if len(tail) > 0 else 0.0
    exp_ret = float(best_w @ mu)

    return {
        "weights": best_w,
        "expectedReturn": round(exp_ret, 6),
        "expectedReturnAnnual": round(exp_ret * 252, 4),
        "cvar": round(cvar_val, 6),
        "cvarAnnual": round(cvar_val * np.sqrt(252), 4),
        "var": round(var_thresh, 6),
        "alpha": alpha,
        "n": N,
        "interpretation": (
            f"N={N}, T={T}, α={alpha} → CVaR={round(cvar_val * 100, 2)}% (일별), "
            f"VaR={round(var_thresh * 100, 2)}%, 기대수익 연 {round(exp_ret * 252 * 100, 1)}%."
        ),
    }
