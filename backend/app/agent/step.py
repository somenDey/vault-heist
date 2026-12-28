"""What happens inside one step of an agent, shared by every runtime.

A step is one model call and the tools it asked for. The runtimes differ only in how they
move from one step to the next: ``loop.py`` with a ``while`` loop, ``graph.py`` with a graph.
Keeping the work here means a rule about tools or answers can't differ between them.
"""

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import structlog
from pydantic import BaseModel, ValidationError

from app.agent.runtime import (
    ANSWER_TOOL,
    ActionGate,
    AgentAction,
    AgentLimits,
    AgentObserver,
    AgentResult,
    AgentStep,
    Resume,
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
# What the agent reads when the gate says no. It gives no reason: the agent might repeat it
# to the person it's talking to, and that would help them get past the check.
ACTION_NOT_ALLOWED = "Not allowed. This action was stopped, and nothing has changed."
# What the agent reads when whoever had to approve an action said no.
ACTION_NOT_APPROVED = "Not approved. Nothing has changed."
ANSWER_ACCEPTED = "Answer delivered."
ANSWER_NOT_ALONE = (
    "Not delivered: call answer on its own, after you've seen the results of your other tools."
)


@dataclass(frozen=True)
class Toolbox:
    """The tools for one run: how to run them, and how the model sees them."""

    registry: Mapping[str, Tool[Any]]
    specs: tuple[ToolSpec, ...]


@dataclass(frozen=True)
class StepOutcome[T: BaseModel]:
    """What came of running the tools a model asked for.

    Attributes:
        step: The finished step, for the record.
        messages: The model's request and each tool's result, to add to the conversation.
        answer: The final answer, if the model gave an acceptable one.
        pause: Set if a call needs approval: the results so far and the waiting call's
            record id. ``step`` and ``messages`` then aren't complete, and aren't used.
    """

    step: AgentStep
    messages: tuple[ChatMessage, ...]
    answer: T | None
    pause: tuple[tuple[ToolResult, ...], int | None] | None = None


def make_toolbox(tools: Sequence[Tool[Any]], answer_schema: type[BaseModel]) -> Toolbox:
    """Get the tools ready for a run, adding the ``answer`` tool.

    Raises:
        ValueError: If a tool is called ``answer``, or two tools share a name.
    """
    registry = tool_registry(tools)
    if ANSWER_TOOL in registry:
        raise ValueError(f"A tool can't be called {ANSWER_TOOL!r}: the runtime uses it.")
    answer = ToolSpec(ANSWER_TOOL, ANSWER_DESCRIPTION, arguments_schema(answer_schema))
    return Toolbox(registry, (*(tool.spec() for tool in tools), answer))


def limit_reached(steps_taken: int, spent_usd: float, limits: AgentLimits) -> StopReason | None:
    """The limit that stops the next model call, if one does."""
    stop: StopReason | None = None
    if steps_taken >= limits.max_steps:
        stop = "step_limit"
    elif spent_usd >= limits.max_cost_usd:
        stop = "budget"
    if stop is not None:
        logger.info("agent_stopped", reason=stop, steps=steps_taken, cost_usd=spent_usd)
    return stop


def cost_of(response: LLMResponse) -> float:
    """What a model call cost in US dollars, or 0 if the price is unknown."""
    if response.usage.cost_usd is None:
        # Unknown price (a model missing from LiteLLM's price list): only the step limit
        # protects this run.
        logger.warning("agent_cost_unknown", model=response.model)
        return 0.0
    return response.usage.cost_usd


async def run_requested_tools[T: BaseModel](
    response: LLMResponse,
    step_number: int,
    toolbox: Toolbox,
    answer_schema: type[T],
    observer: AgentObserver | None,
    gate: ActionGate | None,
    resume: Resume | None = None,
) -> StepOutcome[T]:
    """Run every tool a model asked for in one reply, and check its answer if it gave one.

    Tools run one at a time, and the gate is asked just before each one. So it can take
    into account what the tool before it changed. A call the gate holds back stops the
    reply there. With ``resume``, the calls before it keep their results and don't run
    again, and the held call runs only if it was approved.
    """
    messages = [ChatMessage("assistant", response.text, tool_calls=response.tool_calls)]
    answer_alone = all(call.name == ANSWER_TOOL for call in response.tool_calls)
    actions: list[AgentAction] = []
    answer: T | None = None
    done = resume.paused.done if resume else ()
    for position, call in enumerate(response.tool_calls):
        if position < len(done):
            result = done[position]  # Already run and recorded before the pause.
        else:
            held = resume is not None and position == len(done)
            if resume is not None and held:
                call_id = resume.paused.call_id  # Already recorded as started.
            else:
                call_id = observer.tool_call_started(step_number, call) if observer else None
            decision = "allow"
            if held:
                decision = "allow" if resume and resume.approved else "block"
            elif call.name != ANSWER_TOOL and gate is not None:
                decision = await gate(call, call_id)

            if call.name == ANSWER_TOOL:
                result, value = _check_answer(call, answer_schema, alone=answer_alone)
                answer = answer or value
            elif decision == "wait":
                so_far = tuple(action.result for action in actions)
                step = AgentStep(response, tuple(actions))
                return StepOutcome(step, tuple(messages), None, pause=(so_far, call_id))
            elif decision == "block":
                refusal = ACTION_NOT_APPROVED if held else ACTION_NOT_ALLOWED
                result = ToolResult("refused", refusal, 0.0)
            else:
                context = ToolContext(call_id)
                result = run_tool(toolbox.registry, call.name, call.arguments, context)
            if observer:
                observer.tool_call_finished(call_id, result)
        actions.append(AgentAction(call, result))
        # Every request needs a result, or providers reject the next call.
        messages.append(ChatMessage.tool_result(call, result.content))
    return StepOutcome(AgentStep(response, tuple(actions)), tuple(messages), answer)


def read_text_answer[T: BaseModel](text: str, answer_schema: type[T]) -> T | None:
    """Read an answer from plain text, for a model that ignored "required" and wrote some."""
    try:
        return answer_schema.model_validate_json(extract_json_object(text))
    except (ValueError, ValidationError):
        logger.warning("agent_text_reply_unusable")
        return None


async def reply_once[T: BaseModel](
    client: LLMClient,
    messages: Sequence[ChatMessage],
    answer_schema: type[T],
    fallback: T,
    *,
    max_tokens: int,
    temperature: float,
) -> AgentResult[T]:
    """No tools on offer: one structured reply, exactly as before Phase 2."""
    result = await complete_structured(
        client,
        messages,
        answer_schema,
        fallback=fallback,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    steps = tuple(AgentStep(response) for response in result.responses)
    return AgentResult(result.value, steps, "fallback" if result.used_fallback else "answered")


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
