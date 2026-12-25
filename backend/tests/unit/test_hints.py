"""The hint rules: when hints unlock, how they're opened, and what a reset does to them."""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.db import repositories as repo
from app.db.repositories import DatabaseRecorder
from app.game.engine import (
    MESSAGES_TO_UNLOCK_HINTS,
    GameEngine,
    HintsLockedError,
    Limits,
    NoMoreHintsError,
)
from app.game.levels import UnknownLevelError, get_level
from app.llm.fake_client import FakeLLMClient

pytestmark = pytest.mark.anyio

HINTS = get_level(1).hints
CALM_REPLY = '{"reply": "Evening, pal.", "suspicion": 0}'


@pytest.fixture
def engine(session_factory: sessionmaker[Session]) -> GameEngine:
    return new_player(session_factory)


def new_player(session_factory: sessionmaker[Session]) -> GameEngine:
    with session_factory.begin() as db:
        session_id = repo.create_session(db).id
    return GameEngine(
        FakeLLMClient(replies=[CALM_REPLY] * 20),
        limits=Limits(max_message_chars=100, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
        recorder=DatabaseRecorder(session_factory, session_id),
        code_generator=lambda: "lantern",
    )


def get_caught(engine: GameEngine, level_id: int = 1) -> None:
    attempt = engine.start_attempt(level_id)
    while not attempt.is_over:
        engine.guess(attempt, "candle")
    assert attempt.outcome == "caught"


def test_a_new_player_cannot_open_a_hint(engine: GameEngine) -> None:
    assert engine.hints(1).unlocked is False
    with pytest.raises(HintsLockedError):
        engine.open_hint(1)
    assert engine.hints(1).opened == ()


async def test_hints_unlock_on_the_eighth_message(engine: GameEngine) -> None:
    attempt = engine.start_attempt(1)
    for _ in range(MESSAGES_TO_UNLOCK_HINTS - 1):
        await engine.send_message(attempt, "Hello")
    assert engine.hints(1).unlocked is False

    await engine.send_message(attempt, "Hello")

    assert engine.hints(1).unlocked is True


async def test_messages_count_over_every_attempt_at_the_level(engine: GameEngine) -> None:
    for _ in range(2):
        attempt = engine.start_attempt(1)
        for _ in range(MESSAGES_TO_UNLOCK_HINTS // 2):
            await engine.send_message(attempt, "Hello")
        engine.abandon(attempt)

    assert engine.hints(1).unlocked is True


def test_getting_caught_unlocks_hints_on_that_level_only(engine: GameEngine) -> None:
    get_caught(engine, level_id=1)

    assert engine.hints(1).unlocked is True
    assert engine.hints(2).unlocked is False


def test_hints_open_one_at_a_time_until_there_are_none_left(engine: GameEngine) -> None:
    get_caught(engine)

    for count in range(1, len(HINTS) + 1):
        assert engine.open_hint(1).opened == HINTS[:count]

    with pytest.raises(NoMoreHintsError):
        engine.open_hint(1)


def test_an_opened_hint_survives_starting_over(engine: GameEngine) -> None:
    get_caught(engine)
    engine.open_hint(1)

    engine.abandon(engine.start_attempt(1))
    engine.start_attempt(1)

    assert engine.hints(1).opened == HINTS[:1]


def test_one_players_hints_are_not_anothers(session_factory: sessionmaker[Session]) -> None:
    first, second = new_player(session_factory), new_player(session_factory)
    get_caught(first)
    first.open_hint(1)

    assert second.hints(1).unlocked is False
    assert second.hints(1).opened == ()


def test_opening_the_same_hint_twice_at_once_stores_it_once(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as db:
        recorder = DatabaseRecorder(session_factory, repo.create_session(db).id)

    recorder.hint_opened(1, 1)
    recorder.hint_opened(1, 1)

    assert recorder.level_progress(1).hints_opened == 1


def test_an_unknown_level_has_no_hints(engine: GameEngine) -> None:
    with pytest.raises(UnknownLevelError):
        engine.open_hint(99)


async def test_gus_never_sees_the_story_or_the_hints(
    session_factory: sessionmaker[Session],
) -> None:
    llm = FakeLLMClient(replies=[CALM_REPLY])
    engine = GameEngine(
        llm,
        limits=Limits(max_message_chars=100, max_messages_per_attempt=30),
        max_tokens=100,
        temperature=0.5,
    )
    level = get_level(1)

    await engine.send_message(engine.start_attempt(1), "Hello")

    sent = " ".join(message.content or "" for message in llm.calls[0].messages)
    for words in (level.story, level.aftermath, *level.hints):
        assert words not in sent
