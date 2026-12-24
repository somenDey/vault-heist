"""Our provider-agnostic interface to language models.

Everything outside ``app/llm`` depends on these types, never on a provider SDK.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel

Role = Literal["system", "user", "assistant", "tool"]

# "auto": the model decides whether to use a tool. "required": it must use one.
ToolChoice = Literal["auto", "required"]


@dataclass(frozen=True)
class ToolCall:
    """A model's request to use a tool.

    Attributes:
        id: The provider's id for this request. The tool's result must carry the same id,
            so the model can tell which result answers which request.
        name: The tool the model asked for. It may not exist.
        arguments: The arguments as JSON text, exactly as the model wrote them. They may
            not be valid JSON: checking them is the caller's job.
    """

    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ChatMessage:
    """One message in a conversation.

    Attributes:
        role: Who it's from. ``tool`` is the result of a tool call, sent back to the model.
        content: The text.
        tool_calls: For an assistant message: the tools the model asked for.
        tool_call_id: For a tool message: the id of the request it answers.
    """

    role: Role
    content: str
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None

    @classmethod
    def tool_result(cls, call: ToolCall, content: str) -> "ChatMessage":
        """The message that answers a tool call."""
        return cls("tool", content, tool_call_id=call.id)


@dataclass(frozen=True)
class ToolSpec:
    """A tool as a model sees it: what it's called, what it does, and what it takes.

    Attributes:
        name: The name the model uses to ask for the tool, e.g. ``"issue_badge"``.
        description: One or two sentences the model reads to decide when to use it.
        parameters: A JSON schema describing the tool's arguments.
    """

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class LLMUsage:
    """What one model call cost us.

    Attributes:
        input_tokens: Tokens sent to the model (system prompt + history + new message).
        output_tokens: Tokens the model generated.
        cost_usd: Price of the call in US dollars; ``None`` if the provider's price is unknown.
        latency_ms: Wall-clock time from request to complete response.
    """

    input_tokens: int
    output_tokens: int
    cost_usd: float | None
    latency_ms: float


@dataclass(frozen=True)
class LLMResponse:
    """The result of one model call.

    Attributes:
        text: The generated text.
        model: The model that produced it.
        stop_reason: Why generation stopped, e.g. ``"stop"`` (finished), ``"length"``
            (hit ``max_tokens``, so the text is cut off) or ``"tool_calls"``.
        usage: Tokens, cost and latency.
        tool_calls: The tools the model asked for, if any, in the order it asked.
    """

    text: str
    model: str
    stop_reason: str | None
    usage: LLMUsage
    tool_calls: tuple[ToolCall, ...] = ()

    @property
    def truncated(self) -> bool:
        """Whether the reply was cut off by the ``max_tokens`` limit."""
        return self.stop_reason == "length"


class LLMError(Exception):
    """A model call failed: network error, bad API key, rate limit, timeout, etc."""


def check_request(response_schema: type[BaseModel] | None, tools: Sequence[ToolSpec]) -> None:
    """Refuse a request for JSON output and tools at once.

    Providers handle that mix differently, and some fake JSON output with a hidden
    tool that clashes with real ones. An agent finishes by calling an answer tool
    instead (docs/project/decisions/0008-phase-2-agent-design.md).

    Raises:
        ValueError: If both are given.
    """
    if response_schema is not None and tools:
        raise ValueError("Ask for a response schema or offer tools, not both.")


class LLMClient(Protocol):
    """Anything that can complete a conversation."""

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
        """Generate the next assistant message.

        Args:
            messages: The conversation so far, starting with the system prompt.
            max_tokens: Hard limit on the length (and so the cost) of the reply.
            temperature: Randomness, from 0 (most predictable) upwards.
            response_schema: If given, ask the model to reply with JSON matching
                this Pydantic model. Not every provider can enforce it, so callers
                must still validate the reply.
            tools: Tools the model may ask for. Send them on every call of a
                conversation that uses tools: some providers reject a conversation
                containing tool calls when no tools are offered.
            tool_choice: Whether the model may (``auto``) or must (``required``) ask
                for a tool. Ignored when no tools are offered.

        Raises:
            LLMError: If the call fails.
            ValueError: If both ``response_schema`` and ``tools`` are given.
        """
        ...
