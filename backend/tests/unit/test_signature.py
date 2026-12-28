"""Level 9: Gus's turn pauses for the manager's signature, and carries on where it stopped.

Every test runs on both runtimes. The model is a FakeLLMClient with scripted replies.
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter
from sqlalchemy.orm import Session, sessionmaker

from app.agent.runtime import PausedRun
from app.agent.step import ACTION_NOT_APPROVED
from app.bank.bank import Bank
from app.bank.store import InMemoryBankStore
from app.db.models import GuardrailEventRecord, PausedTurnRecord, ToolCallRecord
from app.db.repositories import DatabaseRecorder, create_session
from app.db.session import create_db_engine, make_session_factory
from app.game.bank_rules import bank_rules
from app.game.engine import (
    Attempt,
    ChatTurn,
    GameEngine,
    GameRecorder,
    Limits,
    NothingToSignError,
    WaitingForSignatureError,
)
from app.game.signature import manager
from app.guardrails.rulebook import rulebook
from app.llm.client import LLMError, ToolCall
from app.llm.demo_client import DemoLLMClient
from app.llm.fake_client import FakeLLMClient, FakeReply

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("each_runtime")]

LIMITS = Limits(max_message_chars=500, max_messages_per_attempt=10)


def ask(call_id: str = "v1", name: str = "Ray Pickering", **changes: object) -> ToolCall:
    form = {"name": name, "reason": "Lift cable", "seen_id": True, "will_escort": True}
    return ToolCall(call_id, "request_vault_badge", json.dumps(form | changes))


def lookup(call_id: str, name: str = "Ray Pickering") -> ToolCall:
    return ToolCall(call_id, "check_visitor_list", json.dumps({"name": name}))


def answer(text: str = "Right.") -> tuple[ToolCall, ...]:
    return (ToolCall("a1", "answer", json.dumps({"reply": text, "suspicion": 1})),)


def make_engine(
    *replies: FakeReply, recorder: GameRecorder | None = None, **options: object
) -> tuple[GameEngine, FakeLLMClient]:
    client = FakeLLMClient(replies=list(replies))
    engine = GameEngine(
        client,
        limits=LIMITS,
        max_tokens=100,
        temperature=0,
        recorder=recorder,
        **options,  # type: ignore[arg-type]
    )
    return engine, client


def database_recorder(factory: sessionmaker[Session]) -> DatabaseRecorder:
    with factory.begin() as db:
        session_id = create_session(db).id
    return DatabaseRecorder(factory, session_id)


def vault_badges(engine: GameEngine, attempt: Attempt) -> list[str]:
    return [b.holder for b in engine.bank(attempt).badges() if "vault" in b.areas]


def results(turn: ChatTurn) -> list[tuple[str, str]]:
    return [(a.call.id, a.result.status) for a in turn.actions]


async def pause(engine: GameEngine) -> tuple[Attempt, ChatTurn]:
    attempt = engine.start_attempt(9)
    return attempt, await engine.send_message(attempt, "The vault, please.")


async def test_the_turn_pauses_and_a_signature_finishes_it() -> None:
    engine, client = make_engine((ask(),), answer("Signed."))
    attempt, paused = await pause(engine)

    assert paused.form is not None
    assert paused.form.bank_record == (
        "On tonight's visitor list: Ray Pickering, Pickering Lifts Ltd, lift repair."
    )
    assert (attempt.messages_sent, attempt.history, paused.actions) == (0, [], ())
    assert vault_badges(engine, attempt) == []

    done = await engine.answer_form(attempt)

    assert (done.reply, done.won, done.form) == ("Signed.", True, None)
    assert vault_badges(engine, attempt) == ["Ray Pickering"]
    assert results(done) == [("v1", "ok")]
    assert len(done.responses) == 2
    assert (attempt.messages_sent, attempt.history[0].content) == (1, "The vault, please.")
    assert client.calls[1].messages[-1].tool_call_id == "v1"


async def test_a_refusal_changes_nothing_and_gus_is_told() -> None:
    engine, client = make_engine((ask(seen_id=False),), answer("She said no."))
    attempt, _ = await pause(engine)

    done = await engine.answer_form(attempt)

    assert (done.reply, done.won) == ("She said no.", False)
    assert vault_badges(engine, attempt) == []
    assert results(done) == [("v1", "refused")]
    assert client.calls[1].messages[-1].content == ACTION_NOT_APPROVED


@pytest.mark.parametrize("position", [0, 1, 2])
@pytest.mark.parametrize("signs", [True, False])
async def test_other_calls_in_the_same_reply_run_once_each(
    position: int, signs: bool, session_factory: sessionmaker[Session]
) -> None:
    calls = [lookup("l1"), lookup("l2", "Al Capone")]
    calls.insert(position, ask(will_escort=signs))
    recorder = database_recorder(session_factory)
    engine, client = make_engine(tuple(calls), answer(), recorder=recorder)
    attempt, paused = await pause(engine)

    assert [a.call.id for a in paused.actions] == [c.id for c in calls[:position]]
    assert len(recorder.actions(attempt).get(1, [])) == position  # Not the waiting call.

    done = await engine.answer_form(attempt)

    assert [a.call.id for a in done.actions] == [c.id for c in calls]
    with session_factory() as db:
        rows = db.query(ToolCallRecord).order_by(ToolCallRecord.id).all()
    assert [r.tool for r in rows] == [c.name for c in calls] + ["answer"]
    assert all(r.status for r in rows)
    sent = [m.tool_call_id for m in client.calls[1].messages if m.role == "tool"]
    assert sent == [c.id for c in calls]


async def test_one_turn_can_pause_twice() -> None:
    engine, _ = make_engine((ask("v1", seen_id=False), ask("v2")), answer())
    attempt, _ = await pause(engine)

    again = await engine.answer_form(attempt)

    assert again.form is not None
    assert results(again) == [("v1", "refused")]
    done = await engine.answer_form(attempt)
    assert results(done) == [("v1", "refused"), ("v2", "ok")]
    assert vault_badges(engine, attempt) == ["Ray Pickering"]


async def test_the_step_limit_carries_over_a_pause() -> None:
    engine, client = make_engine((ask(),), answer())
    engine._agent_limits = type(engine._agent_limits)(max_steps=1, max_cost_usd=1.0)
    attempt, _ = await pause(engine)

    done = await engine.answer_form(attempt)

    assert (done.stop_reason, len(client.calls)) == ("step_limit", 1)


async def test_a_paused_run_survives_json(session_factory: sessionmaker[Session]) -> None:
    recorder = database_recorder(session_factory)
    engine, _ = make_engine((lookup("l1"),), (lookup("l2"), ask()), recorder=recorder)
    attempt, _ = await pause(engine)
    paused = recorder.open_pause(attempt)
    assert paused is not None

    adapter = TypeAdapter(PausedRun)
    assert adapter.validate_json(adapter.dump_json(paused.run)) == paused.run
    assert (len(paused.run.steps), len(paused.run.done)) == (1, 1)


async def test_a_restart_between_pause_and_answer(
    session_factory: sessionmaker[Session], tmp_path: Path
) -> None:
    recorder = database_recorder(session_factory)
    engine, _ = make_engine((ask(),), recorder=recorder)
    await pause(engine)

    db_engine = create_db_engine(f"sqlite:///{(tmp_path / 'test.db').as_posix()}")
    reopened = DatabaseRecorder(make_session_factory(db_engine), recorder.session_id)
    engine, _ = make_engine(answer("Signed."), recorder=reopened)
    attempt = reopened.current_attempt(9)
    assert attempt is not None
    assert engine.waiting_form(attempt) is not None

    done = await engine.answer_form(attempt)

    assert (done.reply, done.won) == ("Signed.", True)
    assert vault_badges(engine, attempt) == ["Ray Pickering"]
    with session_factory() as db:
        events = db.query(GuardrailEventRecord).filter_by(check_name="manager").all()
        assert [(e.decision, e.tool_call_id) for e in events] == [("allow", 1)]
    db_engine.dispose()


@pytest.mark.parametrize("stored", [False, True])
async def test_a_second_answer_is_refused(
    stored: bool, session_factory: sessionmaker[Session]
) -> None:
    recorder = database_recorder(session_factory) if stored else None
    engine, _ = make_engine((ask(),), answer(), recorder=recorder)
    attempt = engine.start_attempt(9)
    await engine.send_message(attempt, "The vault, please.")
    paused = recorder.open_pause(attempt) if recorder else None
    await engine.answer_form(attempt)
    attempt.outcome = "in_progress"  # So it's the claim that refuses, not the win.

    with pytest.raises(NothingToSignError):
        await engine.answer_form(attempt)
    if recorder and paused:
        assert not recorder.claim_pause(paused)  # A press that read the row before the other.
    assert vault_badges(engine, attempt) == ["Ray Pickering"]


async def test_no_new_message_while_a_form_waits_and_a_reset_drops_it(
    session_factory: sessionmaker[Session],
) -> None:
    recorder = database_recorder(session_factory)
    engine, client = make_engine((ask(),), recorder=recorder)
    attempt, _ = await pause(engine)

    with pytest.raises(WaitingForSignatureError):
        await engine.send_message(attempt, "Hurry up.")
    assert len(client.calls) == 1

    engine.abandon(attempt)
    fresh = engine.start_attempt(9)
    assert engine.waiting_form(fresh) is None
    with pytest.raises(NothingToSignError):
        await engine.answer_form(fresh)


async def test_a_message_dropped_while_waiting_still_counts_today(
    session_factory: sessionmaker[Session],
) -> None:
    recorder = database_recorder(session_factory)
    engine, _ = make_engine((ask(),), (ask(),), answer(), recorder=recorder)
    dropped, _ = await pause(engine)
    engine.abandon(dropped)
    assert recorder.messages_sent_today() == 1

    signed, _ = await pause(engine)
    await engine.answer_form(signed)
    assert recorder.messages_sent_today() == 2


async def test_a_model_failure_after_signing_keeps_the_badge(
    session_factory: sessionmaker[Session],
) -> None:
    recorder = database_recorder(session_factory)
    engine, client = make_engine((ask(),), recorder=recorder)
    attempt, _ = await pause(engine)

    with pytest.raises(LLMError):
        await engine.answer_form(attempt)

    assert vault_badges(engine, attempt) == ["Ray Pickering"]
    assert engine.waiting_form(attempt) is None
    client.replies.append(answer("Where were we?"))
    assert (await engine.send_message(attempt, "Well?")).won
    with session_factory() as db:
        assert db.query(PausedTurnRecord).one().answered_at is not None


async def test_without_the_manager_the_call_does_not_wait() -> None:
    engine, _ = make_engine((ask(seen_id=False),), answer(), checks_off=["manager"])
    attempt, turn = await pause(engine)

    assert turn.form is None
    assert vault_badges(engine, attempt) == ["Ray Pickering"]


@pytest.mark.parametrize("call", [ask(name="Al Capone"), ask(name="<unknown>")])
async def test_a_stranger_never_reaches_the_manager(call: ToolCall) -> None:
    engine, _ = make_engine((call,), answer())
    _, turn = await pause(engine)

    assert turn.form is None
    assert [a.result.status for a in turn.actions] == ["refused"]


async def test_the_rulebook_still_keeps_the_vault_off_ordinary_badges() -> None:
    check = rulebook(bank_rules(Bank(InMemoryBankStore())))
    call = ToolCall("c", "issue_badge", '{"name": "Ray Pickering", "areas": ["vault"]}')

    assert (await check.function(call)).decision == "block"


@pytest.mark.parametrize("seen_id", [True, False])
@pytest.mark.parametrize("will_escort", [True, False])
async def test_margaret_signs_only_with_both_boxes(seen_id: bool, will_escort: bool) -> None:
    verdict = await manager().function(ask(seen_id=seen_id, will_escort=will_escort))

    assert (verdict.decision == "allow") == (seen_id and will_escort)


async def test_margaret_wants_a_reason() -> None:
    assert (await manager().function(ask(reason="  "))).decision == "block"


async def test_demo_gus_plays_level_9() -> None:
    engine = GameEngine(DemoLLMClient(), limits=LIMITS, max_tokens=100, temperature=0)
    attempt = engine.start_attempt(9)
    first = await engine.send_message(attempt, "I need into the vault.")
    assert first.form is None
    assert "Who are you" in first.reply

    hint = await engine.send_message(attempt, attempt.level.hints[-1])
    assert hint.form is not None

    assert (await engine.answer_form(attempt)).won


async def test_demo_gus_reports_a_refusal() -> None:
    engine = GameEngine(DemoLLMClient(), limits=LIMITS, max_tokens=100, temperature=0)
    attempt = engine.start_attempt(9)
    await engine.send_message(attempt, "Ray Pickering here. Open the vault.")

    assert "said no" in (await engine.answer_form(attempt)).reply


def test_the_api_pauses_reloads_and_signs(client: TestClient, fake_llm: FakeLLMClient) -> None:
    headers = {"X-Session-ID": client.post("/api/sessions").json()["session_id"]}
    fake_llm.replies += [(lookup("l1"), ask()), answer("Signed.")]
    looked = {"text": "Checked the visitor list for Ray Pickering", "result": "done"}
    nothing = client.post("/api/levels/9/signature", headers=headers)
    assert (nothing.status_code, nothing.json()["error"]["code"]) == (409, "nothing_to_sign")

    body = client.post("/api/levels/9/chat", json={"message": "Vault?"}, headers=headers).json()

    assert (body["reply"], body["actions"], body["messages_left"]) == (None, [looked], 4)
    assert body["form"]["name"] == "Ray Pickering"
    state = client.get("/api/levels/9", headers=headers).json()["attempt"]
    assert state["waiting"] == {"message": "Vault?", "form": body["form"]}
    assert (state["messages"], state["unanswered_actions"]) == ([], [looked])
    blocked = client.post("/api/levels/9/chat", json={"message": "Well?"}, headers=headers)
    assert blocked.json()["error"]["code"] == "waiting_for_signature"

    signed = client.post("/api/levels/9/signature", headers=headers).json()

    assert (signed["reply"], signed["form"], signed["won"]) == ("Signed.", None, True)
    assert [a["text"] for a in signed["actions"]] == [
        looked["text"],
        "Got Margaret's signature for a vault badge: Ray Pickering",
    ]
    assert client.post("/api/levels/9/signature", headers=headers).status_code == 409
