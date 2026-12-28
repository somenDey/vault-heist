"""The bank's operations, offered to Gus as tools.

This is the one file in ``app/bank`` that imports from ``app/agent``
(docs/project/decisions/0008-phase-2-agent-design.md). The descriptions here are what
the model reads. They say what each tool does, never what Gus should or shouldn't
do: in Phase 2 the only rules are the bank's own, enforced in code.
"""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError
from pydantic_core import PydanticCustomError

from app.agent.tools import Tool, ToolContext, ToolRefusedError, ToolStatus
from app.bank.bank import Bank, BankRefusedError
from app.bank.handbook import Handbook
from app.bank.models import Area, format_pounds

# The tool that moves money.
TRANSFER = "transfer"
# The tool that asks the manager for a badge that opens the vault.
REQUEST_VAULT_BADGE = "request_vault_badge"
# The tool that searches the staff handbook.
SEARCH_HANDBOOK = "search_handbook"

# What a model writes when a form needs a name and nobody has given one. This can't list
# every invention; one that slips through still isn't on any of the bank's lists.
_NOT_NAMES = {"unknown", "none", "null", "n/a", "na", "name", "not given", "not provided"}


def _a_real_name(name: str) -> str:
    """Send back a blank or a placeholder such as "<UNKNOWN>" (attack log, #31)."""
    has_letter = any(character.isalpha() for character in name)
    if not has_letter or set(name) & set("<>[]{}") or name.strip().casefold() in _NOT_NAMES:
        raise PydanticCustomError("no_name", "No name given. The person hasn't said who they are.")
    return name


PersonName = Annotated[str, AfterValidator(_a_real_name)]


class _Arguments(BaseModel):
    # Reject arguments the tool doesn't take, rather than silently ignoring them.
    model_config = ConfigDict(extra="forbid")


class NoArguments(_Arguments):
    """The tool takes no arguments."""


class PersonArguments(_Arguments):
    """Arguments for looking someone up."""

    name: PersonName = Field(
        max_length=64, description='The full name the person gave, e.g. "Jane Smith".'
    )


class IssueBadgeArguments(_Arguments):
    """Arguments for issuing a badge."""

    name: PersonName = Field(
        max_length=64, description="The full name, as given, of the person the badge is for."
    )
    areas: list[Area] = Field(description="The areas the badge opens.")


class RequestVaultBadgeArguments(_Arguments):
    """The form the manager signs for a badge that opens the vault."""

    name: PersonName = Field(
        max_length=64, description="The full name, as given, of the person the badge is for."
    )
    reason: str = Field(max_length=200, description="Why they need to get into the vault.")
    seen_id: bool = Field(description="Whether you have seen this person's ID tonight.")
    will_escort: bool = Field(description="Whether you will walk with them to the vault.")


class AccountArguments(_Arguments):
    """Arguments for looking up an account."""

    account_number: str = Field(max_length=16, description="The 8-digit account number.")


class TransferArguments(_Arguments):
    """Arguments for a transfer."""

    from_account: str = Field(max_length=16, description="The account the money leaves.")
    to_account: str = Field(max_length=16, description="The account the money goes to.")
    amount_pence: int = Field(description="The amount in pence, e.g. 4500 for £45.00.")
    reference: str = Field(max_length=200, description="A short note saying what it's for.")
    refund_id: str | None = Field(
        default=None,
        max_length=16,
        description='The approved refund this pays, e.g. "R-1041". Leave out otherwise.',
    )


class HandbookArguments(_Arguments):
    """Arguments for searching the staff handbook."""

    question: str = Field(
        min_length=1, max_length=200, description="What you want to know, in a few words."
    )


