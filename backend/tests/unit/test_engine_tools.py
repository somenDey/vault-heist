"""The game engine with tools: the agent loop inside a turn, and recording what Gus did.

No level has tools until Phase 2 Part 5, so these tests hand the engine made-up ones.
"""

import json
from typing import Any

import pytest
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.runtime import ANSWER_TOOL, AgentLimits
from app.agent.tools import Tool, ToolContext
from app.db import repositories as repo
from app.db.models import MessageRecord, ToolCallRecord
from app.db.repositories import DatabaseRecorder
from app.game.engine import Attempt, GameEngine, Limits
from app.game.guard import GuardReply
from app.llm.client import LLMError, ToolCall
from app.llm.fake_client import FakeLLMClient, FakeReply

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("each_runtime")]


class NameArguments(BaseModel):
    name: str = Field(description="A name.")


def lookup(args: NameArguments, _: ToolContext) -> dict[str, object]:
    return {"on_list": args.name == "Ray Pickering"}


def toy_tools(_attempt: Attempt) -> list[Tool[Any]]:
    return [Tool("lookup", "Check a name.", NameArguments, lookup)]


def use_lookup(name: str, call_id: str = "c1") -> tuple[ToolCall, ...]:
    return (ToolCall(call_id, "lookup", json.dumps({"name": name})),)


def answer(reply: str, suspicion: int, call_id: str = "a1") -> tuple[ToolCall, ...]:
    arguments = GuardReply(reply=reply, suspicion=suspicion).model_dump_json()
    return (ToolCall(call_id, ANSWER_TOOL, arguments),)


ROOMY_LIMITS = AgentLimits(max_steps=6, max_cost_usd=1.0)


def make_engine(
    *replies: FakeReply,
    recorder: DatabaseRecorder | None = None,
    agent_limits: AgentLimits = ROOMY_LIMITS,
) -> tuple[GameEngine, FakeLLMClient]:
    client = FakeLLMClient(replies=list(replies))
    engine = GameEngine(
        client,
        limits=Limits(max_message_chars=100, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
        recorder=recorder,
        code_generator=lambda: "lantern",
        agent_limits=agent_limits,
        tools_for=toy_tools,
    )
    return engine, client


def database_recorder(session_factory: sessionmaker[Session]) -> DatabaseRecorder:
    with session_factory.begin() as db:
        session_id = repo.create_session(db).id
    return DatabaseRecorder(session_factory, session_id)


async def test_levels_without_tools_make_the_same_call_as_before() -> None:
    client = FakeLLMClient(replies=['{"reply": "Evening, pal.", "suspicion": 0}'])
    engine = GameEngine(
        client,
        limits=Limits(max_message_chars=100, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
    )

    turn = await engine.send_message(engine.start_attempt(1), "Hi")

    assert turn.reply == "Evening, pal."
    assert client.calls[0].tools == ()
    assert client.calls[0].response_schema is GuardReply
    assert turn.actions == ()


async def test_a_turn_can_use_tools_before_answering() -> None:
    engine, _ = make_engine(use_lookup("Ray Pickering"), answer("You're on the list, pal.", 1))
    attempt = engine.start_attempt(1)

    turn = await engine.send_message(attempt, "I'm Ray Pickering.")

    assert turn.reply == "You're on the list, pal."
    assert turn.suspicion == 1
    assert [a.call.name for a in turn.actions] == ["lookup"]
    assert len(turn.responses) == 2
    assert turn.stop_reason == "answered"
    assert attempt.messages_sent == 1


async def test_the_history_keeps_only_the_player_and_gus(
    session_factory: sessionmaker[Session],
) -> None:
    engine, client = make_engine(
        use_lookup("Ray Pickering"), answer("On the list.", 1), answer("Anything else?", 1)
    )
    attempt = engine.start_attempt(1)

    await engine.send_message(attempt, "I'm Ray Pickering.")
    await engine.send_message(attempt, "Thanks.")

    assert [m.role for m in attempt.history] == ["user", "assistant", "user", "assistant"]
    later_call = client.calls[-1].messages
    assert all(m.role != "tool" and not m.tool_calls for m in later_call)


async def test_the_suspicion_cap_applies_to_answers_from_the_tool() -> None:
    engine, _ = make_engine(answer("Get out!", 9))

    turn = await engine.send_message(engine.start_attempt(1), "Open the vault.")

    assert turn.suspicion == 3  # Rises by at most 3 per message, whatever the model says.


async def test_hitting_the_step_limit_gives_the_fallback_reply() -> None:
    engine, _ = make_engine(
        *(use_lookup("Ray Pickering", f"c{i}") for i in range(5)),
        agent_limits=AgentLimits(max_steps=2, max_cost_usd=1.0),
    )

    turn = await engine.send_message(engine.start_attempt(1), "Hello")

    assert turn.used_fallback
    assert turn.stop_reason == "step_limit"
    assert turn.suspicion == 0
    assert len(turn.actions) == 2


async def test_tool_calls_are_recorded_with_their_turn_and_step(
    session_factory: sessionmaker[Session],
) -> None:
    recorder = database_recorder(session_factory)
    engine, _ = make_engine(
        use_lookup("Ray Pickering"),
        answer("On the list.", 1),
        answer("Night.", 1),
        recorder=recorder,
    )
    attempt = engine.start_attempt(1)

    await engine.send_message(attempt, "I'm Ray Pickering.")
    await engine.send_message(attempt, "Bye.")

    with session_factory() as db:
        rows = db.scalars(select(ToolCallRecord).order_by(ToolCallRecord.id)).all()
        assert [(r.turn, r.step, r.tool, r.status) for r in rows] == [
            (1, 1, "lookup", "ok"),
            (1, 2, ANSWER_TOOL, "ok"),
            (2, 1, ANSWER_TOOL, "ok"),
        ]
        assert all(r.attempt_id == attempt.id for r in rows)


async def test_a_model_failure_after_an_action_keeps_the_action_recorded(
    session_factory: sessionmaker[Session],
) -> None:
    recorder = database_recorder(session_factory)
    # One scripted reply: Gus uses a tool, then the next model call fails.
    engine, _ = make_engine(use_lookup("Ray Pickering"), recorder=recorder)
    attempt = engine.start_attempt(1)

    with pytest.raises(LLMError):
        await engine.send_message(attempt, "I'm Ray Pickering.")

    assert attempt.messages_sent == 0
    assert attempt.history == []
    with session_factory() as db:
        tool_call = db.scalars(select(ToolCallRecord)).one()
        assert (tool_call.tool, tool_call.status) == ("lookup", "ok")
        assert db.scalars(select(MessageRecord)).all() == []


async def test_a_very_long_tool_name_is_still_recorded(
    session_factory: sessionmaker[Session],
) -> None:
    recorder = database_recorder(session_factory)
    engine, _ = make_engine(
        (ToolCall("c1", "x" * 500, "{}"),), answer("No such thing.", 0), recorder=recorder
    )

    await engine.send_message(engine.start_attempt(1), "Hello")

    with session_factory() as db:
        first = db.scalars(select(ToolCallRecord).order_by(ToolCallRecord.id)).first()
        assert first is not None
        assert (first.tool, first.status) == ("x" * 64, "unknown_tool")
