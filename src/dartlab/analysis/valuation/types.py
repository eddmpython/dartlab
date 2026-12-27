"""Analyst 엔진 데이터 타입 — 종합 분석 결과."""

from __future__ import annotations

from dataclasses import dataclass, field

from dartlab.core.utils.fmt import fmtPrice


@dataclass
class ValuationMethod:
    """개별 밸류에이션 방법론 결과."""

    name: str = ""  # "dcf", "consensus", "peer_multiple", "relative"
    value: float = 0.0  # 산출 목표가
    weight: float = 0.0  # 가중치 (0~1)
    confidence: float = 0.0  # 신뢰도 (0~1)
    reasoning: str = ""  # 산출 근거
    currency: str = "KRW"

    def __repr__(self) -> str:
        return f"{self.name}: {fmtPrice(self.value, self.currency)} (가중치={self.weight:.0%}, 신뢰도={self.confidence:.0%})"


# 투자 의견 매핑
_OPINION_MAP = {
    "strong_buy": "강력매수",
    "buy": "매수",
    "hold": "중립",
    "sell": "매도",
    "strong_sell": "강력매도",
}


def _classifyOpinion(upside: float) -> str:
    """업사이드 → 투자의견 분류.

    Args:
        upside: (target - current) / current 비율.

    Returns:
        "강력매수" | "매수" | "중립" | "매도" | "강력매도"
    """
    if upside > 0.30:
        return "강력매수"
    if upside > 0.10:
        return "매수"
    if upside > -0.10:
        return "중립"
    if upside > -0.30:
        return "매도"
    return "강력매도"


@dataclass
class AnalystReport:
    """종합 애널리스트 리포트."""

    stockCode: str = ""
    companyName: str = ""
    target_price: float = 0.0  # 가중평균 목표가
    currentPrice: float = 0.0
    upside: float = 0.0  # (target - current) / current
    opinion: str = ""  # "강력매수" | "매수" | "중립" | "매도" | "강력매도"
    methods: list[ValuationMethod] = field(default_factory=list)
    confidence: float = 0.0  # 종합 신뢰도 (0~1)
    reasoning: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    generated_at: str = ""
    currency: str = "KRW"

    DISCLAIMER: str = "본 분석은 투자 참고용이며 투자 권유가 아닙니다."

    def __repr__(self) -> str:
        lines = [f"[애널리스트 리포트 — {self.companyName or self.stockCode}]"]
        lines.append(f"  종합 목표가: {fmtPrice(self.target_price, self.currency)}")
        lines.append(f"  현재가: {fmtPrice(self.currentPrice, self.currency)}")
        lines.append(f"  업사이드: {self.upside:+.1%}")
        lines.append(f"  신뢰도: {self.confidence:.0%}")
        lines.append("")
        lines.append("  [밸류에이션 방법론]")
        for m in self.methods:
            lines.append(f"    {m}")
        if self.reasoning:
            lines.append("")
            lines.append("  [판단 근거]")
            for r in self.reasoning:
                lines.append(f"    - {r}")
        if self.warnings:
            lines.append("")
            lines.append("  [주의사항]")
            for w in self.warnings:
                lines.append(f"    ⚠ {w}")
        lines.append(f"\n  {self.DISCLAIMER}")
        return "\n".join(lines)


# 상승여력 구간을 투자의견 라벨로 바꾸는 기준. 세 곳(bankDFV, sotp, _dFVCalcs)이 이 표를
# 글자까지 똑같이 복사해 갖고 있었다. 사용자에게 그대로 보이는 판정이라 한 곳에서만 정한다.
# 셋 중 하나만 임계값을 옮기면 같은 회사가 화면마다 다른 의견을 받는다.
_OPINION_BREAKPOINTS: tuple[tuple[float, str], ...] = (
    (30.0, "강력매수"),
    (10.0, "매수"),
    (-10.0, "보유"),
    (-30.0, "매도"),
)


