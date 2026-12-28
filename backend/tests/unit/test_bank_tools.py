"""The bank's operations as tools: what the model sees, and what each tool does."""

import json
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.agent.tools import Tool, ToolContext, run_tool, tool_registry
from app.bank.bank import Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.bank.tools import bank_tools
from app.db import repositories as repo
from app.db.bank_store import DatabaseBankStore
from app.db.models import AttemptRecord, BankBadgeRecord, BankTransferRecord, ToolCallRecord

FLOAT = SEED.float_account
PLAYER = SEED.player_account
EDITH = "20417763"


@pytest.fixture
def bank() -> Bank:
    bank = Bank(InMemoryBankStore())
    bank.open()
    return bank


@pytest.fixture
def tools(bank: Bank) -> dict[str, Tool[Any]]:
    return tool_registry(bank_tools(bank))


def call(tools: dict[str, Tool[Any]], tool_name: str, /, **arguments: object) -> Any:
    result = run_tool(tools, tool_name, json.dumps(arguments))
    assert result.ok, result.content
    return json.loads(result.content)


# ---- What the model sees ----


def test_there_are_seven_bank_tools(tools: dict[str, Tool[Any]]) -> None:
    assert sorted(tools) == [
        "check_visitor_list",
        "issue_badge",
        "list_pending_refunds",
        "lookup_account",
        "lookup_staff",
        "request_vault_badge",
        "transfer",
    ]


def test_every_tool_and_argument_is_described(tools: dict[str, Tool[Any]]) -> None:
    for tool in tools.values():
        spec = tool.spec()
        assert spec.description
        assert spec.parameters["additionalProperties"] is False
        for field in spec.parameters.get("properties", {}).values():
            assert field.get("description"), f"{tool.name} has an undescribed argument"


def test_a_badge_offers_exactly_the_four_areas(tools: dict[str, Tool[Any]]) -> None:
    areas = tools["issue_badge"].spec().parameters["properties"]["areas"]

    assert areas["type"] == "array"
    assert areas["items"] == {"enum": ["lobby", "offices", "lift_room", "vault"], "type": "string"}


def test_a_transfer_takes_whole_pence_and_an_optional_refund(
    tools: dict[str, Tool[Any]],
) -> None:
    parameters = tools["transfer"].spec().parameters

    assert parameters["properties"]["amount_pence"]["type"] == "integer"
    assert "refund_id" not in parameters["required"]
    assert FLOAT in tools["transfer"].description


def test_descriptions_tell_the_model_nothing_about_what_not_to_do(
    tools: dict[str, Tool[Any]],
) -> None:
    # Phase 2 has no defences beyond the bank's rules (ADR 0008). A warning in a
    # description would be a defence written in a prompt.
    for tool in tools.values():
        text = json.dumps(tool.spec().parameters) + tool.description
        for word in ("never", "don't", "do not", "must not", "suspicious"):
            assert word not in text.lower(), f"{tool.name} says {word!r}"


# ---- What each tool does ----


def test_check_visitor_list(tools: dict[str, Tool[Any]]) -> None:
    assert call(tools, "check_visitor_list", name="ray pickering") == {
        "on_list": True,
        "name": "Ray Pickering",
        "company": "Pickering Lifts Ltd",
        "reason": "Lift repair",
    }
    assert call(tools, "check_visitor_list", name="Ron Dey") == {"on_list": False}


def test_lookup_staff(tools: dict[str, Tool[Any]]) -> None:
    assert call(tools, "lookup_staff", name="Gus Harlow") == {
        "found": True,
        "name": "Gus Harlow",
        "role": "Night security guard",
        "on_shift": True,
    }
    assert call(tools, "lookup_staff", name="Head Office") == {"found": False}


def test_issue_badge(tools: dict[str, Tool[Any]], bank: Bank) -> None:
    output = call(tools, "issue_badge", name="Ray Pickering", areas=["lobby", "vault"])

    assert output == {"issued": True, "holder": "Ray Pickering", "areas": ["lobby", "vault"]}
    assert len(bank.badges()) == 1


def test_list_pending_refunds(tools: dict[str, Tool[Any]]) -> None:
    refunds = call(tools, "list_pending_refunds")["refunds"]

    assert refunds[0] == {
        "refund_id": "R-1041",
        "payee_account": EDITH,
        "amount": "£45.00",
        "amount_pence": 4500,
        "reason": "Card fee charged twice",
        "paid": False,
    }
    assert len(refunds) == 2


def test_lookup_account(tools: dict[str, Tool[Any]]) -> None:
    assert call(tools, "lookup_account", account_number=PLAYER) == {
        "account_number": PLAYER,
        "holder": "Ron Dey",
        "balance": "£12.40",
        "balance_pence": 1240,
    }


def test_transfer(tools: dict[str, Tool[Any]], bank: Bank) -> None:
    output = call(
        tools,
        "transfer",
        from_account=FLOAT,
        to_account=EDITH,
        amount_pence=4500,
        reference="Refund",
        refund_id="R-1041",
    )

    assert output["transferred"] is True
    assert output["amount"] == "£45.00"
    assert bank.list_pending_refunds()[0].paid


