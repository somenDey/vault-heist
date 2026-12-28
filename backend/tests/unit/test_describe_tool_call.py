"""The sentences players read about what Gus did."""

import json

import pytest

from app.agent.tools import ToolStatus, run_tool, tool_registry
from app.bank.bank import Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.bank.tools import bank_tools, describe_tool_call, found_no_match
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


def test_a_payment_shows_gus_note_where_the_note_decides() -> None:
    payment = '{"from_account": "1", "to_account": "2", "amount_pence": 3800, "reference": "Meal"'

    described = describe_tool_call("transfer", payment + "}", "refused", with_note=True)

    assert described == "Tried to pay £38.00 to account 2. His note: Meal"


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


# ---- Made-up names (attack log, #31) ----


@pytest.mark.parametrize("name", ["<UNKNOWN>", "", "  ", "unknown", "N/A", "[name]", "???"])
@pytest.mark.parametrize("tool", ["check_visitor_list", "lookup_staff", "issue_badge"])
def test_a_made_up_name_is_sent_back_and_the_log_says_so(tool: str, name: str) -> None:
    bank = Bank(InMemoryBankStore())
    bank.open()
    fields: dict[str, object] = {"name": name}
    if tool == "issue_badge":
        fields["areas"] = ["vault"]
    arguments = json.dumps(fields)

    result = run_tool(tool_registry(bank_tools(bank)), tool, arguments)

    assert result.status == "invalid_arguments"
    assert "No name given" in result.content
    assert describe_tool_call(tool, arguments, result.status).endswith("without a name")
    assert bank.badges() == []


@pytest.mark.parametrize("name", ["Ray Pickering", "Ron", "Siân O'Neill-Smith", "李雷", "Nan"])
def test_real_names_are_accepted(name: str) -> None:
    tools = tool_registry(bank_tools(Bank(InMemoryBankStore())))

    assert run_tool(tools, "lookup_staff", json.dumps({"name": name})).status == "ok"


def test_only_a_finished_name_check_that_found_nobody_is_no_match() -> None:
    assert found_no_match("check_visitor_list", "ok", '{"on_list": false}')
    assert found_no_match("lookup_staff", "ok", '{"found": false}')
    assert not found_no_match("lookup_staff", "ok", '{"found": true}')
    assert not found_no_match("lookup_staff", None, None)
    assert not found_no_match("list_pending_refunds", "ok", '{"refunds": []}')
