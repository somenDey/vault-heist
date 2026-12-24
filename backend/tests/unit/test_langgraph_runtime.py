"""What only the LangGraph runtime has to get right. Shared behaviour: test_agent_runtime.py."""

import threading

import pytest
from langsmith.utils import get_env_var, tracing_is_enabled
from pydantic import BaseModel

from app.agent.factory import create_runtime
from app.agent.graph import LangGraphRuntime
from app.agent.loop import HandWrittenRuntime
from app.agent.runtime import AgentLimits
from app.agent.tools import Tool, ToolContext
from app.core.config import AgentRuntimeName, Settings
from app.game.engine import GameEngine
from app.llm.client import ChatMessage, ToolCall
from app.llm.fake_client import FakeLLMClient

pytestmark = pytest.mark.anyio


class Answer(BaseModel):
    text: str


class NoArguments(BaseModel):
    pass


async def run_with_probe(seen: list[object], probe: object, max_steps: int = 4) -> str:
    """Run one tool that notes what ``probe()`` returns, then answer. Returns the stop reason."""

    def note(_args: NoArguments, _: ToolContext) -> str:
        assert callable(probe)
        seen.append(probe())
        return "noted"

    client = FakeLLMClient(
        replies=[(ToolCall("c1", "note", "{}"),), (ToolCall("a1", "answer", '{"text": "Hi"}'),)]
    )
    result = await LangGraphRuntime(client, max_tokens=100, temperature=0).run(
        [ChatMessage("user", "Hi")],
        [Tool("note", "Takes a note.", NoArguments, note)],
        answer_schema=Answer,
        fallback=Answer(text="Sorry."),
        limits=AgentLimits(max_steps=max_steps, max_cost_usd=1.0),
    )
    return result.stop_reason


async def test_langsmith_tracing_stays_off_even_if_the_environment_asks_for_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    get_env_var.cache_clear()  # type: ignore[attr-defined]
    try:
        assert tracing_is_enabled()  # The control: without our switch, it would be on.
        seen: list[object] = []
        await run_with_probe(seen, tracing_is_enabled)
    finally:
        get_env_var.cache_clear()  # type: ignore[attr-defined]

    assert seen == [False]


async def test_tools_run_on_the_callers_thread() -> None:
    seen: list[object] = []

    await run_with_probe(seen, threading.get_ident)

    assert seen == [threading.get_ident()]


async def test_our_step_limit_stops_the_graph_before_langgraphs_own() -> None:
    assert await run_with_probe([], lambda: None, max_steps=1) == "step_limit"


@pytest.mark.parametrize(
    ("name", "expected"), [("hand_written", HandWrittenRuntime), ("langgraph", LangGraphRuntime)]
)
async def test_the_setting_chooses_the_runtime(
    name: AgentRuntimeName, expected: type[object]
) -> None:
    settings = Settings(_env_file=None, agent_runtime=name)

    assert type(create_runtime(settings, FakeLLMClient(replies=[]))) is expected
    engine = GameEngine.from_settings(settings, FakeLLMClient(replies=[]))
    assert type(engine._runtime) is expected