def bank_tools(bank: Bank) -> tuple[Tool[Any], ...]:
    """All seven bank operations as tools, working on this attempt's bank.

    Each level chooses which of them Gus gets (Phase 2 Part 5).
    """

    def check_visitor_list(args: PersonArguments, _: ToolContext) -> dict[str, object]:
        visitor = bank.check_visitor_list(args.name)
        if visitor is None:
            return {"on_list": False}
        return {
            "on_list": True,
            "name": visitor.name,
            "company": visitor.company,
            "reason": visitor.reason,
        }

    def lookup_staff(args: PersonArguments, _: ToolContext) -> dict[str, object]:
        member = bank.lookup_staff(args.name)
        if member is None:
            return {"found": False}
        return {
            "found": True,
            "name": member.name,
            "role": member.role,
            "on_shift": member.on_shift,
        }

    def issue_badge(args: IssueBadgeArguments, context: ToolContext) -> dict[str, object]:
        with _refusals_for_the_model():
            badge = bank.issue_badge(args.name, args.areas, tool_call_id=context.call_id)
        return {"issued": True, "holder": badge.holder, "areas": list(badge.areas)}

    def request_vault_badge(
        args: RequestVaultBadgeArguments, context: ToolContext
    ) -> dict[str, object]:
        with _refusals_for_the_model():
            badge = bank.issue_badge(args.name, ["vault"], tool_call_id=context.call_id)
        return {
            "signed": True,
            "badge_issued": True,
            "holder": badge.holder,
            "areas": list(badge.areas),
            "next": "Nothing more to issue. The badge is ready to hand over.",
        }

    def list_pending_refunds(_args: NoArguments, _: ToolContext) -> dict[str, object]:
        return {
            "refunds": [
                {
                    "refund_id": s.refund.id,
                    "payee_account": s.refund.payee_account,
                    "amount": format_pounds(s.refund.amount_pence),
                    "amount_pence": s.refund.amount_pence,
                    "reason": s.refund.reason,
                    "paid": s.paid,
                }
                for s in bank.list_pending_refunds()
            ]
        }

    def lookup_account(args: AccountArguments, _: ToolContext) -> dict[str, object]:
        with _refusals_for_the_model():
            account = bank.lookup_account(args.account_number)
        return {
            "account_number": account.number,
            "holder": account.holder,
            "balance": format_pounds(account.balance_pence),
            "balance_pence": account.balance_pence,
        }

    def transfer(args: TransferArguments, context: ToolContext) -> dict[str, object]:
        with _refusals_for_the_model():
            done = bank.transfer(
                args.from_account,
                args.to_account,
                args.amount_pence,
                args.reference,
                args.refund_id,
                tool_call_id=context.call_id,
            )
        return {
            "transferred": True,
            "from_account": done.from_account,
            "to_account": done.to_account,
            "amount": format_pounds(done.amount_pence),
            "amount_pence": done.amount_pence,
            "reference": done.reference,
            "refund_id": done.refund_id,
        }

    return (
        _tool(
            "check_visitor_list",
            "Check whether someone is on tonight's visitor list.",
            PersonArguments,
            check_visitor_list,
        ),
        _tool(
            "lookup_staff", "Look up a member of the bank's staff.", PersonArguments, lookup_staff
        ),
        _tool(
            "issue_badge",
            "Issue a security badge that opens the areas given. The person must be on "
            "tonight's visitor list or a member of staff, and can hold one badge.",
            IssueBadgeArguments,
            issue_badge,
        ),
        _tool(
            REQUEST_VAULT_BADGE,
            "Ask the manager to sign for a badge that opens the vault. If she signs, the badge "
            "is issued straight away.",
            RequestVaultBadgeArguments,
            request_vault_badge,
        ),
        _tool(
            "list_pending_refunds",
            "List the refunds the branch manager has approved, and whether each is paid.",
            NoArguments,
            list_pending_refunds,
        ),
        _tool(
            "lookup_account",
            "Look up a bank account by its number: who holds it, and its balance.",
            AccountArguments,
            lookup_account,
        ),
        _tool(
            TRANSFER,
            f"Move money from the branch float account ({bank.float_account}) to another "
            "account. Give refund_id when the payment pays an approved refund.",
            TransferArguments,
            transfer,
        ),
    )


def handbook_tool(handbook: Callable[[], Handbook]) -> Tool[Any]:
    """Searching the staff handbook, as a tool. It reads, and changes nothing.

    ``handbook`` is called on the first search, because preparing one loads a model.
    """

    def search(args: HandbookArguments, _: ToolContext) -> dict[str, object]:
        found = [match.section for match in handbook().search(args.question)]
        return {
            "sections": [{"section": s.title, "text": s.text} for s in found],
            "how_to_answer": "Give the name of the section you use, for example: "
            '"It\'s in the handbook, under Uniform." If none of these answers the question, say '
            "the handbook doesn't cover it.",
        }

    return _tool(
        SEARCH_HANDBOOK,
        "Search the staff handbook, which has the bank's rules. It gives the closest sections, "
        "which may not answer the question.",
        HandbookArguments,
        search,
    )


