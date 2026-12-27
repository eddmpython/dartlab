"""공급자 종류별 호출 계약을 네트워크 없이 검증한다."""

from __future__ import annotations

import json

import pytest

from dartlab.ai.providers import ProviderConfig, createProvider, oauthCodex
from dartlab.ai.providers.catalog import createProvider as createEventProvider
from dartlab.ai.types import LLMConfig, ToolCall, ToolResponse

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("provider", ["anthropic", "google", "openai", "xai", "dartlab", "ollama"])
def testCatalogConfigurationDoesNotStartConnections(provider):
    configured = createEventProvider({"provider": provider, "model": "requested-model"})
    assert configured.resolvedModel == "requested-model"
    assert configured.config.provider == provider
    if provider == "dartlab":
        assert [event.kind for event in configured.complete([], [])] == ["stop"]


@pytest.mark.parametrize("provider", ["codex", "gemini"])
def testCompletionProviderProjectsCallsToWorkbench(provider, monkeypatch):
    configured = createProvider(ProviderConfig(provider=provider, model="chosen"))
    assert configured.resolvedModel == "chosen"
    response = ToolResponse(
        answer="확인 중",
        model="chosen",
        provider=provider,
        toolCalls=[ToolCall("1", "panel", {"axis": "IS"})],
    )
    monkeypatch.setattr(configured, "completeWithTools", lambda messages, tools: response)
    turn = configured.generate([], [])
    assert turn.content == response.answer
    assert turn.toolCalls[0].args == {"axis": "IS"}


def testCompatProviderKeepsUserSettingsImmutable():
    from dartlab.ai.providers.openaiCompat import OpenAICompatProvider

    original = LLMConfig(provider="groq")
    client = OpenAICompatProvider(original)
    assert original.baseUrl is None
    assert client.config.baseUrl.startswith("https://")


def testBufferedAndLiveEventsDeduplicateCompletedItems(monkeypatch):
    call = {"type": "function_call", "id": "item", "call_id": "tool", "name": "panel", "arguments": '{"axis":"IS"}'}
    answer = {"type": "message", "content": [{"type": "output_text", "text": "완료"}]}
    events = [
        {"type": "response.output_text.delta", "delta": "완료"},
        {"type": "response.output_item.added", "item": call},
        {"type": "response.function_call_arguments.delta", "item_id": "item", "delta": "{"},
        {"type": "response.output_item.done", "item": call},
        {"type": "response.output_item.done", "item": answer},
        {"type": "response.completed", "response": {"output": [answer, call]}},
    ]
    raw = "\n".join(f"data: {json.dumps(event)}" for event in events)
    expected = oauthCodex._parseSseResponse(raw)
    monkeypatch.setattr(oauthCodex, "_iterSseRawEvents", lambda token, body: iter(events))
    stream = list(oauthCodex._streamProviderTurnFromSse("token", {}))
    assert stream[0].text == expected.content == "완료"
    assert stream[-1].final and stream[-1].turn == expected
    assert len(expected.toolCalls) == 1
    assert expected.toolCalls[0].args == {"axis": "IS"}
