"""적정가 결과의 매수·매도 라벨(opinion, signal) 제거 예고 계약.

반환 dict는 유예 기간 동안 키를 유지하되 읽으면 경고를 내고, 보고서·AI·MCP 직렬화에는
라벨을 싣지 않는다 (DEPRECATION.md, 0.15.0 제거).
"""

from __future__ import annotations

import copy
import json
import pickle
import warnings

import pytest

from dartlab.ai.tools.engineCall import _jsonableResult
from dartlab.analysis.valuation.types import LABEL_REMOVE_VERSION, withLabelNotice
from dartlab.core.deprecation import DartlabDeprecationWarning, DeprecatedKeyDict, hiddenMappingKeys
from dartlab.story.builders.valuation import priceTargetBlock

pytestmark = pytest.mark.unit

_LABELS = ("매수", "매도", "strong_buy", "strong_sell", "buy", "sell")


def _dfvLike() -> dict:
    return {"dFV": 120_000.0, "currentPrice": 100_000.0, "upside": 20.0, "opinion": "매수", "confidence": "low"}


def _priceTargetLike() -> dict:
    return {
        "weightedTarget": 130_000.0,
        "currentPrice": 100_000.0,
        "upside": 30.0,
        "signal": "strong_buy",
        "percentiles": {"p10": 80_000.0, "p50": 125_000.0, "p90": 170_000.0},
        "scenarios": [],
    }


def test_label_key_warns_on_read_but_keeps_value() -> None:
    out = withLabelNotice(_dfvLike(), "opinion")
    assert isinstance(out, DeprecatedKeyDict)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        assert out["upside"] == 20.0
        assert out.get("dFV") == 120_000.0
        assert caught == []
        assert out["opinion"] == "매수"
        assert out.get("opinion") == "매수"
    assert len(caught) == 2
    assert all(issubclass(w.category, DartlabDeprecationWarning) for w in caught)
    assert LABEL_REMOVE_VERSION in str(caught[0].message)
    assert "upside" in str(caught[0].message)


def test_label_notice_is_noop_without_label_or_for_none() -> None:
    plain = {"dFV": None, "upside": None}
    assert withLabelNotice(plain, "opinion") is plain
    assert withLabelNotice(None, "opinion") is None
    assert hiddenMappingKeys(plain) == frozenset()


def test_label_notice_survives_copy_and_pickle() -> None:
    out = withLabelNotice(_dfvLike(), "opinion")
    for clone in (copy.deepcopy(out), pickle.loads(pickle.dumps(out))):
        assert isinstance(clone, DeprecatedKeyDict)
        assert hiddenMappingKeys(clone) == frozenset({"opinion"})
        assert dict(clone) == dict(out)


def test_ai_and_mcp_payload_omits_labels() -> None:
    for raw, key in ((_dfvLike(), "opinion"), (_priceTargetLike(), "signal")):
        result = withLabelNotice(raw, key, alternative="upside, percentiles")
        with warnings.catch_warnings():
            warnings.simplefilter("error", DartlabDeprecationWarning)
            payload = _jsonableResult(result)
        assert key not in payload
        assert payload["upside"] == raw["upside"]
        text = json.dumps(payload, ensure_ascii=False)
        assert not any(label in text for label in _LABELS)


def test_price_target_report_block_has_no_signal_label() -> None:
    result = withLabelNotice(_priceTargetLike(), "signal")
    with warnings.catch_warnings():
        warnings.simplefilter("error", DartlabDeprecationWarning)
        blocks = priceTargetBlock(result)
    text = repr(blocks)
    assert "투자 신호" not in text
    assert not any(label in text for label in _LABELS)