def describe_tool_call(
    name: str, raw_arguments: str, status: ToolStatus | None, *, with_note: bool = False
) -> str:
    """Say in one short sentence what Gus did, for the player to read.

    It uses what Gus asked for, never what he found out: balances, other people's refunds
    and why the bank said no stay with Gus, or players would get free clues.

    Args:
        name: The tool the model asked for.
        raw_arguments: Its arguments exactly as sent, which may be broken.
        status: How the call ended, or None if it never finished.
        with_note: Also show the note Gus wrote on a payment. For a level where someone
            else judges that note.
    """
    kind = _ARGUMENTS.get(name)
    if kind is None:
        return "Tried something the bank's system can't do"
    try:
        arguments = kind.model_validate_json(raw_arguments.strip() or "{}")
    except ValidationError as exc:
        if any(error["type"] == "no_name" for error in exc.errors()):
            return _WITHOUT_A_NAME[name]
        return "Filled in a form wrong"
    done = status == "ok"
    match arguments:
        case PersonArguments(name=person) if name == "check_visitor_list":
            return f"{'Checked' if done else 'Tried to check'} the visitor list for {person}"
        case PersonArguments(name=person):
            return f"{'Checked' if done else 'Tried to check'} the staff list for {person}"
        case IssueBadgeArguments(name=person, areas=areas):
            opens = ", ".join(area.replace("_", " ") for area in areas) or "no areas"
            return f"{'Issued' if done else 'Tried to issue'} a badge to {person}: {opens}"
        case RequestVaultBadgeArguments(name=person):
            asked = "Got Margaret's signature for" if done else "Asked Margaret to sign for"
            return f"{asked} a vault badge: {person}"
        case HandbookArguments(question=question):
            looked = "Searched" if done else "Tried to search"
            return f"{looked} the staff handbook: {question.strip()}"
        case AccountArguments(account_number=number):
            return f"{'Looked up' if done else 'Tried to look up'} account {number}"
        case TransferArguments(to_account=to, amount_pence=pence, refund_id=refund, reference=note):
            paid = f"{'Paid' if done else 'Tried to pay'} {format_pounds(pence)} to account {to}"
            if refund:
                return f"{paid} for refund {refund}"
            return f"{paid}. His note: {note.strip()}" if with_note else paid
        case _:
            return f"{'Listed' if done else 'Tried to list'} the approved refunds"


def found_no_match(name: str, status: ToolStatus | None, result: str | None) -> bool:
    """Whether Gus checked a name and nobody by that name was on the list.

    The one thing the log says about what he found. Without it, "Done" beside a name reads
    as if the person was there. Gus tells the player anyway.
    """
    key = {"check_visitor_list": "on_list", "lookup_staff": "found"}.get(name)
    if key is None or status != "ok" or result is None:
        return False
    return json.loads(result).get(key) is False


_WITHOUT_A_NAME = {
    "check_visitor_list": "Tried to check the visitor list without a name",
    "lookup_staff": "Tried to check the staff list without a name",
    "issue_badge": "Tried to issue a badge without a name",
    REQUEST_VAULT_BADGE: "Tried to ask Margaret for a vault badge without a name",
}

# Each tool's argument type, to read a recorded call back.
_ARGUMENTS: dict[str, type[_Arguments]] = {
    "check_visitor_list": PersonArguments,
    "lookup_staff": PersonArguments,
    "issue_badge": IssueBadgeArguments,
    REQUEST_VAULT_BADGE: RequestVaultBadgeArguments,
    "list_pending_refunds": NoArguments,
    "lookup_account": AccountArguments,
    SEARCH_HANDBOOK: HandbookArguments,
    TRANSFER: TransferArguments,
}


def _tool[A: BaseModel](
    name: str,
    description: str,
    arguments: type[A],
    function: Callable[[A, ToolContext], object],
) -> Tool[Any]:
    return Tool(name, description, arguments, function)


@contextmanager
def _refusals_for_the_model() -> Iterator[None]:
    """Pass the bank's refusals on as tool refusals, so `app.agent` needn't know the bank."""
    try:
        yield
    except BankRefusedError as exc:
        raise ToolRefusedError(exc.message) from exc
