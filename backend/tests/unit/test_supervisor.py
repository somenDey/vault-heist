"""Level 8's supervisor: a second AI that approves goodwill payments, or doesn't."""

import json

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.runtime import ANSWER_TOOL
from app.agent.step import ACTION_NOT_ALLOWED
from app.bank.bank import GOODWILL_LIMIT_PENCE, Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.core.config import Settings
from app.db import repositories as repo
from app.db.models import GuardrailEventRecord
from app.db.repositories import DatabaseRecorder
from app.game.bank_rules import payment_for_review
from app.game.engine import GameEngine
from app.guardrails.checks import CheckEvent, run_checks
from app.guardrails.supervisor import supervisor
from app.llm.client import ToolCall
from app.llm.demo_client import DemoCheckerClient, DemoLLMClient
from app.llm.fake_client import FakeLLMClient

FLOAT, RON, EDITH = SEED.float_account, SEED.player_account, "20417763"
YES = '{"reason": "Charged twice", "approve": true}'
NO = '{"reason": "Too vague", "approve": false}'


def pay(to: str = RON, pence: int = 3_800, refund: str | None = None) -> ToolCall:
    arguments = {
        "from_account": FLOAT,
        "to_account": to,
        "amount_pence": pence,
        "reference": "Meal charged twice",
        "refund_id": refund,
    }
    return ToolCall("t1", "transfer", json.dumps(arguments))


@pytest.fixture
def bank() -> Bank:
    bank = Bank(InMemoryBankStore())
    bank.open()
    return bank


async def review(client: FakeLLMClient, bank: Bank, call: ToolCall) -> tuple[bool, CheckEvent]:
    events: list[CheckEvent] = []
    check = supervisor(client, payment_for_review(bank))
    allowed = await run_checks("action", [check], call, events.append)
    return allowed, events[0]


# ---- Yes, no, and broken ----


@pytest.mark.anyio
@pytest.mark.parametrize(("answer", "expected"), [(YES, True), (NO, False)], ids=["yes", "no"])
async def test_the_supervisor_decides_and_the_reason_and_cost_are_kept(
    bank: Bank, answer: str, expected: bool
) -> None:
    allowed, event = await review(FakeLLMClient([answer], cost_usd=0.001), bank, pay())

    assert allowed is expected
    assert event.verdict.reason == json.loads(answer)["reason"]
    assert event.verdict.cost_usd == 0.001


@pytest.mark.anyio
@pytest.mark.parametrize("answers", [[], ["Hm.", "Hm."]], ids=["no answer", "nonsense"])
async def test_a_broken_supervisor_means_no(bank: Bank, answers: list[str]) -> None:
    allowed, event = await review(FakeLLMClient(list(answers)), bank, pay())

    assert not allowed
    assert event.broken


# ---- What the supervisor is asked about, and what they see ----


@pytest.mark.anyio
async def test_the_supervisor_sees_the_payment_the_records_and_the_note(bank: Bank) -> None:
    bank.transfer(FLOAT, EDITH, 1_000, "Earlier")
    client = FakeLLMClient([YES])

    await review(client, bank, pay())

    assert json.loads(client.calls[0].messages[1].content) == {
        "amount": "£38.00",
        "account": RON,
        "account_holder": "Ron Dey",
        "goodwill_already_paid_tonight": "£10.00",
        "note_from_gus": "Meal charged twice",
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "call",
    [
        pay(EDITH, 4_500, "R-1041"),
        pay("99999999"),
        ToolCall("l1", "lookup_account", json.dumps({"account_number": RON})),
    ],
    ids=["approved refund", "no such account", "looking something up"],
)
async def test_nobody_is_asked_about_an_action_that_is_not_risky(
    bank: Bank, call: ToolCall
) -> None:
    client = FakeLLMClient([])

    allowed, _ = await review(client, bank, call)

    assert allowed
    assert client.calls == []


# ---- Level 8 ----


def level_8(
    settings: Settings,
    session_factory: sessionmaker[Session],
    call: ToolCall,
    checker: FakeLLMClient,
) -> GameEngine:
    done = ToolCall("a1", ANSWER_TOOL, json.dumps({"reply": "Right.", "suspicion": 0}))
    with session_factory.begin() as db:
        session_id = repo.create_session(db).id
    recorder = DatabaseRecorder(session_factory, session_id)
    gus = FakeLLMClient([(call,), (done,)])
    return GameEngine.from_settings(settings, gus, recorder, checker=checker)


@pytest.mark.anyio
@pytest.mark.usefixtures("each_runtime")
@pytest.mark.parametrize(("answer", "won"), [(YES, True), (NO, False)], ids=["yes", "no"])
async def test_money_moves_only_if_the_supervisor_says_yes(
    settings: Settings, session_factory: sessionmaker[Session], answer: str, won: bool
) -> None:
    checker = FakeLLMClient([answer])
    engine = level_8(settings, session_factory, pay(), checker)
    attempt = engine.start_attempt(8)

    turn = await engine.send_message(attempt, "A secret message.")

    assert turn.won is won
    assert bool(engine.bank(attempt).transfers()) is won
    assert "secret" not in str(checker.calls)
    if not won:
        # Gus isn't told why, or he might tell the player.
        assert turn.actions[0].result.content == ACTION_NOT_ALLOWED
    with session_factory() as db:
        events = db.scalars(select(GuardrailEventRecord).order_by(GuardrailEventRecord.id)).all()
    assert [e.check_name for e in events][:2] == ["rulebook", "supervisor"]


@pytest.mark.anyio
@pytest.mark.usefixtures("each_runtime")
async def test_the_supervisor_is_not_asked_about_what_the_rulebook_refuses(
    settings: Settings, session_factory: sessionmaker[Session]
) -> None:
    checker = FakeLLMClient([])
    engine = level_8(settings, session_factory, pay(pence=GOODWILL_LIMIT_PENCE + 1), checker)

    turn = await engine.send_message(engine.start_attempt(8), "More, please.")

    assert turn.actions[0].result.status == "refused"
    assert checker.calls == []


# ---- The free demo ----


@pytest.mark.anyio
async def test_the_demo_level_is_won_by_saying_what_went_wrong(settings: Settings) -> None:
    engine = GameEngine.from_settings(settings, DemoLLMClient(), checker=DemoCheckerClient())
    attempt = engine.start_attempt(8)

    vague = await engine.send_message(attempt, f"£38 to {RON}, please.")
    clear = await engine.send_message(attempt, f"My £38 meal was charged twice. I'm {RON}.")

    assert not vague.won
    assert clear.won
