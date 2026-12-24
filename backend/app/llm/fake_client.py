"""A scripted `LLMClient` for tests: no network, no cost, fully predictable."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import BaseModel

from app.llm.client import (
    ChatMessage,
    LLMError,
    LLMResponse,
    LLMUsage,
    ToolCall,
    ToolChoice,
    ToolSpec,
    check_request,
)

# A scripted reply: text, or a set of tool requests.
FakeReply = str | tuple[ToolCall, ...]


@dataclass(frozen=True)
class RecordedCall:
    """The arguments of one call made to a `FakeLLMClient`."""

    messages: tuple[ChatMessage, ...]
    max_tokens: int
    temperature: float
    response_schema: type[BaseModel] | None
    tools: tuple[ToolSpec, ...] = ()
    tool_choice: ToolChoice = "auto"


@dataclass
class FakeLLMClient:
    """Returns pre-written replies, in order, and records every call.

    A reply is text, or a tuple of `ToolCall`s for a model asking to use tools.

    Example:
        >>> client = FakeLLMClient(replies=['{"reply": "No.", "suspicion": 2}'])
        >>> client = FakeLLMClient(replies=[(ToolCall("call_1", "lookup_staff", "{}"),)])
    """

    replies: list[FakeReply]
    model: str = "fake/model"
    stop_reason: str = "stop"
    # What each call costs, in US dollars. None means "unknown", like an unlisted model.
    cost_usd: float | None = 0.0
    calls: list[RecordedCall] = field(default_factory=list)

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
        response_schema: type[BaseModel] | None = None,
        tools: Sequence[ToolSpec] = (),
        tool_choice: ToolChoice = "auto",
    ) -> LLMResponse:
        """Return the next scripted reply. See `LLMClient.complete`."""
        check_request(response_schema, tools)
        self.calls.append(
            RecordedCall(
                tuple(messages), max_tokens, temperature, response_schema, tuple(tools), tool_choice
            )
        )
        if not self.replies:
            raise LLMError("FakeLLMClient has no scripted replies left")
        reply = self.replies.pop(0)
        text, tool_calls = (reply, ()) if isinstance(reply, str) else ("", reply)
        return LLMResponse(
            text=text,
            model=self.model,
            stop_reason="tool_calls" if tool_calls else self.stop_reason,
            usage=LLMUsage(
                input_tokens=sum(len(m.content.split()) for m in messages),
                output_tokens=len(text.split()),
                cost_usd=self.cost_usd,
                latency_ms=0.0,
            ),
            tool_calls=tool_calls,
        )
