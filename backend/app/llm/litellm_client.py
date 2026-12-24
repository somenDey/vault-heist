"""`LLMClient` implementation backed by LiteLLM, which speaks to every provider."""

import json
import os
import time
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, SecretStr

from app.core.config import Settings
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

# Use the data files bundled with LiteLLM instead of downloading them at runtime:
# the model price list, and Anthropic's list of supported beta headers.
# Without this, a slow or blocked network adds seconds to the first call.
# Must be set before litellm is imported.
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
os.environ.setdefault("LITELLM_LOCAL_ANTHROPIC_BETA_HEADERS", "True")

import litellm

litellm.suppress_debug_info = True


class LiteLLMClient:
    """Calls any model LiteLLM supports.

    Model names have a provider prefix, e.g. ``anthropic/claude-haiku-4-5-20251001``
    or ``ollama_chat/granite4.2:8b``.
    """

    def __init__(
        self,
        model: str,
        *,
        api_key: SecretStr | None = None,
        api_base: str | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._model = model
        self._provider = litellm.get_llm_provider(model)[1]
        self._api_key = api_key
        self._api_base = api_base
        self._timeout_seconds = timeout_seconds

    @classmethod
    def from_settings(cls, settings: Settings) -> "LiteLLMClient":
        """Build a client for ``settings.llm_model``, with that provider's key."""
        provider = litellm.get_llm_provider(settings.llm_model)[1]
        api_keys: dict[str, SecretStr | None] = {
            "anthropic": settings.anthropic_api_key,
            "openai": settings.openai_api_key,
            "gemini": settings.gemini_api_key,
        }
        is_ollama = provider.startswith("ollama")
        return cls(
            settings.llm_model,
            api_key=api_keys.get(provider),
            api_base=settings.ollama_api_base if is_ollama else None,
            timeout_seconds=settings.llm_timeout_seconds,
        )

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
        """Generate the next assistant message. See `LLMClient.complete`."""
        check_request(response_schema, tools)
        tool_options: dict[str, Any] = {}
        if tools:
            tool_options = {
                "tools": [_to_litellm_tool(t) for t in tools],
                "tool_choice": tool_choice,
            }
        started = time.perf_counter()
        try:
            response = await litellm.acompletion(
                model=self._model,
                messages=[_to_litellm_message(m) for m in messages],
                max_tokens=max_tokens,
                temperature=temperature,
                response_format=response_schema,
                **tool_options,
                # Ask "thinking" models to answer directly: thinking costs tokens
                # and time, and some models leak it into the reply. Anthropic also
                # refuses "required" tool choice while thinking is on.
                reasoning_effort="none",
                # Silently skip any parameter a provider doesn't support.
                drop_params=True,
                api_key=self._api_key.get_secret_value() if self._api_key else None,
                api_base=self._api_base,
                timeout=self._timeout_seconds,
            )
        except Exception as exc:  # LiteLLM raises many types; callers see one.
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        latency_ms = (time.perf_counter() - started) * 1000
        return self._to_llm_response(response, latency_ms)

    def _to_llm_response(self, response: Any, latency_ms: float) -> LLMResponse:
        """Convert LiteLLM's OpenAI-style response into our own type."""
        choice = response.choices[0]
        usage = getattr(response, "usage", None)
        tool_calls = tuple(_to_tool_call(c) for c in (choice.message.tool_calls or ()))
        return LLMResponse(
            text=choice.message.content or "",
            model=self._model,
            stop_reason=choice.finish_reason,
            usage=LLMUsage(
                input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                cost_usd=self._cost_of(response),
                latency_ms=latency_ms,
            ),
            tool_calls=tool_calls,
        )

    def _cost_of(self, response: Any) -> float | None:
        """Price the call from LiteLLM's price list; ``None`` if the model isn't listed.

        Local Ollama models are free, so they're priced at zero without asking
        LiteLLM: its price lookup for Ollama queries the Ollama server, which
        added about 2 seconds to every call.
        """
        if self._provider.startswith("ollama"):
            return 0.0
        try:
            return float(litellm.completion_cost(completion_response=response))
        except Exception:  # Unknown model or missing usage: cost is simply unknown.
            return None


def _to_litellm_tool(tool: ToolSpec) -> dict[str, Any]:
    """A tool in the OpenAI format, which LiteLLM converts for each provider."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": tool.parameters,
        },
    }


def _to_litellm_message(message: ChatMessage) -> dict[str, Any]:
    """A message in the OpenAI format, including tool requests and tool results."""
    if message.role == "tool":
        return {"role": "tool", "tool_call_id": message.tool_call_id, "content": message.content}
    converted: dict[str, Any] = {"role": message.role, "content": message.content}
    if message.tool_calls:
        converted["tool_calls"] = [
            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
            for c in message.tool_calls
        ]
        # A model that only asked for tools wrote no text. Some providers reject an
        # empty text block, so send none at all.
        converted["content"] = message.content or None
    return converted


def _to_tool_call(call: Any) -> ToolCall:
    """Convert one of LiteLLM's tool calls into ours."""
    arguments = call.function.arguments
    if not isinstance(arguments, str):  # Expected to be text, but don't trust it.
        arguments = json.dumps(arguments)
    return ToolCall(id=call.id, name=call.function.name or "", arguments=arguments)
