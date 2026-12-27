"""LLM provider 추상 베이스."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Generator, Iterator, cast

from dartlab.ai.types import LLMConfig, LLMResponse, ToolResponse

if TYPE_CHECKING:
    from openai.types.chat import ChatCompletionMessageParam

    from dartlab.ai.providers import ProviderTurn
    from dartlab.ai.settings.types import LLMConfig as EventConfig
    from dartlab.ai.tools.types import ToolSpec


# 새 provider adapter 들 (anthropic / openai / google / dartlab) 이 stream API 로
# yield 하는 단위 이벤트. kind ∈ {text, tool_call, stop, error} 등. data 는 kind 별
# 의미 있는 dict (text→{"delta": str}, tool_call→{"id","name","arguments"}, stop→
# {"reason","usage"}). agent loop 가 kind 로 분기.
@dataclass(frozen=True)
class LLMEvent:
    """stream API 단위 이벤트 — kind {text/tool_call/stop/error} + data."""

    kind: str
    data: dict[str, Any] = field(default_factory=dict)


# Provider 가 받는 message 의 type alias. role + content 를 가진 dict.
# tool 호출 중간 메시지는 tool_call_id, tool_calls 등 추가 키 가질 수 있어 Any.
Msg = dict[str, Any]


class RateLimitError(Exception):
    """429 rate limit 에러. fallback 체인에서 다음 프로바이더로 전환 트리거."""

    def __init__(self, provider: str, message: str = "", retryAfter: float | None = None):
        self.provider = provider
        self.retryAfter = retryAfter
        super().__init__(message or f"{provider}: rate limit 초과")


class _EventProvider(ABC):
    """도구 명세와 메시지를 받아 이벤트를 순서대로 돌려주는 공급자."""

    name: str
    defaultModel: str

    def __init__(self, config: EventConfig):
        self.config = config

    @property
    def resolvedModel(self) -> str:
        """요청 모델이 비었을 때 공급자의 기본 모델을 사용한다."""
        return self.config.model or self.defaultModel

    @property
    def supportsCacheControl(self) -> bool:
        """공급자가 메시지 캐시를 명시적으로 요청할 수 있는지 반환한다."""
        return False

    @abstractmethod
    def checkAvailable(self) -> bool:
        """인증과 SDK 준비 상태를 점검한다."""

    @abstractmethod
    def complete(self, messages: list[Msg], tools: list[ToolSpec], *, stream: bool = True) -> Iterator[LLMEvent]:
        """모델 응답을 텍스트, 도구 호출, 종료 이벤트로 나눠 전달한다."""


def _chatMessages(messages: list[dict[str, str]]) -> list[ChatCompletionMessageParam]:
    """문자열 메시지의 역할과 필수 식별자를 SDK에 넘기기 전에 검증한다."""
    result = []
    for message in messages:
        role = message.get("role")
        if role not in {"system", "developer", "user", "assistant", "tool", "function"}:
            raise ValueError(f"지원하지 않는 메시지 역할입니다. {role}")
        if not isinstance(message.get("content"), str):
            raise ValueError("메시지 본문은 문자열이어야 합니다.")
        if role == "tool" and not message.get("tool_call_id"):
            raise ValueError("도구 응답에 tool_call_id가 필요합니다.")
        if role == "function" and not message.get("name"):
            raise ValueError("함수 응답에 name이 필요합니다.")
        result.append(cast("ChatCompletionMessageParam", message))
    return result


class BaseProvider(ABC):
    """모든 LLM provider의 추상 기반."""

    name: str = "base"

    def __init__(self, config: LLMConfig):
        self.config = config

    @abstractmethod
    def complete(self, messages: list[dict[str, str]]) -> LLMResponse:
        """동기 completion 호출."""
        ...

    @abstractmethod
    def stream(self, messages: list[dict[str, str]]) -> Generator[str, None, None]:
        """스트리밍 completion (generator)."""
        ...

    @abstractmethod
    def checkAvailable(self) -> bool:
        """provider 접근 가능 여부 확인."""
        ...

    @property
    @abstractmethod
    def defaultModel(self) -> str:
        """provider 기본 모델명."""
        ...

    @property
    def resolvedModel(self) -> str:
        """사용자 설정 모델 또는 기본 모델명 반환."""
        return self.config.model or self.defaultModel

    @property
    def supportsNativeTools(self) -> bool:
        """이 provider가 네이티브 tool calling을 지원하는지."""
        return False

    @property
    def supportsCacheControl(self) -> bool:
        """시스템 프롬프트 캐시 경계(cache_control)를 지원하는지."""
        return False

    def completeWithTools(
        self,
        messages: list[dict],
        tools: list[dict],
        *,
        toolChoice: str | None = None,
    ) -> ToolResponse:
        """tool 미지원 fallback — complete() 위임 + 빈 toolCalls 반환."""
        response = self.complete(messages)
        return ToolResponse(
            answer=response.answer,
            provider=response.provider,
            model=response.model,
            toolCalls=[],
            usage=response.usage,
            context_tables=response.context_tables,
        )

    def generate(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ProviderTurn:
        """도구 호출 응답을 워크벤치가 사용하는 단일 결과로 변환한다.

        Args:
            messages: 공급자 형식의 대화 내역.
            tools: 노출할 도구 정의.
        Returns:
            답변과 구조화한 도구 호출.
        Raises:
            ValueError: 공급자가 인자를 처리하지 못했을 때.
        Example:
            provider.generate([{"role": "user", "content": "요약"}], [])
        """
        from dartlab.ai.providers import ProviderTurn, ToolCall

        response = self.completeWithTools(messages, tools)
        calls = [ToolCall(id=call.id, name=call.name, args=call.arguments) for call in response.toolCalls]
        return ProviderTurn(content=response.answer, toolCalls=calls)

    def streamWithTools(
        self,
        messages: list[dict],
        tools: list[dict],
        *,
        toolChoice: str | None = None,
    ) -> Generator:
        """stream + tool 미지원 fallback — completeWithTools 1 회 yield."""
        resp = self.completeWithTools(messages, tools, toolChoice=toolChoice)
        yield resp

    def formatToolResult(self, toolCallId: str, result: str) -> dict:
        """tool 호출 결과 → message dict (OpenAI 호환 role=tool 형식)."""
        return {
            "role": "tool",
            "tool_call_id": toolCallId,
            "content": result,
        }

    def formatAssistantToolCalls(
        self,
        answer: str | None,
        toolCalls: list,
    ) -> dict:
        """assistant 응답 + tool_calls → message dict (OpenAI 호환 형식)."""
        import json

        msg: dict = {"role": "assistant", "content": answer}
        msg["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.name,
                    "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                },
            }
            for tc in toolCalls
        ]
        return msg


# 새 provider adapter 들이 사용하는 type alias. BaseProvider 와 동의어.
# 새 코드는 LLMProvider 를 type 힌트로 선호하고, BaseProvider 는 상속용 베이스로 유지.
LLMProvider = BaseProvider
