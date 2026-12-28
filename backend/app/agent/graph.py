"""The same agent as ``loop.py``, built as a LangGraph graph.

Two nodes do the work: ``ask_model`` calls the model, ``run_tools`` runs what it asked for.
After each one, an edge reads the state and picks what happens next. The graph calls the
model through our own `LLMClient`, not a LangChain wrapper. The two versions are compared
in docs/project/decisions/0009-langgraph-runtime.md.
"""

import operator
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context
from pydantic import BaseModel

from app.agent.runtime import (
    ActionGate,
    AgentLimits,
    AgentObserver,
    AgentResult,
    AgentStep,
    PausedRun,
    Resume,
    StopReason,
)
from app.agent.step import (
    Toolbox,
    cost_of,
    limit_reached,
    make_toolbox,
    read_text_answer,
    reply_once,
    run_requested_tools,
)
from app.agent.tools import Tool
from app.llm.client import ChatMessage, LLMClient, LLMResponse


class AgentState(TypedDict):
    """What the agent knows so far. Nodes return changes to it, never edit it.

    ``Annotated[..., operator.add]`` tells LangGraph to add a node's value to what's
    there. Without it, the new value replaces the old one.
    """

    conversation: Annotated[list[ChatMessage], operator.add]
    steps: Annotated[list[AgentStep], operator.add]
    spent_usd: Annotated[float, operator.add]
    response: LLMResponse | None  # The latest reply, waiting for its tools to be run.
    answer: BaseModel | None
    stop_reason: StopReason | None  # Set once, by whichever node ends the run.
    resume: Resume | None  # Set when the run starts with a held call; cleared once used.
    paused: PausedRun | None


@dataclass(frozen=True)
class RunContext:
    """What stays the same for a whole run, so it isn't part of the state."""

    toolbox: Toolbox
    answer_schema: type[BaseModel]
    limits: AgentLimits
    observer: AgentObserver | None
    gate: ActionGate | None


class LangGraphRuntime:
    """An `AgentRuntime` built from LangGraph's `StateGraph`."""

    def __init__(self, client: LLMClient, *, max_tokens: int, temperature: float) -> None:
        self._client = client
        self._max_tokens = max_tokens
        self._temperature = temperature

        graph = StateGraph(AgentState, context_schema=RunContext)
        graph.add_node("ask_model", self._ask_model)
        graph.add_node("run_tools", self._run_tools)
        graph.add_conditional_edges(START, _first_node, ["ask_model", "run_tools"])
        graph.add_conditional_edges("ask_model", _after_model, ["run_tools", END])
        graph.add_conditional_edges("run_tools", _after_tools, ["ask_model", END])
        self._graph = graph.compile()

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
        """Run the agent for one player message. See `AgentRuntime.run`."""
        if not tools:
            return await reply_once(
                self._client,
                messages,
                answer_schema,
                fallback,
                max_tokens=self._max_tokens,
                temperature=self._temperature,
            )

        paused = resume.paused if resume else None
        spent_usd = 0.0
        if paused is not None:
            # What the run had already spent still counts towards the limit.
            spent_usd = sum(cost_of(step.response) for step in paused.steps)
            spent_usd += cost_of(paused.response)
        start = AgentState(
            conversation=list(paused.conversation if paused else messages),
            steps=list(paused.steps) if paused else [],
            spent_usd=spent_usd,
            response=paused.response if paused else None,
            answer=None,
            stop_reason=None,
            resume=resume,
            paused=None,
        )
        context = RunContext(
            make_toolbox(tools, answer_schema), answer_schema, limits, observer, gate
        )
        # LangGraph brings in LangSmith, which sends every conversation to its cloud if an
        # environment variable asks it to. This switches it off whatever the environment says.
        with tracing_context(enabled=False):
            end = await self._graph.ainvoke(
                start,
                # LangGraph's own limit counts node runs, not model calls: two per step, and
                # one more to notice our limit. Ours always stops first; this is a backstop.
                {"recursion_limit": 2 * limits.max_steps + 2},
                context=context,
            )
        stop_reason: StopReason = end["stop_reason"]
        answer = end["answer"]
        return AgentResult(
            answer if isinstance(answer, answer_schema) else fallback,
            tuple(end["steps"]),
            stop_reason,
            end["paused"],
        )

    async def _ask_model(self, state: AgentState, runtime: Runtime[RunContext]) -> dict[str, Any]:
        """Node: call the model, unless a limit says stop."""
        context = runtime.context
        stop = limit_reached(len(state["steps"]), state["spent_usd"], context.limits)
        if stop is not None:
            return {"stop_reason": stop}

        # "required": every reply must be a tool call. To talk, the agent calls answer.
        response = await self._client.complete(
            state["conversation"],
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            tools=context.toolbox.specs,
            tool_choice="required",
        )
        spent_usd = cost_of(response)
        if response.tool_calls:
            return {"response": response, "spent_usd": spent_usd}

        # The model ignored "required" and wrote text. Use it if it's a valid answer.
        answer = read_text_answer(response.text, context.answer_schema)
        return {
            "steps": [AgentStep(response)],
            "spent_usd": spent_usd,
            "answer": answer,
            "stop_reason": "fallback" if answer is None else "answered",
        }

    # LangGraph runs ordinary functions in another thread. Being async keeps the bank's tools
    # and the recorder on the one that called us.
    async def _run_tools(self, state: AgentState, runtime: Runtime[RunContext]) -> dict[str, Any]:
        """Node: run the tools the model asked for."""
        context = runtime.context
        response = state["response"]
        assert response is not None, "run_tools only follows a reply that asked for tools"
        outcome = await run_requested_tools(
            response,
            len(state["steps"]) + 1,
            context.toolbox,
            context.answer_schema,
            context.observer,
            context.gate,
            state["resume"],
        )
        if outcome.pause is not None:
            paused = PausedRun(
                tuple(state["conversation"]), tuple(state["steps"]), response, *outcome.pause
            )
            return {"paused": paused, "stop_reason": "paused", "resume": None}
        return {
            "resume": None,
            "steps": [outcome.step],
            "conversation": list(outcome.messages),
            "answer": outcome.answer,
            "stop_reason": None if outcome.answer is None else "answered",
        }


def _first_node(state: AgentState) -> str:
    """Edge: a resumed run already has a reply whose tools need running."""
    return "ask_model" if state["resume"] is None else "run_tools"


def _after_model(state: AgentState) -> str:
    """Edge: stop if the run has ended, otherwise run the tools."""
    return "run_tools" if state["stop_reason"] is None else END


def _after_tools(state: AgentState) -> str:
    """Edge: stop if the agent has answered, otherwise ask the model again."""
    return "ask_model" if state["stop_reason"] is None else END
