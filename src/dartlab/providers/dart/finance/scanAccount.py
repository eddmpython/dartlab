"""계정과 재무비율의 기존 일괄 조회 경로를 유지한다."""

from dartlab.providers.dart.finance import scanAccountQuery as _scanAccountQuery
from dartlab.providers.dart.finance.scanRatio import _RATIO_DEFS as _RATIO_DEFS
from dartlab.providers.dart.finance.scanRatio import scanRatio as scanRatio
from dartlab.providers.dart.finance.scanRatio import scanRatioList as scanRatioList

# 기존 호출 경로에서도 분리된 모듈과 동일한 객체를 제공한다.
_REPRT_TO_Q = _scanAccountQuery._REPRT_TO_Q
_SCAN_ACCOUNT_BASE_COLS = _scanAccountQuery._SCAN_ACCOUNT_BASE_COLS
_SCAN_ACCOUNT_MEMORY_BUDGET_MB = _scanAccountQuery._SCAN_ACCOUNT_MEMORY_BUDGET_MB
_buildFastKeys = _scanAccountQuery._buildFastKeys
_emptyStockCodeFrame = _scanAccountQuery._emptyStockCodeFrame
_parseAmount = _scanAccountQuery._parseAmount
_parseAmountCol = _scanAccountQuery._parseAmountCol
_resolveSjDiv = _scanAccountQuery._resolveSjDiv
_resolveSnakeId = _scanAccountQuery._resolveSnakeId
_scanAccountColumns = _scanAccountQuery._scanAccountColumns
_scanAccountFromMerged = _scanAccountQuery._scanAccountFromMerged
scanAccount = _scanAccountQuery.scanAccount
scanAccountList = _scanAccountQuery.scanAccountList
