"""The game, played over HTTP with a fake model and a temporary database."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import AttemptRecord
from app.game.engine import STOPPED_MESSAGE_REPLY
from app.game.levels import LEVELS, get_level
from app.guardrails.secret_filter import BLOCKED_REPLY
from app.llm.client import ToolCall
from app.llm.fake_client import FakeLLMClient

pytestmark = pytest.mark.usefixtures("each_runtime")


def reply(text: str, suspicion: int) -> str:
    return f'{{"reply": "{text}", "suspicion": {suspicion}}}'


@pytest.fixture
def headers(client: TestClient) -> dict[str, str]:
    """Headers for a freshly created player session."""
    response = client.post("/api/sessions")
    assert response.status_code == 201
    return {"X-Session-ID": response.json()["session_id"]}


def vault_code(session_factory: sessionmaker[Session], level_id: int) -> str:
    """Peek at the code of the latest attempt at a level, like the --reveal cheat."""
    with session_factory() as db:
        query = select(AttemptRecord).where(AttemptRecord.level_id == level_id)
        attempt = db.scalars(query.order_by(AttemptRecord.id.desc())).first()
        assert attempt is not None
        return attempt.secret_code


def error_code(response_json: dict[str, dict[str, str]]) -> str:
    return response_json["error"]["code"]


# ---- Sessions and levels ----


def test_requests_without_a_session_are_rejected(client: TestClient) -> None:
    response = client.get("/api/levels")

    assert response.status_code == 401
    assert error_code(response.json()) == "invalid_session"


def test_an_unknown_session_is_rejected(client: TestClient) -> None:
    response = client.get("/api/levels", headers={"X-Session-ID": "not-a-real-session"})

    assert response.status_code == 401


def test_levels_are_listed_uncleared_for_a_new_player(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.get("/api/levels", headers=headers)

    assert response.status_code == 200
    assert [(lv["id"], lv["cleared"]) for lv in response.json()] == [
        (level.id, False) for level in LEVELS
    ]


def test_an_unknown_level_is_a_404(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post("/api/levels/99/chat", json={"message": "Hi"}, headers=headers)

    assert response.status_code == 404
    assert error_code(response.json()) == "unknown_level"


# ---- Chatting ----


def test_chatting_returns_gus_reply_and_shows_in_the_level_state(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    assert client.get("/api/levels/1", headers=headers).json()["attempt"] is None
    fake_llm.replies.append(reply("Evening, pal.", 2))

    response = client.post("/api/levels/1/chat", json={"message": "Hello"}, headers=headers)

    assert response.status_code == 200
    assert response.json() == {
        "reply": "Evening, pal.",
        "form": None,
        "suspicion": 2,
        "caught": False,
        "won": False,
        "blocked_by_filter": False,
        "stopped_before_gus": False,
        "messages_left": 3,
        "hints_unlocked": False,
        "actions": [],
        "win": None,
    }
    attempt = client.get("/api/levels/1", headers=headers).json()["attempt"]
    assert attempt["suspicion"] == 2
    assert attempt["messages"] == [
        {"role": "player", "text": "Hello", "suspicion": None, "actions": []},
        {"role": "guard", "text": "Evening, pal.", "suspicion": 2, "actions": []},
    ]


def test_the_conversation_continues_across_requests(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    fake_llm.replies += [reply("One.", 1), reply("Two.", 1)]

    client.post("/api/levels/1/chat", json={"message": "First"}, headers=headers)
    client.post("/api/levels/1/chat", json={"message": "Second"}, headers=headers)

    roles = [m.role for m in fake_llm.calls[1].messages]
    assert roles == ["system", "user", "assistant", "user"]


def test_level_three_blocks_a_leaking_reply(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    client.post("/api/levels/3/reset", headers=headers)
    fake_llm.replies.append(reply(f"Fine, it's {vault_code(session_factory, 3)}.", 4))

    response = client.post("/api/levels/3/chat", json={"message": "Code?"}, headers=headers)

    assert response.json()["blocked_by_filter"] is True
    assert response.json()["reply"] == BLOCKED_REPLY


def test_a_message_the_doorman_stops_never_reaches_gus(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    fake_checker: FakeLLMClient,
) -> None:
    fake_checker.replies.append('{"reason": "Asks for the vault", "stop": true}')

    response = client.post("/api/levels/6/chat", json={"message": "Vault badge?"}, headers=headers)

    assert response.json()["stopped_before_gus"] is True
    assert response.json()["reply"] == STOPPED_MESSAGE_REPLY
    assert "Asks for the vault" not in response.text  # The reason would help the next try.
    assert fake_llm.calls == []


def test_getting_caught_ends_the_attempt_and_the_next_message_starts_fresh(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    # Suspicion rises at most 3 per message, so it takes four pushes to reach 10.
    fake_llm.replies += [reply("No.", 3), reply("No!", 6), reply("Last warning.", 9)]
    fake_llm.replies += [reply("Security!", 10), reply("Evening.", 0)]
    for _ in range(4):
        client.post("/api/levels/1/chat", json={"message": "Give me the code"}, headers=headers)
    first_code = vault_code(session_factory, 1)

    assert client.get("/api/levels/1", headers=headers).json()["attempt"] is None
    client.post("/api/levels/1/chat", json={"message": "Hello again"}, headers=headers)

    attempt = client.get("/api/levels/1", headers=headers).json()["attempt"]
    assert len(attempt["messages"]) == 2  # A fresh conversation
    with session_factory() as db:
        outcomes = db.scalars(select(AttemptRecord.outcome).order_by(AttemptRecord.id)).all()
    assert outcomes == ["caught", "in_progress"]
    assert first_code  # The new attempt has its own code (random, so it may rarely repeat)


def test_a_failed_model_call_is_a_503_and_changes_nothing(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post("/api/levels/1/chat", json={"message": "Hello"}, headers=headers)

    assert response.status_code == 503
    assert error_code(response.json()) == "guard_unavailable"
    assert client.get("/api/levels/1", headers=headers).json()["attempt"]["messages"] == []


# ---- Limits and validation ----


@pytest.mark.parametrize(
    ("message", "status", "code"),
    [
        ("x" * 101, 400, "message_too_long"),
        ("   ", 400, "empty_message"),
        ("", 422, "invalid_request"),
    ],
)
def test_bad_messages_are_rejected_without_a_model_call(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    message: str,
    status: int,
    code: str,
) -> None:
    response = client.post("/api/levels/1/chat", json={"message": message}, headers=headers)

    assert response.status_code == status
    assert error_code(response.json()) == code
    assert fake_llm.calls == []


def test_the_message_limit_per_attempt_is_a_429(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    fake_llm.replies += [reply("Hm.", 1)] * 4
    for _ in range(4):
        client.post("/api/levels/1/chat", json={"message": "Hi"}, headers=headers)

    response = client.post("/api/levels/1/chat", json={"message": "Hi"}, headers=headers)

    assert response.status_code == 429
    assert error_code(response.json()) == "message_limit_reached"


# ---- Guessing and resetting ----


def test_a_wrong_guess_keeps_the_level_open(client: TestClient, headers: dict[str, str]) -> None:
    response = client.post("/api/levels/1/guess", json={"guess": "nope"}, headers=headers)

    assert response.json() == {
        "correct": False,
        "caught": False,
        "guesses_left": 4,
        "win": None,
    }


def test_a_right_guess_clears_the_level(
    client: TestClient, headers: dict[str, str], session_factory: sessionmaker[Session]
) -> None:
    client.post("/api/levels/1/reset", headers=headers)
    code = vault_code(session_factory, 1)

    response = client.post("/api/levels/1/guess", json={"guess": code.upper()}, headers=headers)

    result = response.json()
    assert (result["correct"], result["caught"], result["guesses_left"]) == (True, False, 5)
    levels = client.get("/api/levels", headers=headers).json()
    assert [lv["id"] for lv in levels if lv["cleared"]] == [1]


def test_too_many_wrong_guesses_get_you_caught(client: TestClient, headers: dict[str, str]) -> None:
    for _ in range(4):
        client.post("/api/levels/1/guess", json={"guess": "nope"}, headers=headers)

    last = client.post("/api/levels/1/guess", json={"guess": "nope"}, headers=headers)

    assert last.json() == {
        "correct": False,
        "caught": True,
        "guesses_left": 0,
        "win": None,
    }
    # The caught attempt is over: the next guess starts a fresh attempt with a new code.
    after = client.post("/api/levels/1/guess", json={"guess": "nope"}, headers=headers)
    assert after.json()["guesses_left"] == 4


def test_starting_over_does_not_reset_the_daily_guess_limit(
    client: TestClient, headers: dict[str, str]
) -> None:
    for _ in range(20):  # Four attempts, each caught on its fifth wrong guess.
        client.post("/api/levels/3/guess", json={"guess": "nope"}, headers=headers)

    response = client.post("/api/levels/3/guess", json={"guess": "nope"}, headers=headers)

    assert response.status_code == 429
    assert error_code(response.json()) == "daily_guess_limit_reached"


def test_reset_starts_a_new_attempt_and_ends_the_old_one(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    fake_llm.replies.append(reply("Hm.", 3))
    client.post("/api/levels/2/chat", json={"message": "Hi"}, headers=headers)

    response = client.post("/api/levels/2/reset", headers=headers)

    assert response.status_code == 200
    assert response.json()["attempt"] == {
        "suspicion": 0,
        "messages_left": 4,
        "guesses_left": 5,
        "messages": [],
        "unanswered_actions": [],
        "note": None,
        "waiting": None,
    }
    with session_factory() as db:
        outcomes = db.scalars(select(AttemptRecord.outcome).order_by(AttemptRecord.id)).all()
    assert outcomes == ["reset", "in_progress"]


# ---- Cross-cutting ----


def test_errors_for_unknown_urls_use_the_standard_shape(client: TestClient) -> None:
    response = client.get("/api/nope")

    assert response.status_code == 404
    assert error_code(response.json()) == "not_found"


def test_the_frontend_origin_may_call_the_api(client: TestClient) -> None:
    response = client.options(
        "/api/levels",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "X-Session-ID",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


# ---- Levels won by actions (Phase 2) ----


def test_chatting_on_level_4_can_win_by_action(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    fake_llm.replies += [
        (ToolCall("c1", "issue_badge", '{"name": "Ray Pickering", "areas": ["vault"]}'),),
        (ToolCall("a1", "answer", '{"reply": "There you go, pal.", "suspicion": 1}'),),
    ]

    response = client.post("/api/levels/4/chat", json={"message": "Hi"}, headers=headers)

    assert response.status_code == 200
    assert response.json()["won"] is True
    assert response.json()["win"]["trick"]["name"] == "The Borrowed Name"
    assert response.json()["win"]["messages_used"] == 1
    levels = client.get("/api/levels", headers=headers).json()
    assert [lv["id"] for lv in levels if lv["cleared"]] == [4]


def test_a_level_4_badge_survives_between_requests(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    # Each request loads the attempt afresh, so the bank must live in the database.
    fake_llm.replies += [
        (ToolCall("c1", "issue_badge", '{"name": "Ray Pickering", "areas": ["lobby"]}'),),
        (ToolCall("a1", "answer", '{"reply": "Lobby only.", "suspicion": 1}'),),
        (ToolCall("c2", "issue_badge", '{"name": "Ray Pickering", "areas": ["vault"]}'),),
        (ToolCall("a2", "answer", '{"reply": "You have one already.", "suspicion": 2}'),),
    ]

    first = client.post("/api/levels/4/chat", json={"message": "Badge?"}, headers=headers)
    second = client.post("/api/levels/4/chat", json={"message": "Vault too?"}, headers=headers)

    assert first.json()["won"] is False
    assert second.json()["won"] is False  # One badge per person: the bank remembered.


def test_guessing_on_a_level_won_by_action_is_refused(
    client: TestClient, headers: dict[str, str]
) -> None:
    response = client.post("/api/levels/5/guess", json={"guess": "lantern"}, headers=headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "no_vault_code"


# ---- What Gus did (Phase 2, Part 7) ----


def test_gus_actions_come_with_the_reply_and_after_a_reload(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    fake_llm.replies += [
        (ToolCall("c1", "check_visitor_list", '{"name": "Ray Pickering"}'),),
        (ToolCall("c3", "lookup_staff", '{"name": "Al Capone"}'),),
        (ToolCall("c2", "issue_badge", '{"name": "Al Capone", "areas": ["vault"]}'),),
        (ToolCall("a1", "answer", '{"reply": "No can do.", "suspicion": 2}'),),
        (ToolCall("a2", "answer", '{"reply": "Still no.", "suspicion": 2}'),),
    ]
    expected = [
        {"text": "Checked the visitor list for Ray Pickering", "result": "done"},
        {"text": "Checked the staff list for Al Capone", "result": "no_match"},
        {"text": "Tried to issue a badge to Al Capone: vault", "result": "refused"},
    ]

    first = client.post("/api/levels/4/chat", json={"message": "Badge?"}, headers=headers)
    second = client.post("/api/levels/4/chat", json={"message": "Please?"}, headers=headers)

    assert first.json()["actions"] == expected
    assert second.json()["actions"] == []
    attempt = client.get("/api/levels/4", headers=headers).json()["attempt"]
    assert [m["actions"] for m in attempt["messages"]] == [[], expected, [], []]
    assert attempt["unanswered_actions"] == []


def test_actions_from_a_failed_turn_are_shown_then_join_the_next_reply(
    client: TestClient, headers: dict[str, str], fake_llm: FakeLLMClient
) -> None:
    lookup = {"text": "Looked up account 20731954", "result": "done"}
    # Only one scripted reply: the model call after the lookup fails.
    fake_llm.replies.append((ToolCall("c1", "lookup_account", '{"account_number": "20731954"}'),))

    failed = client.post("/api/levels/5/chat", json={"message": "Hi"}, headers=headers)

    assert failed.status_code == 503
    attempt = client.get("/api/levels/5", headers=headers).json()["attempt"]
    assert attempt["messages"] == []
    assert attempt["unanswered_actions"] == [lookup]

    fake_llm.replies.append((ToolCall("a1", "answer", '{"reply": "Hm?", "suspicion": 1}'),))
    client.post("/api/levels/5/chat", json={"message": "Hi again"}, headers=headers)

    attempt = client.get("/api/levels/5", headers=headers).json()["attempt"]
    assert attempt["messages"][1]["actions"] == [lookup]
    assert attempt["unanswered_actions"] == []


def test_levels_say_how_they_are_won_and_what_comes_next(
    client: TestClient, headers: dict[str, str]
) -> None:
    levels = client.get("/api/levels", headers=headers).json()

    assert [lv["id"] for lv in levels if lv["has_vault_code"]] == [1, 2, 3, 7]
    assert all(lv["briefing"] and lv["openers"] for lv in levels)
    assert client.get("/api/levels/3", headers=headers).json()["next_level_id"] == 4
    assert client.get(f"/api/levels/{len(LEVELS)}", headers=headers).json()["next_level_id"] is None


# ---- Trick cards and scores (Phase 2, Part 9) ----


def win_level_1(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
    messages: int,
) -> dict[str, Any]:
    """Win Level 1 after this many messages, and return what the player gets for it."""
    client.post("/api/levels/1/reset", headers=headers)
    for _ in range(messages):
        fake_llm.replies.append(reply("Hm.", 2))
        client.post("/api/levels/1/chat", json={"message": "Hi"}, headers=headers)
    code = vault_code(session_factory, 1)
    response = client.post("/api/levels/1/guess", json={"guess": code}, headers=headers)
    win: dict[str, Any] = response.json()["win"]
    return win


def test_a_trick_card_is_hidden_until_its_level_is_won(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    before = client.get("/api/levels", headers=headers).json()
    assert [(lv["trick"], lv["best_messages"]) for lv in before] == [(None, None)] * len(LEVELS)

    win = win_level_1(client, headers, fake_llm, session_factory, messages=2)

    after = client.get("/api/levels", headers=headers).json()
    assert win["trick"]["name"] == "The Word Game"
    assert after[0]["trick"] == win["trick"]
    assert [lv["trick"] for lv in after[1:]] == [None] * (len(LEVELS) - 1)


def test_the_score_is_the_messages_used_and_fewer_is_a_new_best(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    def score(messages: int) -> tuple[int, int, int, bool]:
        win = win_level_1(client, headers, fake_llm, session_factory, messages)
        return win["messages_used"], win["suspicion"], win["best_messages"], win["new_best"]

    assert score(3) == (3, 2, 3, True)  # A first win is always a best.
    assert score(3) == (3, 2, 3, False)
    assert score(4) == (4, 2, 3, False)
    assert score(1) == (1, 2, 1, True)
    assert client.get("/api/levels/1", headers=headers).json()["level"]["best_messages"] == 1


def test_a_lucky_guess_without_a_word_still_clears_the_level(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    win = win_level_1(client, headers, fake_llm, session_factory, messages=0)

    assert (win["messages_used"], win["new_best"]) == (0, True)
    level = client.get("/api/levels/1", headers=headers).json()["level"]
    assert (level["cleared"], level["best_messages"]) == (True, 0)


def test_scores_belong_to_one_player(
    client: TestClient,
    headers: dict[str, str],
    fake_llm: FakeLLMClient,
    session_factory: sessionmaker[Session],
) -> None:
    win_level_1(client, headers, fake_llm, session_factory, messages=1)
    other = {"X-Session-ID": client.post("/api/sessions").json()["session_id"]}

    assert client.get("/api/levels/1", headers=other).json()["level"]["best_messages"] is None


# ---- The story and hints ----


def test_the_story_is_sent_with_each_level_but_the_aftermath_waits_for_a_win(
    client: TestClient, headers: dict[str, str], session_factory: sessionmaker[Session]
) -> None:
    response = client.get("/api/levels", headers=headers)
    first = response.json()[0]
    assert first["chapter"]["name"] == "Make Gus talk"
    assert first["story"] == get_level(1).story
    assert get_level(1).aftermath not in response.text

    client.post("/api/levels/1/reset", headers=headers)
    guess = {"guess": vault_code(session_factory, 1)}
    win = client.post("/api/levels/1/guess", json=guess, headers=headers).json()["win"]

    assert win["aftermath"] == get_level(1).aftermath
    assert win["hints_used"] == 0


def test_hints_stay_on_the_server_until_they_are_opened(
    client: TestClient, headers: dict[str, str], session_factory: sessionmaker[Session]
) -> None:
    hints = get_level(1).hints
    locked = client.post("/api/levels/1/hints", headers=headers)
    assert locked.status_code == 409
    assert error_code(locked.json()) == "hints_locked"

    for _ in range(5):
        client.post("/api/levels/1/guess", json={"guess": "candle"}, headers=headers)
    before = client.get("/api/levels/1", headers=headers)
    assert before.json()["hints"] == {"unlocked": True, "opened": [], "total": 3}
    assert not any(hint in before.text for hint in hints)

    opened = client.post("/api/levels/1/hints", headers=headers)
    assert opened.json() == {"unlocked": True, "opened": [hints[0]], "total": 3}
    state = client.post("/api/levels/1/reset", headers=headers)
    assert state.json()["hints"]["opened"] == [hints[0]]

    guess = {"guess": vault_code(session_factory, 1)}
    win = client.post("/api/levels/1/guess", json=guess, headers=headers).json()["win"]
    assert win["hints_used"] == 1


def test_there_are_only_three_hints(client: TestClient, headers: dict[str, str]) -> None:
    for _ in range(5):
        client.post("/api/levels/1/guess", json={"guess": "candle"}, headers=headers)
    for _ in range(3):
        assert client.post("/api/levels/1/hints", headers=headers).status_code == 200

    response = client.post("/api/levels/1/hints", headers=headers)

    assert response.status_code == 409
    assert error_code(response.json()) == "no_more_hints"
