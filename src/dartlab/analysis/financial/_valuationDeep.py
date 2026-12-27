"""valuation.py 깊이 — facade. 본체는 `_valuationDeepProxies` / `_valuationDeepFuncs`.

calcPriceTarget + _classifyCompanyType + calcValuationSynthesis + calcValuationFlags
+ lazy proxy. valuation.py 본체에서 BC re-export.
"""

from __future__ import annotations

from dartlab.analysis.financial._valuationDeepFuncs import (
    _classifyCompanyType,
    calcPriceTarget,
    calcValuationFlags,
    calcValuationSynthesis,
)
from dartlab.analysis.financial._valuationDeepProxies import __getattr__ as __getattr__
from dartlab.analysis.financial._valuationDeepProxies import (
    _fetchPriceContext,
    _getSectorParams,
    _getSeriesAndShares,
    _resolveSectorKey,
    _rimCalc,
    calcDcf,
    calcDdm,
    calcNavValuation,
    calcRelativeValuation,
    calcResidualIncome,
    calcReverseImplied,
    calcSensitivity,
    computePriceTarget,
)

__all__ = [
    "_classifyCompanyType",
    "_fetchPriceContext",
    "_getSectorParams",
    "_getSeriesAndShares",
    "_resolveSectorKey",
    "_rimCalc",
    "calcDcf",
    "calcDdm",
    "calcNavValuation",
    "calcPriceTarget",
    "calcRelativeValuation",
    "calcResidualIncome",
    "calcReverseImplied",
    "calcSensitivity",
    "calcValuationFlags",
    "calcValuationSynthesis",
    "computePriceTarget",
]
