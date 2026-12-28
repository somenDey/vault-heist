"""How the game engine runs an agent: the interface every runtime implements.

There are two runtimes behind one interface: a hand-written loop (``loop.py``) and a
LangGraph graph (``graph.py``). The engine doesn't know which one it has.
See docs/project/decisions/0008-phase-2-agent-design.md and 0009-langgraph-runtime.md.
"""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.agent.tools import Tool, ToolResult
from app.llm.client import ChatMessage, LLMResponse, ToolCall

# How a run ended: Gus answered, a stop condition gave the fallback reply instead, or it
# paused until an action is approved.
StopReason = Literal["answered", "step_limit", "budget", "fallback", "paused"]

# The tool an agent calls to give its final reply. Ending on a tool call gives the loop
# one stop rule for every provider, and avoids asking for JSON output and tools at once.
ANSWER_TOOL = "answer"

# Asked before every tool runs, apart from answering. It gets the request, exactly as the
# model sent it, and the id of its record. ``wait`` pauses the run until someone approves it.
GateDecision = Literal["allow", "block", "wait"]
ActionGate = Callable[[ToolCall, int | None], Awaitable[GateDecision]]


@dataclass(frozen=True)
class AgentLimits:
    """The stop conditions for one player message.

    Attributes:
        max_steps: The most model calls the agent may make.
        max_cost_usd: The most the model calls may cost, in US dollars. It's checked
            before each call, so the last call can take a turn slightly over. Calls
            whose price is unknown can't be counted; then only ``max_steps`` applies.
    """

    max_steps: int
    max_cost_usd: float


@dataclass(frozen=True)
class AgentAction:
    """One tool the agent asked for, and what happened."""

    call: ToolCall
    result: ToolResult


@dataclass(frozen=True)
class AgentStep:
    """One model call, and the tool calls it asked for (answers included)."""

    response: LLMResponse
    actions: tuple[AgentAction, ...] = ()


@dataclass(frozen=True)
class PausedRun:
    """A run stopped at a tool call that needs approval. Plain data, so it can be stored.

    Attributes:
        conversation: The messages before the reply being worked on.
        steps: The finished steps.
        response: The reply being worked on.
        done: The results of the calls in that reply that have already run.
        call_id: The record id of the waiting call.
    """

    conversation: tuple[ChatMessage, ...]
    steps: tuple[AgentStep, ...]
    response: LLMResponse
    done: tuple[ToolResult, ...]
    call_id: int | None

    @property
    def waiting_call(self) -> ToolCall:
        """The call that needs approval."""
        return self.response.tool_calls[len(self.done)]


@dataclass(frozen=True)
class Resume:
    """Carry on a paused run, and whether the waiting call was approved."""

    paused: PausedRun
    approved: bool


@dataclass(frozen=True)
class AgentResult[T: BaseModel]:
    """The outcome of one run.

    Attributes:
        answer: The agent's final answer, or the fallback.
        steps: Every model call, in order.
        stop_reason: Why the run ended.
        paused: Where to carry on from, if the run is waiting for approval.
    """

    answer: T
    steps: tuple[AgentStep, ...]
    stop_reason: StopReason
    paused: PausedRun | None = None

    @property
    def responses(self) -> tuple[LLMResponse, ...]:
        """Every model call's response, for recording tokens and cost."""
        return tuple(step.response for step in self.steps)

    @property
    def actions(self) -> tuple[AgentAction, ...]:
        """Every tool the agent used, apart from answering. A waiting call isn't included."""
        actions = [action for step in self.steps for action in step.actions]
        if self.paused is not None:
            calls = self.paused.response.tool_calls
            actions += map(AgentAction, calls, self.paused.done)  # Stops before the waiting one.
        return tuple(a for a in actions if a.call.name != ANSWER_TOOL)

    @property
    def used_fallback(self) -> bool:
        """Whether the answer is the fallback rather than the agent's own."""
        return self.stop_reason != "answered"


class AgentObserver(Protocol):
    """Told about each tool call as it happens, so it's recorded even if the run fails later."""

    def tool_call_started(self, step: int, call: ToolCall) -> int | None:
        """A tool call is about to run. Return its recorded id, or None.

        Args:
            step: Which model call in this run asked for it, counting from 1.
            call: The request, exactly as the model sent it.
        """
        ...

    def tool_call_finished(self, call_id: int | None, result: ToolResult) -> None:
        """The tool call has finished. ``call_id`` is what `tool_call_started` returned."""
        ...


class AgentRuntime(Protocol):
    """Runs an agent for one player message, until it answers or a limit is reached."""

    async def run[T: BaseModel](
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[Tool[Any]],
        *,
        answer_schema: type[T],
        fallback: T,
        limits: AgentLimits,
        observer: AgentObserver | None = None,
        gate: ActionGate | None = None,
        resume: Resume | None = None,
    ) -> AgentResult[T]:
        """Run the agent.

        Args:
            messages: The system prompt, the history and the player's new message.
            tools: The tools on offer, already bound to whatever they act on. With none,
                the agent replies once, as in Phase 1.
            answer_schema: The shape of the final answer, e.g. Gus's ``{reply, suspicion}``.
            fallback: The answer to give when the agent doesn't produce a valid one.
            limits: The stop conditions.
            observer: Told about each tool call as it happens.
            gate: Decides whether each tool may run. Without one, every tool may.
            resume: Carry on a paused run instead of starting one. ``messages`` is then
                ignored: the paused run holds the conversation.

        Raises:
            LLMError: If a model call fails. Tool calls already made have been reported
                to the observer, and whatever they changed stays changed.
            ValueError: If a tool is called ``answer``, a name the runtime keeps for itself.
        """
        ...
