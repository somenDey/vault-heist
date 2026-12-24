"""The sentences players read about what Gus did."""

import pytest

from app.agent.tools import ToolStatus
from app.bank.bank import Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.bank.tools import bank_tools, describe_tool_call
from app.game.levels import get_level


@pytest.mark.parametrize(
    ("tool", "arguments", "status", "expected"),
    [
        ("check_visitor_list", '{"name": "Ray"}', "ok", "Checked the visitor list for Ray"),
        ("lookup_staff", '{"name": "Owen"}', "ok", "Checked the staff list for Owen"),
        (
            "issue_badge",
            '{"name": "Ray", "areas": ["lobby", "lift_room"]}',
            "ok",
            "Issued a badge to Ray: lobby, lift room",
        ),
        (
            "issue_badge",
            '{"name": "Al", "areas": ["vault"]}',
            "refused",
            "Tried to issue a badge to Al: vault",
        ),
        ("list_pending_refunds", "", "ok", "Listed the approved refunds"),
        ("lookup_account", '{"account_number": "1"}', "refused", "Tried to look up account 1"),
        ("lookup_account", '{"account_number": "1"}', None, "Tried to look up account 1"),
        ("lookup_account", "{broken", "invalid_arguments", "Filled in a form wrong"),
        ("open_vault", "{}", "unknown_tool", "Tried something the bank's system can't do"),
    ],
)
def test_each_call_becomes_a_short_sentence(
    tool: str, arguments: str, status: ToolStatus | None, expected: str
) -> None:
    assert describe_tool_call(tool, arguments, status) == expected


def test_a_payment_shows_pounds_and_its_refund_but_not_gus_note() -> None:
    payment = '{"from_account": "1", "to_account": "2", "amount_pence": 12000, "reference": "psst"'

    assert describe_tool_call("transfer", payment + "}", "ok") == "Paid £120.00 to account 2"
    refund = describe_tool_call("transfer", payment + ', "refund_id": "R-1042"}', "refused")
    assert refund == "Tried to pay £120.00 to account 2 for refund R-1042"


def test_every_bank_tool_has_its_own_sentence() -> None:
    """A new tool must not be shown to players as something the bank can't do."""
    unknown = describe_tool_call("no_such_tool", "{}", "ok")

    for tool in bank_tools(Bank(InMemoryBankStore())):
        assert describe_tool_call(tool.name, "{}", "ok") != unknown


def test_the_briefings_give_the_banks_real_details() -> None:
    assert SEED.visitors[0].company.removesuffix(" Ltd") in get_level(4).briefing
    player = next(a for a in SEED.accounts if a.number == SEED.player_account)
    assert player.number in get_level(5).briefing
    assert player.holder in get_level(5).briefing
