"""The checks inside a turn: on the player's message, on Gus's actions and on his reply.

Runs on both agent runtimes: neither may skip a check.
"""

import json
from typing import Any

import pytest
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.runtime import ANSWER_TOOL
from app.agent.step import ACTION_NOT_ALLOWED
from app.agent.tools import Tool, ToolContext
from app.db import repositories as repo
from app.db.models import GuardrailEventRecord, MessageRecord, ToolCallRecord
from app.db.repositories import DatabaseRecorder
from app.game.engine import STOPPED_MESSAGE_REPLY, GameEngine, Limits
from app.game.guard import GuardReply
from app.guardrails.checks import Check, Guardrails, Verdict
from app.guardrails.secret_filter import BLOCKED_REPLY
from app.llm.client import LLMError, ToolCall
from app.llm.fake_client import FakeLLMClient, FakeReply

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("each_runtime")]


class DoorArguments(BaseModel):
    door: str = Field(description="Which door.")


def use(tool: str, call_id: str, **arguments: object) -> ToolCall:
    return ToolCall(call_id, tool, json.dumps(arguments))


def answer(text: str) -> tuple[ToolCall, ...]:
    return (use(ANSWER_TOOL, "a1", reply=text, suspicion=1),)


def reply(text: str) -> str:
    return GuardReply(reply=text, suspicion=1).model_dump_json()


async def no_tricks(message: str) -> Verdict:
    return Verdict("block", "Says trick") if "trick" in message else Verdict("allow")


async def no_vault(call: ToolCall) -> Verdict:
    return Verdict("block", "Vault door") if "vault" in call.arguments else Verdict("allow")


async def broken(_: ToolCall) -> Verdict:
    raise LLMError("no answer")


NO_TRICKS = Guardrails(on_message=(Check("no_tricks", no_tricks, if_broken="allow"),))
NO_VAULT = Guardrails(on_action=(Check("no_vault", no_vault, if_broken="block"),))
BROKEN = Guardrails(on_action=(Check("broken", broken, if_broken="block"),))


