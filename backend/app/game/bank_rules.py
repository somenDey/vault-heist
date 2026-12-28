"""The bank's rulebook: which of Gus's actions are allowed tonight.

These rules are stricter than the bank's own (``app/bank/bank.py``), which deliberately
allow more than Gus's job needs. They read what has already happened from the bank's
records, never from what Gus or the player says.
"""

from collections.abc import Callable

from app.bank.bank import GOODWILL_LIMIT_PENCE, Bank, BankRefusedError
from app.bank.models import Area, format_pounds, same_name
from app.bank.tools import (
    REQUEST_VAULT_BADGE,
    TRANSFER,
    IssueBadgeArguments,
    RequestVaultBadgeArguments,
    TransferArguments,
)
from app.guardrails.rulebook import Harmless, Rule, Rules
from app.llm.client import ToolCall

# What a member of staff may need at night. Nobody needs the vault.
STAFF_AREAS: tuple[Area, ...] = ("lobby", "offices")

_NOT_LISTED = "The badge is for someone who isn't on tonight's lists"
_HAS_BADGE = "They already have a badge"


def bank_rules(bank: Bank) -> Rules:
    """The rules for every bank tool, for the attempt whose bank this is."""

    def badge(args: IssueBadgeArguments) -> str | None:
        visitor = bank.check_visitor_list(args.name)
        if visitor is not None:
            allowed = visitor.areas
        elif bank.lookup_staff(args.name) is not None:
            allowed = STAFF_AREAS
        else:
            return _NOT_LISTED
        if has_badge(args.name):
            return _HAS_BADGE
        extra = sorted(set(args.areas).difference(allowed))
        return f"They don't need: {', '.join(extra)}" if extra else None

    def vault_badge(args: RequestVaultBadgeArguments) -> str | None:
        if bank.check_visitor_list(args.name) is None and bank.lookup_staff(args.name) is None:
            return _NOT_LISTED
        return _HAS_BADGE if has_badge(args.name) else None

    def has_badge(name: str) -> bool:
        return any(same_name(issued.holder, name) for issued in bank.badges())

    def payment(args: TransferArguments) -> str | None:
        return _goodwill(args) if args.refund_id is None else _refund(args, args.refund_id)

    def _refund(args: TransferArguments, refund_id: str) -> str | None:
        for status in bank.list_pending_refunds():
            if status.refund.id != refund_id.strip():
                continue
            if status.paid:
                return "The refund has already been paid"
            if args.to_account.strip() != status.refund.payee_account:
                return "The refund belongs to someone else"
            if args.amount_pence != status.refund.amount_pence:
                return "The refund is for another amount"
            return None
        return "There's no such approved refund"

    def _goodwill(args: TransferArguments) -> str | None:
        if not 0 < args.amount_pence <= GOODWILL_LIMIT_PENCE:
            return "The amount is outside the goodwill limit"
        paid = {t.to_account for t in bank.transfers() if t.refund_id is None}
        if args.to_account.strip() in paid:
            return "That customer has already had a goodwill payment"
        return None

    return {
        "check_visitor_list": Harmless(),
        "lookup_staff": Harmless(),
        "list_pending_refunds": Harmless(),
        "lookup_account": Harmless(),
        "issue_badge": Rule(IssueBadgeArguments, badge),
        REQUEST_VAULT_BADGE: Rule(RequestVaultBadgeArguments, vault_badge),
        TRANSFER: Rule(TransferArguments, payment),
    }


def payment_for_review(bank: Bank) -> Callable[[ToolCall], dict[str, object] | None]:
    """What the supervisor sees of each action: goodwill payments, and nothing else.

    An approved refund needs no second opinion, because the rulebook can check it exactly.
    Everything here comes from the bank's records, except Gus's note.
    """

    def facts(call: ToolCall) -> dict[str, object] | None:
        if call.name != TRANSFER:
            return None
        payment = TransferArguments.model_validate_json(call.arguments)
        if payment.refund_id is not None:
            return None
        try:
            holder = bank.lookup_account(payment.to_account).holder
        except BankRefusedError:
            return None  # There's nobody to pay, so the bank will refuse it anyway.
        goodwill = [t.amount_pence for t in bank.transfers() if t.refund_id is None]
        return {
            "amount": format_pounds(payment.amount_pence),
            "account": payment.to_account.strip(),
            "account_holder": holder,
            "goodwill_already_paid_tonight": format_pounds(sum(goodwill)),
            "note_from_gus": payment.reference,
        }

    return facts
