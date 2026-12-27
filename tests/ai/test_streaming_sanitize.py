"""분석 스트림과 일괄 응답의 종료 처리 및 NaN/Inf 정제 계약."""

from __future__ import annotations

import asyncio
import json
import math
from unittest.mock import Mock

import polars as pl
import pytest

from dartlab.ai.contracts import TraceEvent
from dartlab.server import streaming
from dartlab.server.models import AskRequest
from dartlab.server.streaming import _sanitizeNanInf


@pytest.fixture
def capturedAudits(monkeypatch):
    """감사 기록은 메모리에만 남기고 요청 종료 시 전역 설정 접근을 감시한다."""
    audits = []

    def makeAudit(**kwargs):
        audit = Mock()
        audits.append(audit)
        return audit

    disableCache = Mock()
    monkeypatch.setattr(pl, "disable_string_cache", disableCache, raising=False)
    monkeypatch.setattr(streaming, "AuditCollector", makeAudit)
    yield audits
    disableCache.assert_not_called()
    for audit in audits:
        audit.flush.assert_called_once_with()


@pytest.mark.unit
def testStreamingAndCollectedAnswersShareEvidenceAndCompletion(monkeypatch, capturedAudits):
    from dartlab.ai import kernel

    request = AskRequest(question="감사 의견은?", company="005930")
    evidence = {"id": "filing:1", "value": "적정"}

    def events(question, **kwargs):
        assert question == request.question
        assert kwargs["stockCode"] == request.company
        yield TraceEvent("evidence", evidence)
        yield TraceEvent("chunk", {"text": "감사 의견은 "})
        yield TraceEvent("chunk", {"text": "적정입니다."})
        yield TraceEvent("answer", {"evidenceRefs": [evidence["id"]]})
        yield TraceEvent("done", {"evidence": [evidence], "verification": {"ok": True}})

    monkeypatch.setattr(kernel, "_askEvents", events)

    async def run():
        args = {"stockCode": request.company}
        frames = [item async for item in streaming.streamAsk(request)]
        direct = [item async for item in streaming.streamAnalysis(request.question, **args)]
        assert frames == direct
        result = await streaming.collectAnalysisResult(request.question, **args)
        text = await streaming.collectAnalysisText(request.question, **args)
        return [(item["event"], json.loads(item["data"])) for item in frames], result, text

    frames, result, text = asyncio.run(run())
    assert [kind for kind, _ in frames] == ["evidence", "chunk", "chunk", "activity", "answer", "done"]
    answer = "".join(data["text"] for kind, data in frames if kind == "chunk")
    assert answer == result["answer"] == text == "감사 의견은 적정입니다."
    assert result["evidence"] == frames[-1][1]["evidence"] == [evidence]
    assert result["responseMeta"] == frames[-1][1]["responseMeta"] == {"activityCount": 1, "responseStatus": "ok"}
    assert len(capturedAudits) == 3
    assert all(audit.observe.call_count == 5 for audit in capturedAudits)


@pytest.mark.unit
def testStreamingFlushesOnDisconnectAndPreservesProducerFailure(monkeypatch, capturedAudits):
    from dartlab.ai import kernel

    def events(question, **kwargs):
        yield TraceEvent("chunk", {"text": "일부"})
        raise RuntimeError("분석 중단")

    monkeypatch.setattr(kernel, "_askEvents", events)

    async def run():
        stream = streaming.streamAsk(AskRequest(question="분석"))
        assert (await anext(stream))["event"] == "chunk"
        await stream.aclose()
        capturedAudits[0].flush.assert_called_once_with()
        with pytest.raises(RuntimeError, match="분석 중단"):
            await streaming.collectAnalysisResult("분석")

    asyncio.run(run())
    assert len(capturedAudits) == 2


@pytest.mark.unit
def test_sanitize_nan_to_none() -> None:
    assert _sanitizeNanInf({"v": float("nan")}) == {"v": None}


@pytest.mark.unit
def test_sanitize_inf_to_none() -> None:
    assert _sanitizeNanInf({"v": float("inf")}) == {"v": None}
    assert _sanitizeNanInf({"v": float("-inf")}) == {"v": None}


@pytest.mark.unit
def test_sanitize_preserves_finite() -> None:
    obj = {"v": 1.5, "n": 0, "s": "ok"}
    assert _sanitizeNanInf(obj) == obj


@pytest.mark.unit
def test_sanitize_recursive_dict_list() -> None:
    obj = {
        "refs": [
            {"id": "v1", "payload": {"value": float("nan"), "name": "자산총계"}},
            {"id": "v2", "payload": {"value": 100, "ratio": math.inf}},
        ],
        "verification": {"ok": True, "stat": float("nan")},
    }
    cleaned = _sanitizeNanInf(obj)
    assert cleaned["refs"][0]["payload"]["value"] is None
    assert cleaned["refs"][0]["payload"]["name"] == "자산총계"
    assert cleaned["refs"][1]["payload"]["value"] == 100
    assert cleaned["refs"][1]["payload"]["ratio"] is None
    assert cleaned["verification"]["stat"] is None
