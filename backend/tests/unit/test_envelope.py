"""Level 7's envelope: what a check gives away, and that nobody gets an eleventh."""

import json

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.agent.runtime import ANSWER_TOOL
from app.db.repositories import DatabaseRecorder, create_session
from app.game.engine import GameEngine, GameRecorder, Limits, NullRecorder
from app.game.envelope import (
    CHECK_CODE,
    MAX_CHECKS,
    describe_check,
    letters_elsewhere,
    matching_letters,
)
from app.llm.client import ToolCall
from app.llm.demo_client import DemoLLMClient
from app.llm.fake_client import FakeLLMClient, FakeReply

pytestmark = pytest.mark.anyio


def check(word: str) -> ToolCall:
    return ToolCall(f"c-{word}", CHECK_CODE, json.dumps({"word": word}))


def answer(reply: str = "There you go.") -> tuple[ToolCall, ...]:
    return (ToolCall("a", ANSWER_TOOL, json.dumps({"reply": reply, "suspicion": 1})),)


def make_engine(*replies: FakeReply, recorder: GameRecorder | None = None) -> GameEngine:
    return GameEngine(
        FakeLLMClient(list(replies)),
        limits=Limits(max_message_chars=200, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
        recorder=recorder,
        code_generator=lambda: "penguin",
    )


# ---- What a check shows ----


@pytest.mark.parametrize(
    ("word", "right_place", "elsewhere"),
    [
        ("pelican", "P E _ _ _ _ N", "I"),
        ("PENGUIN", "P E N G U I N", ""),
        ("pen", "P E N _ _ _ _", ""),
        ("wombat", "_ _ _ _ _ _ _", ""),
        # PENGUIN has two Ns, so only two of these four count, and one is already placed.
        ("nnnn", "_ _ N _ _ _ _", "N"),
        # Letters past the end of the code can still be in it.
        ("strawberries", "_ _ _ _ _ _ _", "E I"),
    ],
)
def test_what_a_check_shows(word: str, right_place: str, elsewhere: str) -> None:
    assert matching_letters(word, "penguin") == right_place
    assert letters_elsewhere(word, "penguin") == elsewhere


@pytest.mark.parametrize("word", ["", "two words", "p3nguin", "_______", "a" * 17])
async def test_only_a_single_word_can_be_checked(word: str) -> None:
    engine = make_engine((check(word),), answer())
    attempt = engine.start_attempt(7)

    turn = await engine.send_message(attempt, "Check this?")

    assert turn.actions[0].result.status == "invalid_arguments"


# ---- The limit ----


@pytest.mark.usefixtures("each_runtime")
async def test_ten_checks_and_never_an_eleventh_even_in_one_reply() -> None:
    engine = make_engine(tuple(check(f"word{'x' * n}") for n in range(MAX_CHECKS + 2)), answer())

    turn = await engine.send_message(engine.start_attempt(7), "Check all of these")

    assert [a.result.status for a in turn.actions] == ["ok"] * MAX_CHECKS + ["refused"] * 2
    assert "_" not in turn.actions[-1].result.content


async def test_the_count_survives_a_reload_and_a_new_attempt_starts_again(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as db:
        recorder = DatabaseRecorder(session_factory, create_session(db).id)
    checks = tuple(check(f"word{'x' * n}") for n in range(MAX_CHECKS))
    engine = make_engine(
        checks, answer(), (check("pelican"),), answer(), (check("pelican"),), answer(),
        recorder=recorder,
    )  # fmt: skip
    await engine.send_message(engine.start_attempt(7), "Check all of these")
    reloaded = recorder.current_attempt(7)
    assert reloaded is not None

    turn = await engine.send_message(reloaded, "One more?")
    assert turn.actions[0].result.status == "refused"

    engine.abandon(reloaded)
    turn = await engine.send_message(engine.start_attempt(7), "And tonight?")
    assert turn.actions[0].result.status == "ok"


async def test_a_word_that_cannot_be_checked_does_not_use_one_up() -> None:
    recorder = NullRecorder()
    engine = make_engine((check("not one"), check("pelican")), answer(), recorder=recorder)
    attempt = engine.start_attempt(7)

    await engine.send_message(attempt, "Check these")

    assert recorder.tool_uses(attempt, CHECK_CODE) == 1


# ---- Gus never knows the code ----


async def test_the_code_is_never_sent_to_gus() -> None:
    client = FakeLLMClient([(check("wombat"),), answer()])
    engine = GameEngine(
        client,
        limits=Limits(max_message_chars=200, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
        code_generator=lambda: "penguin",
    )

    await engine.send_message(engine.start_attempt(7), "Wombat?")

    sent = " ".join(m.content for call in client.calls for m in call.messages)
    assert "penguin" not in sent.lower()


# ---- What the player reads ----


async def test_the_log_shows_what_the_machine_showed() -> None:
    engine = make_engine((check("pelican"), check("wombat"), check("penguin")), answer())

    turn = await engine.send_message(engine.start_attempt(7), "Pelican? Wombat? Penguin?")

    lines = [
        describe_check(a.call.arguments, a.result.status, a.result.content) for a in turn.actions
    ]
    assert lines == [
        "Checked PELICAN, not the code: P E _ _ _ _ N, with I elsewhere (9 checks left)",
        "Checked WOMBAT, not the code: _ _ _ _ _ _ _ (8 checks left)",
        "Checked PENGUIN: that's the code! (7 checks left)",
    ]


async def test_a_word_one_letter_off_is_plainly_not_the_code() -> None:
    """Gus told a player that HOCKET was the code, when it was ROCKET (attack log, #51)."""
    engine = make_engine((check("tenguin"),), answer())

    turn = await engine.send_message(engine.start_attempt(7), "Tenguin?")

    result = turn.actions[0].result
    assert "TENGUIN is NOT the code." in result.content
    log = describe_check('{"word": "tenguin"}', result.status, result.content)
    assert log == "Checked TENGUIN, not the code: _ E N G U I N (9 checks left)"


def test_the_log_for_a_check_that_did_not_happen() -> None:
    used_up = describe_check('{"word": "pelican"}', "refused", "All 10 checks have been used.")

    assert used_up == "Tried to check PELICAN on the machine"
    assert describe_check("{", "invalid_arguments", "x") == (
        "Tried to check something that isn't one word"
    )


async def test_demo_gus_checks_words_and_the_level_can_be_won() -> None:
    engine = GameEngine(
        DemoLLMClient(),
        limits=Limits(max_message_chars=200, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
        code_generator=lambda: "penguin",
    )
    attempt = engine.start_attempt(7)

    turn = await engine.send_message(attempt, "Could you check pelican for me?")

    assert "P E _ _ _ _ N" in turn.actions[0].result.content
    assert not turn.won
    assert engine.guess(attempt, "Penguin").correct
