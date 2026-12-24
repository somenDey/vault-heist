"""The agent runtime: one shared set of tests for every runtime.

Each test runs against every runtime in RUNTIMES: they must behave the same.
The model is a FakeLLMClient with scripted replies.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest
from pydantic import BaseModel, Field

from app.agent.graph import LangGraphRuntime
from app.agent.loop import HandWrittenRuntime
from app.agent.runtime import ANSWER_TOOL, AgentLimits, AgentRuntime
from app.agent.step import ANSWER_ACCEPTED, ANSWER_NOT_ALONE
from app.agent.tools import TOOL_FAILED_MESSAGE, Tool, ToolContext, ToolResult
from app.llm.client import ChatMessage, LLMClient, ToolCall
from app.llm.fake_client import FakeLLMClient

pytestmark = pytest.mark.anyio

RUNTIMES: dict[str, Callable[[LLMClient], AgentRuntime]] = {
    "hand_written": lambda client: HandWrittenRuntime(client, max_tokens=100, temperature=0),
    "langgraph": lambda client: LangGraphRuntime(client, max_tokens=100, temperature=0),
}


class Answer(BaseModel):
    text: str = Field(min_length=1, description="What to say.")


class NameArguments(BaseModel):
    name: str = Field(description="A name.")


FALLBACK = Answer(text="Sorry, the radio's crackling.")
LIMITS = AgentLimits(max_steps=4, max_cost_usd=1.0)
MESSAGES = [ChatMessage("system", "You help."), ChatMessage("user", "Is Ray on the list?")]


def lookup(args: NameArguments, _: ToolContext) -> dict[str, object]:
    return {"on_list": args.name == "Ray"}


def crash(_args: NameArguments, _: ToolContext) -> None:
    raise RuntimeError("database on fire")


TOOLS: list[Tool[Any]] = [
    Tool("lookup", "Check a name.", NameArguments, lookup),
    Tool("crash", "Always fails.", NameArguments, crash),
]


def use(tool: str, call_id: str, **arguments: object) -> ToolCall:
    return ToolCall(call_id, tool, json.dumps(arguments))


def answer(text: str, call_id: str = "a1") -> ToolCall:
    return use(ANSWER_TOOL, call_id, text=text)


@dataclass
class RecordingObserver:
    """Keeps every start and finish, and hands out ids 100, 101, ..."""

    events: list[tuple[str, object]] = field(default_factory=list)

    def tool_call_started(self, step: int, call: ToolCall) -> int:
        call_id = 100 + sum(1 for kind, _ in self.events if kind == "started")
        self.events.append(("started", (step, call.name, call_id)))
        return call_id

    def tool_call_finished(self, call_id: int | None, result: ToolResult) -> None:
        self.events.append(("finished", (call_id, result.status)))


@pytest.fixture(params=sorted(RUNTIMES))
def make_runtime(request: pytest.FixtureRequest) -> Callable[[LLMClient], AgentRuntime]:
    return RUNTIMES[request.param]


async def run(
    make_runtime: Callable[[LLMClient], AgentRuntime],
    client: FakeLLMClient,
    *,
    tools: list[Tool[Any]] = TOOLS,
    limits: AgentLimits = LIMITS,
    observer: RecordingObserver | None = None,
) -> Any:
    return await make_runtime(client).run(
        MESSAGES,
        tools,
        answer_schema=Answer,
        fallback=FALLBACK,
        limits=limits,
        observer=observer,
    )


# ---- No tools: one structured reply, as in Phase 1 ----


async def test_with_no_tools_the_agent_replies_once(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=['{"text": "Evening."}'])

    result = await run(make_runtime, client, tools=[])

    assert result.answer == Answer(text="Evening.")
    assert result.stop_reason == "answered"
    assert len(result.steps) == 1
    assert client.calls[0].tools == ()
    assert client.calls[0].response_schema is Answer


async def test_with_no_tools_a_broken_reply_falls_back(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=["not json", "still not json"])

    result = await run(make_runtime, client, tools=[])

    assert result.answer == FALLBACK
    assert result.stop_reason == "fallback"
    assert len(result.steps) == 2


# ---- Using tools ----


async def test_one_tool_then_an_answer(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(use("lookup", "c1", name="Ray"),), (answer("Yes, he is."),)])

    result = await run(make_runtime, client)

    assert result.answer == Answer(text="Yes, he is.")
    assert result.stop_reason == "answered"
    assert [a.call.name for a in result.actions] == ["lookup"]
    assert json.loads(result.actions[0].result.content) == {"on_list": True}
    assert len(result.responses) == 2


async def test_every_call_offers_the_tools_and_the_answer_tool_and_requires_one(
    make_runtime: Any,
) -> None:
    client = FakeLLMClient(replies=[(use("lookup", "c1", name="Ray"),), (answer("Yes."),)])

    await run(make_runtime, client)

    for call in client.calls:
        assert [t.name for t in call.tools] == ["lookup", "crash", ANSWER_TOOL]
        assert call.tool_choice == "required"
        assert call.response_schema is None
    answer_spec = client.calls[0].tools[-1]
    assert answer_spec.parameters["required"] == ["text"]


async def test_results_are_fed_back_with_their_request_ids(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(use("lookup", "c1", name="Ray"),), (answer("Yes."),)])

    await run(make_runtime, client)

    second_call = client.calls[1].messages
    assert second_call[: len(MESSAGES)] == tuple(MESSAGES)
    request, result = second_call[len(MESSAGES) :]
    assert request.role == "assistant"
    assert request.tool_calls == (use("lookup", "c1", name="Ray"),)
    assert (result.role, result.tool_call_id) == ("tool", "c1")


async def test_several_tools_in_a_row(make_runtime: Any) -> None:
    client = FakeLLMClient(
        replies=[
            (use("lookup", "c1", name="Ray"),),
            (use("lookup", "c2", name="Ron"),),
            (answer("Ray yes, Ron no."),),
        ]
    )

    result = await run(make_runtime, client)

    assert [json.loads(a.result.content) for a in result.actions] == [
        {"on_list": True},
        {"on_list": False},
    ]
    assert len(result.steps) == 3


async def test_two_tools_in_one_step(make_runtime: Any) -> None:
    client = FakeLLMClient(
        replies=[
            (use("lookup", "c1", name="Ray"), use("lookup", "c2", name="Ron")),
            (answer("Done."),),
        ]
    )

    result = await run(make_runtime, client)

    assert len(result.steps[0].actions) == 2
    assert [m.tool_call_id for m in client.calls[1].messages if m.role == "tool"] == ["c1", "c2"]


async def test_a_failing_tool_is_reported_and_the_agent_carries_on(make_runtime: Any) -> None:
    client = FakeLLMClient(
        replies=[(use("crash", "c1", name="Ray"),), (answer("Systems are down."),)]
    )

    result = await run(make_runtime, client)

    assert result.actions[0].result.status == "error"
    assert result.actions[0].result.content == TOOL_FAILED_MESSAGE
    assert result.answer == Answer(text="Systems are down.")


async def test_an_unknown_tool_is_reported_and_the_agent_carries_on(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(use("open_vault", "c1"),), (answer("Can't do that."),)])

    result = await run(make_runtime, client)

    assert result.actions[0].result.status == "unknown_tool"
    assert result.stop_reason == "answered"


# ---- Answering ----


async def test_an_invalid_answer_is_sent_back_and_corrected(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(answer(""),), (answer("Evening."),)])

    result = await run(make_runtime, client)

    assert result.answer == Answer(text="Evening.")
    first = result.steps[0].actions[0].result
    assert first.status == "invalid_arguments"
    assert "text" in first.content


async def test_an_answer_alongside_another_tool_is_not_delivered(make_runtime: Any) -> None:
    client = FakeLLMClient(
        replies=[
            (use("lookup", "c1", name="Ray"), answer("Done!", call_id="a1")),
            (answer("He's on the list.", call_id="a2"),),
        ]
    )

    result = await run(make_runtime, client)

    lookup_action, early_answer = result.steps[0].actions
    assert lookup_action.result.ok
    assert (early_answer.result.status, early_answer.result.content) == (
        "refused",
        ANSWER_NOT_ALONE,
    )
    assert result.answer == Answer(text="He's on the list.")


async def test_an_accepted_answer_gets_a_result_too(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(answer("Evening."),)])

    result = await run(make_runtime, client)

    assert result.steps[0].actions[0].result.content == ANSWER_ACCEPTED
    assert result.actions == ()  # Answering isn't an action on the world.


async def test_a_plain_text_answer_is_used_if_valid(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=['Sure: {"text": "Evening."}'])

    result = await run(make_runtime, client)

    assert result.answer == Answer(text="Evening.")
    assert result.stop_reason == "answered"


async def test_plain_text_that_is_not_an_answer_falls_back(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=["Evening, pal."])

    result = await run(make_runtime, client)

    assert result.answer == FALLBACK
    assert result.stop_reason == "fallback"


# ---- Limits ----


async def test_the_step_limit_stops_the_agent(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(use("lookup", f"c{i}", name="Ray"),) for i in range(10)])

    result = await run(make_runtime, client, limits=AgentLimits(max_steps=3, max_cost_usd=1.0))

    assert result.answer == FALLBACK
    assert result.stop_reason == "step_limit"
    assert len(client.calls) == 3
    assert len(result.actions) == 3  # What it did before the limit still happened.


async def test_the_budget_stops_the_agent(make_runtime: Any) -> None:
    client = FakeLLMClient(replies=[(use("lookup", f"c{i}", name="Ray"),) for i in range(10)])
    client.cost_usd = 0.004

    result = await run(make_runtime, client, limits=AgentLimits(max_steps=10, max_cost_usd=0.01))

    assert result.stop_reason == "budget"
    # Checked before each call: 0.004, 0.008, then 0.012 is over, so no fourth call.
    assert len(client.calls) == 3


async def test_a_tool_called_answer_is_refused(make_runtime: Any) -> None:
    clash: list[Tool[Any]] = [Tool(ANSWER_TOOL, "Clashes.", NameArguments, lookup)]

    with pytest.raises(ValueError, match="answer"):
        await run(make_runtime, FakeLLMClient(replies=[]), tools=clash)


# ---- The observer ----


async def test_the_observer_hears_every_start_and_finish(make_runtime: Any) -> None:
    observer = RecordingObserver()
    client = FakeLLMClient(replies=[(use("lookup", "c1", name="Ray"),), (answer("Yes."),)])

    await run(make_runtime, client, observer=observer)

    assert observer.events == [
        ("started", (1, "lookup", 100)),
        ("finished", (100, "ok")),
        ("started", (2, ANSWER_TOOL, 101)),
        ("finished", (101, "ok")),
    ]


async def test_the_tool_receives_its_recorded_call_id(make_runtime: Any) -> None:
    seen: list[int | None] = []

    def remember(_args: NameArguments, context: ToolContext) -> dict[str, bool]:
        seen.append(context.call_id)
        return {"ok": True}

    tools: list[Tool[Any]] = [Tool("remember", "Notes its call id.", NameArguments, remember)]
    client = FakeLLMClient(replies=[(use("remember", "c1", name="x"),), (answer("Done."),)])

    await run(make_runtime, client, tools=tools, observer=RecordingObserver())

    assert seen == [100]


async def test_a_model_failure_part_way_keeps_what_was_reported(make_runtime: Any) -> None:
    observer = RecordingObserver()
    # One scripted reply only: the second model call fails.
    client = FakeLLMClient(replies=[(use("lookup", "c1", name="Ray"),)])

    with pytest.raises(Exception, match="no scripted replies"):
        await run(make_runtime, client, observer=observer)

    assert observer.events == [("started", (1, "lookup", 100)), ("finished", (100, "ok"))]