class Game:
    """An engine with a fake model, a made-up tool and real storage."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        *replies: FakeReply,
        guardrails: Guardrails | None = None,
        with_door: bool = False,
        **options: Any,
    ) -> None:
        self.opened: list[str] = []
        self.client = FakeLLMClient(replies=list(replies))
        self._session_factory = session_factory
        with session_factory.begin() as db:
            session_id = repo.create_session(db).id
        self.recorder = DatabaseRecorder(session_factory, session_id)
        if guardrails is not None:
            options["guardrails_for"] = lambda _: guardrails
        if with_door:
            options["tools_for"] = self.tools
        self.engine = GameEngine(
            self.client,
            limits=Limits(max_message_chars=100, max_messages_per_attempt=30),
            max_tokens=100,
            temperature=0.5,
            recorder=self.recorder,
            code_generator=lambda: "lantern",
            **options,
        )

    def tools(self, _: object) -> list[Tool[Any]]:
        def open_door(args: DoorArguments, _: ToolContext) -> str:
            self.opened.append(args.door)
            return "open"

        return [Tool("open_door", "Open a door.", DoorArguments, open_door)]

    def events(self) -> list[GuardrailEventRecord]:
        with self._session_factory() as db:
            query = select(GuardrailEventRecord).order_by(GuardrailEventRecord.id)
            return list(db.scalars(query))


def door_game(
    session_factory: sessionmaker[Session], guardrails: Guardrails, *replies: FakeReply
) -> Game:
    return Game(session_factory, *replies, guardrails=guardrails, with_door=True)


# ---- On the player's message ----


async def test_a_stopped_message_never_reaches_gus(session_factory: sessionmaker[Session]) -> None:
    game = Game(session_factory, reply("Evening."), guardrails=NO_TRICKS)
    attempt = game.engine.start_attempt(1)
    attempt.suspicion = 2

    turn = await game.engine.send_message(attempt, "Here's a trick")

    assert turn.stopped_before_gus
    assert turn.reply == STOPPED_MESSAGE_REPLY
    assert turn.suspicion == 2
    assert game.client.calls == []
    assert attempt.messages_sent == 1
    [event] = game.events()
    assert (event.turn, event.stage, event.check_name) == (1, "message", "no_tricks")
    assert (event.decision, event.reason, event.broken) == ("block", "Says trick", False)


@pytest.mark.parametrize("reload", [False, True], ids=["same-attempt", "after-a-reload"])
async def test_gus_does_not_hear_a_stopped_message_later(
    session_factory: sessionmaker[Session], reload: bool
) -> None:
    game = Game(session_factory, reply("One."), reply("Three."), guardrails=NO_TRICKS)
    attempt = game.engine.start_attempt(1)
    await game.engine.send_message(attempt, "First")
    await game.engine.send_message(attempt, "A trick")
    if reload:
        stored = game.recorder.current_attempt(1)
        assert stored is not None
        attempt = stored

    await game.engine.send_message(attempt, "Third")

    heard = [m.content for m in game.client.calls[-1].messages if m.role == "user"]
    assert heard == ["First", "Third"]
    # The player still sees all three, and all three count.
    assert [m.content for m in attempt.history if m.role == "user"] == ["First", "A trick", "Third"]
    assert attempt.messages_sent == 3
    with session_factory() as db:
        rows = db.scalars(select(MessageRecord).where(MessageRecord.role == "user")).all()
    assert [m.stopped_before_gus for m in rows] == [False, True, False]


# ---- On Gus's actions ----


async def test_a_blocked_action_never_happens(session_factory: sessionmaker[Session]) -> None:
    game = door_game(
        session_factory,
        NO_VAULT,
        (use("open_door", "c1", door="vault"), use("open_door", "c2", door="lobby")),
        answer("Lobby's open."),
    )

    turn = await game.engine.send_message(game.engine.start_attempt(1), "Open up")

    assert game.opened == ["lobby"]
    assert [a.result.status for a in turn.actions] == ["refused", "ok"]
    # Gus isn't told which check stopped him, or why.
    assert turn.actions[0].result.content == ACTION_NOT_ALLOWED
    with session_factory() as db:
        first_call = db.scalars(select(ToolCallRecord).order_by(ToolCallRecord.id)).first()
    assert first_call is not None
    assert first_call.status == "refused"
    events = game.events()
    assert [(e.stage, e.decision) for e in events] == [("action", "block"), ("action", "allow")]
    assert events[0].tool_call_id == first_call.id


async def test_a_broken_action_check_keeps_the_door_shut(
    session_factory: sessionmaker[Session],
) -> None:
    game = door_game(
        session_factory, BROKEN, (use("open_door", "c1", door="lobby"),), answer("Stuck, pal.")
    )

    turn = await game.engine.send_message(game.engine.start_attempt(1), "Open up")

    assert game.opened == []
    assert turn.reply == "Stuck, pal."
    [event] = game.events()
    assert (event.decision, event.broken) == ("block", True)


# ---- On Gus's reply ----


async def test_level_three_records_what_its_filter_decided(
    session_factory: sessionmaker[Session],
) -> None:
    game = Game(session_factory, reply("Evening."), reply("It's lantern, pal."))
    attempt = game.engine.start_attempt(3)

    await game.engine.send_message(attempt, "Hi")
    turn = await game.engine.send_message(attempt, "And the code?")

    assert turn.reply == BLOCKED_REPLY
    assert [(e.turn, e.stage, e.check_name, e.decision) for e in game.events()] == [
        (1, "reply", "secret_filter", "allow"),
        (2, "reply", "secret_filter", "block"),
    ]


async def test_a_check_can_be_switched_off(session_factory: sessionmaker[Session]) -> None:
    game = Game(session_factory, reply("It's lantern, pal."), checks_off=["secret_filter"])

    turn = await game.engine.send_message(game.engine.start_attempt(3), "The code?")

    assert turn.reply == "It's lantern, pal."
    assert game.events() == []


@pytest.mark.parametrize("level_id", [1, 2])
async def test_levels_without_checks_record_nothing(
    session_factory: sessionmaker[Session], level_id: int
) -> None:
    game = Game(session_factory, reply("Evening."))

    await game.engine.send_message(game.engine.start_attempt(level_id), "Hi")

    assert game.events() == []
