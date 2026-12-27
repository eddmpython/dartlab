"""섹터 분류 + 밸류에이션 파라미터 — L0 SSOT.

섹터/산업그룹 Enum, 분류 파라미터, 시장 파라미터, 섹터 classification 로직 전부 이곳이 원본.
데이터 파일(`sectorParams.json`, `thresholds.json`)은 `dartlab/industry/` 디렉토리에 위치.

L0 규칙: 이 모듈은 상위 레이어 (L1 company · gather / L1.5 scan · search / L2 분석엔진 5 / L3 조합기 story) 를 import 하지 않는다.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any

# 데이터 JSON은 dartlab/industry/ 에 위치 (역사적 경위).
# core/sector.py → parent(core/) → parent(dartlab/) / industry/
_DATA_DIR = Path(__file__).resolve().parents[1] / "industry"


# ── Enum ──


class Sector(str, Enum):
    """Sector — TODO 한국어 클래스 설명."""

    ENERGY = "에너지"
    MATERIALS = "소재"
    INDUSTRIALS = "산업재"
    CONSUMER_DISC = "경기관련소비재"
    CONSUMER_STAPLES = "필수소비재"
    HEALTHCARE = "건강관리"
    FINANCIALS = "금융"
    IT = "IT"
    COMMUNICATION = "커뮤니케이션서비스"
    UTILITIES = "유틸리티"
    REAL_ESTATE = "부동산"
    UNKNOWN = "기타"


class IndustryGroup(str, Enum):
    """WICS 중분류."""

    # 에너지
    ENERGY_EQUIP = "에너지장비및서비스"
    OIL_GAS = "석유와가스"
    # 소재
    CHEMICAL = "화학"
    CONSTRUCTION_MATERIALS = "건설자재"
    CONTAINERS = "용기와포장"
    METALS = "금속과광물"
    PAPER = "종이와목재"
    # 산업재
    CAPITAL_GOODS = "자본재"
    COMMERCIAL_SERVICE = "상업서비스와공급품"
    TRANSPORTATION = "운송"
    AEROSPACE_DEFENSE = "항공우주와국방"
    CONSTRUCTION = "건설"
    MACHINERY = "기계"
    SHIPBUILDING = "조선"
    # 경기관련소비재
    AUTO = "자동차와부품"
    CONSUMER_DURABLES = "내구소비재와의류"
    CONSUMER_SERVICE = "소비자서비스"
    MEDIA_ENTERTAINMENT = "미디어와엔터테인먼트"
    RETAIL = "소매(유통)"
    HOTEL_LEISURE = "호텔,레스토랑,레저"
    # 필수소비재
    FOOD_STAPLES = "식품과기본식료품소매"
    FOOD_BEV_TOBACCO = "식품,음료,담배"
    HOUSEHOLD = "가정용품과개인용품"
    # 건강관리
    HEALTHCARE_EQUIP = "건강관리장비와서비스"
    PHARMA_BIO = "제약과바이오"
    # 금융
    BANK = "은행"
    DIVERSIFIED_FINANCIALS = "다각화된금융"
    INSURANCE = "보험"
    # IT
    SOFTWARE = "소프트웨어와서비스"
    TECH_HARDWARE = "기술하드웨어와장비"
    SEMICONDUCTOR = "반도체와반도체장비"
    IT_SERVICE = "IT서비스"
    DISPLAY = "디스플레이"
    # 커뮤니케이션서비스
    TELECOM = "전기통신서비스"
    MEDIA = "미디어"
    INTERNET = "인터넷과카탈로그소매"
    GAME = "게임엔터테인먼트"
    # 유틸리티
    UTILITIES = "유틸리티"
    ELECTRIC = "전력"
    GAS_UTILITY = "가스"
    # 부동산
    REAL_ESTATE = "부동산"
    REIT = "리츠"
    # 기타
    UNKNOWN = "기타"


@dataclass
class SectorInfo:
    """SectorInfo — TODO 한국어 클래스 설명."""

    sector: Sector
    industryGroup: IndustryGroup
    confidence: float
    source: str

    def __repr__(self):
        return (
            f"SectorInfo({self.sector.value}/{self.industryGroup.value}, conf={self.confidence:.2f}, src={self.source})"
        )


@dataclass
class SectorParams:
    """SectorParams — TODO 한국어 클래스 설명."""

    discountRate: float = 10.0
    growthRate: float = 3.0
    perMultiple: float = 15
    pbrMultiple: float = 1.2
    evEbitdaMultiple: float = 8
    beta: float = 1.0
    exitMultiple: float = 8.0
    label: str = ""


# ── 데이터 로드 ──


@lru_cache(maxsize=1)
def _loadSectorData() -> dict:
    return json.loads((_DATA_DIR / "sectorParams.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _loadThresholds() -> dict:
    return json.loads((_DATA_DIR / "thresholds.json").read_text(encoding="utf-8"))


def _byValue(cls: type[Enum], val: str, default: Any = None) -> Any:
    for m in cls:
        if m.value == val:
            return m
    return default


# ── classify ──

# 수동 분류 키 뒤에 붙어도 같은 회사로 보는 꼬리: 우선주 표시(우, 우B, 2우B)와 지주회사 꼬리.
_OVERRIDE_HOLDING_TAILS = ("홀딩스", "지주", "Holdings")
_OVERRIDE_PREFERRED_TAIL = re.compile(r"^\d?우[A-C]?(\(전환\))?$")


def matchOverrideName(companyName: str, names: Iterable[str]) -> str | None:
    """수동 분류 키 가운데 회사명이 가리키는 키를 돌려준다.

    Args:
        companyName: 분류할 회사명.
        names: 수동 분류(manualOverrides)의 회사명 키.

    Returns:
        회사명이 키와 같으면 그 키. 회사명이 키로 시작하고 남은 꼬리가 우선주 표시나 지주회사
        꼬리이면 가장 긴 키. 그 밖에는 None.

    Notes:
        그룹 이름 키('LG', 'SK', '한화')가 계열사(LG생활건강, SK증권, 한화생명)를 가리키거나,
        짧은 회사명('원익')이 긴 키('원익IPS')에 들어간다고 같은 회사로 보지 않는다.
    """
    best: str | None = None
    for name in names:
        if companyName == name:
            return name
        if not name or not companyName.startswith(name):
            continue
        tail = companyName[len(name) :].strip()
        if tail in _OVERRIDE_HOLDING_TAILS or _OVERRIDE_PREFERRED_TAIL.match(tail):
            if best is None or len(name) > len(best):
                best = name
    return best


def classify(
    companyName: str,
    kindIndustry: str | None = None,
    mainProducts: str | None = None,
) -> SectorInfo:
    """회사명/업종/주요제품으로 섹터 분류."""
    data = _loadSectorData()

    # 1. 수동 override
    overrides = data.get("manualOverrides", {})
    if companyName in overrides:
        ov = overrides[companyName]
        return SectorInfo(
            sector=_byValue(Sector, ov["sector"], Sector.UNKNOWN),
            industryGroup=_byValue(IndustryGroup, ov["industryGroup"], IndustryGroup.UNKNOWN),
            confidence=1.0,
            source="override",
        )

    # 1.5 우선주·지주회사 이름 매칭 (삼성전자우, 오리온홀딩스)
    matched = matchOverrideName(companyName, overrides)
    if matched:
        ov = overrides[matched]
        return SectorInfo(
            sector=_byValue(Sector, ov["sector"], Sector.UNKNOWN),
            industryGroup=_byValue(IndustryGroup, ov["industryGroup"], IndustryGroup.UNKNOWN),
            confidence=0.95,
            source="override_partial",
        )

    # 2. 주요제품 키워드 매칭 (KSIC보다 우선 — 더 구체적)
    # 지주사("홀딩스", "지주")는 키워드 매칭 건너뛰기 — KSIC가 더 정확
    _HOLDING_KEYWORDS = ("홀딩스", "지주", "Holdings")
    isHolding = any(h in companyName for h in _HOLDING_KEYWORDS)

    if mainProducts and not isHolding:
        result = _matchProductKeywords(mainProducts, data.get("productKeywords", {}))
        if result:
            sector, ig, score = result
            return SectorInfo(
                sector=_byValue(Sector, sector, Sector.UNKNOWN),
                industryGroup=_byValue(IndustryGroup, ig, IndustryGroup.UNKNOWN),
                confidence=min(0.9, 0.6 + score * 0.1),
                source="keyword",
            )

    # 3. KSIC 매핑
    if kindIndustry:
        ksicMap = data.get("ksicMapping", {})
        for ksic, mapping in ksicMap.items():
            if ksic in kindIndustry or kindIndustry in ksic:
                return SectorInfo(
                    sector=_byValue(Sector, mapping["sector"], Sector.UNKNOWN),
                    industryGroup=_byValue(IndustryGroup, mapping["industryGroup"], IndustryGroup.UNKNOWN),
                    confidence=0.7,
                    source="ksic",
                )

    return SectorInfo(sector=Sector.UNKNOWN, industryGroup=IndustryGroup.UNKNOWN, confidence=0.0, source="unknown")


def _matchProductKeywords(
    products: str,
    keywordMap: dict[str, list[str]],
) -> tuple[str, str, int] | None:
    """주요제품 텍스트에서 키워드 매칭. sector|ig 키 → 점수."""
    if not products:
        return None

    productsLower = products.lower()
    best: tuple[str, str, int] | None = None
    bestScore = 0

    for key, keywords in keywordMap.items():
        parts = key.split("|")
        if len(parts) != 2:
            continue
        sector, ig = parts
        score = sum(1 for kw in keywords if kw.lower() in productsLower)
        if score > bestScore:
            bestScore = score
            best = (sector, ig, score)

    return best if best and bestScore > 0 else None


# ── getParams ──


def getParams(sectorInfo: SectorInfo | None = None) -> SectorParams:
    """섹터별 밸류에이션 파라미터. IndustryGroup 우선, Sector fallback."""
    data = _loadSectorData()
    sp = data.get("sectorParams", {})
    igp = data.get("industryGroupParams", {})

    if sectorInfo is None:
        return SectorParams()

    igVal = sectorInfo.industryGroup.value if sectorInfo.industryGroup else ""
    if igVal in igp:
        p = igp[igVal]
        return SectorParams(
            discountRate=p["discountRate"],
            growthRate=p["growthRate"],
            perMultiple=p["perMultiple"],
            pbrMultiple=p["pbrMultiple"],
            evEbitdaMultiple=p["evEbitdaMultiple"],
            beta=p["beta"],
            exitMultiple=p["exitMultiple"],
            label=p.get("label", ""),
        )

    sVal = sectorInfo.sector.value if sectorInfo.sector else ""
    if sVal in sp:
        p = sp[sVal]
        return SectorParams(
            discountRate=p["discountRate"],
            growthRate=p["growthRate"],
            perMultiple=p["perMultiple"],
            pbrMultiple=p["pbrMultiple"],
            evEbitdaMultiple=p["evEbitdaMultiple"],
            beta=p["beta"],
            exitMultiple=p["exitMultiple"],
            label=p.get("label", ""),
        )

    return SectorParams()


def getSectorParamsByName(name: str) -> SectorParams | None:
    """섹터/산업그룹 이름(문자열)으로 SectorParams 직접 조회.

    bottomUpBeta 등 섹터 이름만 알고 있는 호출처 편의용.
    이름이 industryGroup 또는 sector 값과 일치하면 해당 params 반환, 없으면 None.
    """
    if not name:
        return None
    data = _loadSectorData()
    igp = data.get("industryGroupParams", {})
    sp = data.get("sectorParams", {})

    def _toParams(p: dict) -> SectorParams:
        return SectorParams(
            discountRate=p["discountRate"],
            growthRate=p["growthRate"],
            perMultiple=p["perMultiple"],
            pbrMultiple=p["pbrMultiple"],
            evEbitdaMultiple=p["evEbitdaMultiple"],
            beta=p["beta"],
            exitMultiple=p["exitMultiple"],
            label=p.get("label", ""),
        )

    if name in igp:
        return _toParams(igp[name])
    if name in sp:
        return _toParams(sp[name])
    return None


@dataclass(frozen=True)
class MarketParams:
    """국가별 시장 파라미터."""

    riskFreeRate: float
    equityRiskPremium: float
    countryRiskPremium: float
    defaultTaxRate: float
    gdpGrowth: float

    @property
    def totalErp(self) -> float:
        """totalErp — TODO 한국어 동작 설명."""
        return self.equityRiskPremium + self.countryRiskPremium

    def ke(self, beta: float = 1.0) -> float:
        """ke — TODO 한국어 동작 설명."""
        return self.riskFreeRate + beta * self.totalErp


MARKET_KR = MarketParams(
    riskFreeRate=3.5, equityRiskPremium=5.5, countryRiskPremium=0.9, defaultTaxRate=22.0, gdpGrowth=4.0
)
MARKET_US = MarketParams(
    riskFreeRate=4.2, equityRiskPremium=5.5, countryRiskPremium=0.0, defaultTaxRate=21.0, gdpGrowth=4.5
)
MARKET_PARAMS: dict[str, MarketParams] = {"KRW": MARKET_KR, "USD": MARKET_US}


def getMarketParams(currency: str = "KRW") -> MarketParams:
    """통화 기반 시장 파라미터."""
    return MARKET_PARAMS.get(currency, MARKET_KR)


# ── getThresholds ──


def getThresholds(
    sector: Sector | str | None = None,
    industryGroup: IndustryGroup | str | None = None,
) -> dict:
    """섹터별 신용등급 기준표. IndustryGroup 우선, Sector fallback, default."""
    all_t = _loadThresholds()

    # IndustryGroup 우선
    if industryGroup:
        igVal = industryGroup.value if isinstance(industryGroup, IndustryGroup) else str(industryGroup)
        key = f"ig:{igVal}"
        if key in all_t:
            return all_t[key]

    # Sector
    if sector:
        sVal = sector.value if isinstance(sector, Sector) else str(sector)
        key = f"sector:{sVal}"
        if key in all_t:
            return all_t[key]

    return all_t.get("_default", {})


__all__ = [
    "Sector",
    "IndustryGroup",
    "SectorInfo",
    "SectorParams",
    "MarketParams",
    "MARKET_KR",
    "MARKET_US",
    "MARKET_PARAMS",
    "classify",
    "getParams",
    "getMarketParams",
    "getThresholds",
    "getSectorParamsByName",
]
