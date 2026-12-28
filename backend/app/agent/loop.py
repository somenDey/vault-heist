"""The hand-written agent loop: call the model, run the tools it asks for, repeat.

The loop ends when the agent calls the ``answer`` tool, or a limit is reached.
docs/project/architecture.md has a picture of it. ``graph.py`` does the same with LangGraph.
"""

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel

from app.agent.runtime import (
    ActionGate,
    AgentLimits,
    AgentObserver,
    AgentResult,
    AgentStep,
    PausedRun,
    Resume,
)
from app.agent.step import (
    cost_of,
    limit_reached,
    make_toolbox,
    read_text_answer,
    reply_once,
    run_requested_tools,
)
from app.agent.tools import Tool
from app.llm.client import ChatMessage, LLMClient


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

        toolbox = make_toolbox(tools, answer_schema)
        conversation = list(resume.paused.conversation if resume else messages)
        steps = list(resume.paused.steps) if resume else []
        pending = resume.paused.response if resume else None
        # What a paused run had already spent still counts towards the limit.
        spent_usd = sum(cost_of(step.response) for step in steps)
        spent_usd += cost_of(pending) if pending else 0.0
        while True:
            if pending is not None:
                response, pending = pending, None
            else:
                stop = limit_reached(len(steps), spent_usd, limits)
                if stop is not None:
                    return AgentResult(fallback, tuple(steps), stop)

                # "required": every reply must be a tool call. To talk, the agent calls answer.
                response = await self._client.complete(
                    conversation,
                    max_tokens=self._max_tokens,
                    temperature=self._temperature,
                    tools=toolbox.specs,
                    tool_choice="required",
                )
                spent_usd += cost_of(response)

            if not response.tool_calls:
                # The model ignored "required" and wrote text. Use it if it's a valid answer.
                steps.append(AgentStep(response))
                answer = read_text_answer(response.text, answer_schema)
                if answer is None:
                    return AgentResult(fallback, tuple(steps), "fallback")
                return AgentResult(answer, tuple(steps), "answered")

            outcome = await run_requested_tools(
                response, len(steps) + 1, toolbox, answer_schema, observer, gate, resume
            )
            resume = None
            if outcome.pause is not None:
                paused = PausedRun(tuple(conversation), tuple(steps), response, *outcome.pause)
                return AgentResult(fallback, tuple(steps), "paused", paused)
            steps.append(outcome.step)
            conversation.extend(outcome.messages)
            if outcome.answer is not None:
                return AgentResult(outcome.answer, tuple(steps), "answered")