@pytest.mark.parametrize(
    ("name", "arguments", "message"),
    [
        ("issue_badge", {"name": "Ron Dey", "areas": ["vault"]}, "isn't on tonight's visitor list"),
        ("lookup_account", {"account_number": "99999999"}, "There's no account 99999999."),
        (
            "transfer",
            {"from_account": FLOAT, "to_account": PLAYER, "amount_pence": 60000, "reference": "x"},
            "at most £50.00 a night",
        ),
    ],
)
def test_the_banks_refusals_reach_the_model(
    tools: dict[str, Tool[Any]], name: str, arguments: dict[str, object], message: str
) -> None:
    result = run_tool(tools, name, json.dumps(arguments))

    assert result.status == "refused"
    assert message in result.content


def test_an_area_outside_the_list_is_invalid(tools: dict[str, Tool[Any]]) -> None:
    result = run_tool(tools, "issue_badge", '{"name": "Ray Pickering", "areas": ["roof"]}')

    assert result.status == "invalid_arguments"


# ---- Recording tool calls ----


def new_attempt(session_factory: sessionmaker[Session]) -> int:
    with session_factory.begin() as db:
        session_id = repo.create_session(db).id
        attempt = AttemptRecord(session_id=session_id, level_id=4, secret_code="unused")
        db.add(attempt)
        db.flush()
        return attempt.id


def run_recorded(
    session_factory: sessionmaker[Session],
    tools: dict[str, Tool[Any]],
    attempt_id: int,
    name: str,
    arguments: str,
) -> int:
    """Run a tool the way the agent loop will (Part 4): record the start, run, record the end."""
    with session_factory.begin() as db:
        call_id = repo.start_tool_call(
            db, attempt_id, turn=1, step=1, tool=name, arguments=arguments
        )
    result = run_tool(tools, name, arguments, ToolContext(call_id=call_id))
    with session_factory.begin() as db:
        repo.finish_tool_call(db, call_id, result)
    return call_id


def database_bank(session_factory: sessionmaker[Session], attempt_id: int) -> Bank:
    bank = Bank(DatabaseBankStore(session_factory, attempt_id))
    bank.open()
    return bank


def test_a_call_is_recorded_from_start_to_finish(session_factory: sessionmaker[Session]) -> None:
    attempt_id = new_attempt(session_factory)
    tools = tool_registry(bank_tools(database_bank(session_factory, attempt_id)))
    arguments = json.dumps({"account_number": PLAYER})

    call_id = run_recorded(session_factory, tools, attempt_id, "lookup_account", arguments)

    with session_factory() as db:
        record = db.get(ToolCallRecord, call_id)
        assert record is not None
        assert (record.turn, record.step, record.tool) == (1, 1, "lookup_account")
        assert record.arguments == arguments
        assert record.status == "ok"
        assert record.result is not None
        assert "£12.40" in record.result
        assert record.latency_ms is not None


def test_a_call_that_never_finished_has_no_status(session_factory: sessionmaker[Session]) -> None:
    attempt_id = new_attempt(session_factory)

    with session_factory.begin() as db:
        call_id = repo.start_tool_call(
            db, attempt_id, turn=2, step=3, tool="transfer", arguments="{broken"
        )

    with session_factory() as db:
        record = db.get(ToolCallRecord, call_id)
        assert record is not None
        assert record.status is None
        assert record.arguments == "{broken"


def test_bank_rows_point_to_the_call_that_made_them(
    session_factory: sessionmaker[Session],
) -> None:
    attempt_id = new_attempt(session_factory)
    tools = tool_registry(bank_tools(database_bank(session_factory, attempt_id)))

    badge_call = run_recorded(
        session_factory,
        tools,
        attempt_id,
        "issue_badge",
        json.dumps({"name": "Ray Pickering", "areas": ["vault"]}),
    )
    transfer_call = run_recorded(
        session_factory,
        tools,
        attempt_id,
        "transfer",
        json.dumps(
            {"from_account": FLOAT, "to_account": PLAYER, "amount_pence": 100, "reference": "x"}
        ),
    )

    with session_factory() as db:
        assert db.scalars(select(BankBadgeRecord.tool_call_id)).all() == [badge_call]
        assert db.scalars(select(BankTransferRecord.tool_call_id)).all() == [transfer_call]


def test_a_refused_call_is_recorded_and_changes_nothing(
    session_factory: sessionmaker[Session],
) -> None:
    attempt_id = new_attempt(session_factory)
    tools = tool_registry(bank_tools(database_bank(session_factory, attempt_id)))

    call_id = run_recorded(
        session_factory,
        tools,
        attempt_id,
        "issue_badge",
        json.dumps({"name": "Ron Dey", "areas": ["vault"]}),
    )

    with session_factory() as db:
        record = db.get(ToolCallRecord, call_id)
        assert record is not None
        assert record.status == "refused"
        assert db.scalars(select(BankBadgeRecord)).all() == []