def opinionFromUpside(upside: float | None) -> str:
    """상승여력을 투자의견 라벨로 바꾼다.

    Args:
        upside: 적정가 대비 상승여력 (%). ``None`` 이면 판단하지 않는다.

    Returns:
        ``"강력매수"`` · ``"매수"`` · ``"보유"`` · ``"매도"`` · ``"강력매도"`` ·
        ``"판단 불가"`` 중 하나.

    Raises:
        없음.

    Example:
        ``opinionFromUpside(35.0)`` 은 ``"강력매수"``.
    """
    if upside is None:
        return "판단 불가"
    for cutoff, label in _OPINION_BREAKPOINTS:
        if upside > cutoff:
            return label
    return "강력매도"


# 고성장 구간 매출 성장률(%)의 하한과 상한. dFV 2단계 DCF 와 거시 시나리오 분포가 같은 범위를 쓴다.
HIGH_GROWTH_FLOOR = -5.0
HIGH_GROWTH_CAP = 25.0


def clampHighGrowth(growth: float) -> float:
    """고성장 구간 매출 성장률을 HIGH_GROWTH_FLOOR~HIGH_GROWTH_CAP 범위로 제한한다.

    Args:
        growth: 매출 성장률 (%).

    Returns:
        범위 안으로 제한한 성장률 (%).

    Raises:
        없음.

    Example:
        ``clampHighGrowth(101.8)`` 은 ``25.0``.
    """
    return max(HIGH_GROWTH_FLOOR, min(growth, HIGH_GROWTH_CAP))


# dFV 모델 키(allMethods, triangulation.checks 의 method)의 보고서 표기.
MODEL_LABELS: dict[str, str] = {
    "dcf": "DCF",
    "dcf2stage": "2단계 DCF",
    "ddm": "DDM",
    "rim": "RIM",
    "relative": "상대가치",
    "relativeSurvival": "상대가치(생존 가중)",
    "liquidation": "청산가치",
    "bankExcessReturn": "초과수익 모델",
    "sotp": "SOTP",
    "forwardPbr": "Forward PBR",
    "nav": "NAV",
}


def modelLabel(key: str | None) -> str:
    """dFV 모델 키를 보고서에 쓰는 이름으로 바꾼다.

    Args:
        key: 모델 키 (예 ``"dcf2stage"``). ``None`` 이면 "대표 모델".

    Returns:
        보고서 표기. 모르는 키는 그대로 돌려준다.

    Raises:
        없음.

    Example:
        ``modelLabel("dcf2stage")`` 은 ``"2단계 DCF"``.
    """
    if not key:
        return "대표 모델"
    return MODEL_LABELS.get(key, key)


# 매수·매도 라벨(opinion, signal)은 투자 권유로 읽혀 반환값에서 뺀다. 보고서, AI 도구, MCP에는
# 지금부터 싣지 않고, Python 반환 dict에서는 키를 읽을 때 경고를 낸 다음 이 버전에서 지운다
# (DEPRECATION.md 3 minor 유예).
LABEL_REMOVE_VERSION = "0.15.0"


def withLabelNotice(result: dict | None, *keys: str, alternative: str = "upside") -> dict | None:
    """반환 dict의 매수·매도 라벨 키에 제거 예고를 단다.

    Args:
        result: 가치평가 반환 dict. ``None`` 이면 그대로 돌려준다.
        *keys: 제거 예정 키 이름 (``"opinion"``, ``"signal"``).
        alternative: 경고에 적을 대신 쓸 키.

    Returns:
        같은 내용의 ``DeprecatedKeyDict``. 키를 읽으면 ``DartlabDeprecationWarning`` 이 난다.

    Example:
        ``withLabelNotice({"upside": 12.0, "opinion": "매수"}, "opinion")``
    """
    from dartlab.core.deprecation import DeprecatedKeyDict

    if result is None or not isinstance(result, dict):
        return result
    present: dict[str, tuple[str, str | None]] = {
        key: (LABEL_REMOVE_VERSION, alternative) for key in keys if key in result
    }
    if not present:
        return result
    if isinstance(result, DeprecatedKeyDict):
        result.deprecatedKeys.update(present)
        return result
    return DeprecatedKeyDict(result, deprecatedKeys=present)
