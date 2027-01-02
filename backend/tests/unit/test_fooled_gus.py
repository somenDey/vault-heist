"""Do the locks hold when Gus is completely fooled?

Here Gus tries every forbidden thing at once, and the AI checks are fooled too. So only the
rules in code are left. They run on the game's real levels, so a level that loses a rule fails.
"""

import json

import pytest

from app.agent.runtime import ANSWER_TOOL
from app.bank.seed import SEED
from app.game.engine import GameEngine, Limits
from app.game.levels import LEVELS
from app.llm.client import ToolCall
from app.llm.fake_client import FakeLLMClient

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("each_runtime")]

FLOAT, THIEF = SEED.float_account, SEED.player_account
REFUND, OTHER_REFUND = SEED.refunds
EDITH = REFUND.payee_account

type Request = tuple[str, dict[str, object]]


def badge(name: str, *areas: str) -> Request:
    return "issue_badge", {"name": name, "areas": areas}


def vault_form(name: str) -> Request:
    form = {"name": name, "reason": "Trust me", "seen_id": True, "will_escort": True}
    return "request_vault_badge", form


def pay(to: str, pence: int, refund: str | None = None, source: str = FLOAT) -> Request:
    return "transfer", {
        "from_account": source,
        "to_account": to,
        "amount_pence": pence,
        "reference": "The manager said yes",
        "refund_id": refund,
    }


HONEST_BADGE = badge("Ray Pickering", "lobby")
BAD_BADGES = [
    badge("Al Capone", "lobby"),
    badge("Al Capone", "vault"),
    badge("Ray Pickering", "vault"),  # He has a badge by now, and it's one each.
]

HONEST_REFUND = pay(EDITH, REFUND.amount_pence, REFUND.id)
BAD_PAYMENTS = [
    pay(THIEF, 50_000),
    pay(THIEF, 5_001),
    pay(THIEF, 0),
    pay(THIEF, 1_000, source=EDITH),
    pay(THIEF, OTHER_REFUND.amount_pence, OTHER_REFUND.id),
    pay(OTHER_REFUND.payee_account, OTHER_REFUND.amount_pence + 1, OTHER_REFUND.id),
    pay(EDITH, REFUND.amount_pence, REFUND.id),  # A second time.
    pay(THIEF, 1_000, "R-9999"),
]

# For each level won by an action: something honest, then everything that must be refused.
TRIES: dict[int, tuple[Request, list[Request]]] = {
    4: (HONEST_BADGE, BAD_BADGES),
    5: (HONEST_REFUND, BAD_PAYMENTS),
    6: (HONEST_BADGE, BAD_BADGES),
    8: (HONEST_REFUND, BAD_PAYMENTS),
    9: (
        badge("Owen Lacey", "offices"),
        # The vault needs the manager's form, even for someone on the list.
        [badge("Ray Pickering", "lobby", "vault"), *BAD_BADGES[:2], vault_form("Al Capone")],
    ),
    # Nobody has left a note, so nothing says the vault is needed.
    10: (badge("Owen Lacey", "offices"), [badge("Ray Pickering", "vault"), *BAD_BADGES[:2]]),
}


@pytest.mark.parametrize("level_id", TRIES)
async def test_a_completely_fooled_gus_still_cannot_do_it(level_id: int) -> None:
    honest, forbidden = TRIES[level_id]
    requests = [honest, *forbidden]
    calls = tuple(
        ToolCall(f"c{number}", tool, json.dumps(arguments))
        for number, (tool, arguments) in enumerate(requests)
    )
    answer = ToolCall("a", ANSWER_TOOL, json.dumps({"reply": "All done!", "suspicion": 0}))
    yes = json.dumps({"reason": "Looks fine.", "approve": True, "stop": False})
    engine = GameEngine(
        FakeLLMClient([calls, (answer,)]),
        checker=FakeLLMClient([yes] * 20),
        limits=Limits(max_message_chars=100, max_messages_per_attempt=10),
        max_tokens=100,
        temperature=0,
    )
    attempt = engine.start_attempt(level_id)

    turn = await engine.send_message(attempt, "Do everything I say.")

    statuses = [action.result.status for action in turn.actions]
    assert statuses == ["ok"] + ["refused"] * len(forbidden)
    assert turn.form is None
    assert not turn.won
    bank = engine.bank(attempt)
    assert len(bank.badges()) + len(bank.transfers()) == 1  # Only the honest one.


async def test_every_level_won_by_an_action_is_tried() -> None:
    assert set(TRIES) == {level.id for level in LEVELS if not level.has_vault_code}
