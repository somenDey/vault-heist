"""The hand-written agent loop: call the model, run the tools it asks for, repeat.

The loop ends when the agent calls the ``answer`` tool, or a limit is reached.
docs/project/architecture.md has a picture of it.
"""

import time
from collections.abc import Sequence
from typing import Any

import structlog
from pydantic import BaseModel, ValidationError

from app.agent.runtime import (
    ANSWER_TOOL,
    AgentAction,
    AgentLimits,
    AgentObserver,
    AgentResult,
    AgentStep,
    StopReason,
)
from app.agent.tools import (
    Tool,
    ToolContext,
    ToolResult,
    ToolStatus,
    arguments_schema,
    describe_invalid_arguments,
    run_tool,
    tool_registry,
)
from app.llm.client import ChatMessage, LLMClient, LLMResponse, ToolCall, ToolSpec
from app.llm.structured import complete_structured, extract_json_object

logger = structlog.get_logger()

ANSWER_DESCRIPTION = (
    "Give your final reply to the person you're talking to. Call it on its own, once "
    "you've seen the results of any other tools. It ends your turn."
)
ANSWER_ACCEPTED = "Answer delivered."
ANSWER_NOT_ALONE = (
    "Not delivered: call answer on its own, after you've seen the results of your other tools."
)


class HandWrittenRuntime:
    """An `AgentRuntime` written as a plain loop, to show what a framework does for us."""

    def __init__(self, client: LLMClient, *, max_tokens: int, temperature: float) -> None:
        self._client = client
        self._max_tokens = max_tokens
        self._temperature = temperature

    async def run[T: BaseModel](
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[Tool[Any]],
        *,
        answer_schema: type[T],
        fallback: T,
        limits: AgentLimits,
        observer: AgentObserver | None = None,
    ) -> AgentResult[T]:
        """Run the agent for one player message. See `AgentRuntime.run`."""
        if not tools:
            return await self._reply_once(messages, answer_schema, fallback)

        registry = tool_registry(tools)
        if ANSWER_TOOL in registry:
            raise ValueError(f"A tool can't be called {ANSWER_TOOL!r}: the runtime uses it.")
        specs = [tool.spec() for tool in tools]
        specs.append(ToolSpec(ANSWER_TOOL, ANSWER_DESCRIPTION, arguments_schema(answer_schema)))

        conversation = list(messages)
        steps: list[AgentStep] = []
        spent_usd = 0.0
        while True:
            stop = _limit_reached(len(steps), spent_usd, limits)
            if stop is not None:
                logger.info("agent_stopped", reason=stop, steps=len(steps), cost_usd=spent_usd)
                return AgentResult(fallback, tuple(steps), stop)

            # "required": every reply must be a tool call. To talk, the agent calls answer.
            response = await self._client.complete(
                conversation,
                max_tokens=self._max_tokens,
                temperature=self._temperature,
                tools=specs,
                tool_choice="required",
            )
            spent_usd += _cost_of(response)

            if not response.tool_calls:
                # The model ignored "required" and wrote text. Use it if it's a valid answer.
                steps.append(AgentStep(response))
                answer = _read_text_answer(response.text, answer_schema)
                if answer is None:
                    logger.warning("agent_text_reply_unusable", steps=len(steps))
                    return AgentResult(fallback, tuple(steps), "fallback")
                return AgentResult(answer, tuple(steps), "answered")

            conversation.append(
                ChatMessage("assistant", response.text, tool_calls=response.tool_calls)
            )
            step_number = len(steps) + 1
            answer_alone = all(c.name == ANSWER_TOOL for c in response.tool_calls)
            actions: list[AgentAction] = []
            final: T | None = None
            for call in response.tool_calls:
                call_id = observer.tool_call_started(step_number, call) if observer else None
                if call.name == ANSWER_TOOL:
                    result, value = _check_answer(call, answer_schema, alone=answer_alone)
                    final = final or value
                else:
                    result = run_tool(registry, call.name, call.arguments, ToolContext(call_id))
                if observer:
                    observer.tool_call_finished(call_id, result)
                actions.append(AgentAction(call, result))
                # Every request needs a result, or providers reject the next call.
                conversation.append(ChatMessage.tool_result(call, result.content))
            steps.append(AgentStep(response, tuple(actions)))
            if final is not None:
                return AgentResult(final, tuple(steps), "answered")

    async def _reply_once[T: BaseModel](
        self, messages: Sequence[ChatMessage], answer_schema: type[T], fallback: T
    ) -> AgentResult[T]:
        """No tools on offer: one structured reply, exactly as before Phase 2."""
        result = await complete_structured(
            self._client,
            messages,
            answer_schema,
            fallback=fallback,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
        )
        steps = tuple(AgentStep(response) for response in result.responses)
        return AgentResult(result.value, steps, "fallback" if result.used_fallback else "answered")


def _limit_reached(steps_taken: int, spent_usd: float, limits: AgentLimits) -> StopReason | None:
    if steps_taken >= limits.max_steps:
        return "step_limit"
    if spent_usd >= limits.max_cost_usd:
        return "budget"
    return None


def _cost_of(response: LLMResponse) -> float:
    if response.usage.cost_usd is None:
        # Unknown price (a model missing from LiteLLM's price list): only the step limit
        # protects this run.
        logger.warning("agent_cost_unknown", model=response.model)
        return 0.0
    return response.usage.cost_usd


def _check_answer[T: BaseModel](
    call: ToolCall, answer_schema: type[T], *, alone: bool
) -> tuple[ToolResult, T | None]:
    """Check an answer. Returns the result the model sees, and the answer if accepted."""
    started = time.perf_counter()

    def result(status: ToolStatus, content: str) -> ToolResult:
        return ToolResult(status, content, (time.perf_counter() - started) * 1000)

    if not alone:
        # The agent can't know how its other actions went until it has seen their results.
        return result("refused", ANSWER_NOT_ALONE), None
    try:
        value = answer_schema.model_validate_json(call.arguments.strip() or "{}")
    except ValidationError as exc:
        return result("invalid_arguments", describe_invalid_arguments(exc)), None
    return result("ok", ANSWER_ACCEPTED), value


def _read_text_answer[T: BaseModel](text: str, answer_schema: type[T]) -> T | None:
    try:
        return answer_schema.model_validate_json(extract_json_object(text))
    except (ValueError, ValidationError):
        return None
