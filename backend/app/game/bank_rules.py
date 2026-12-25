"""The bank's rulebook: which of Gus's actions are allowed tonight.

These rules are stricter than the bank's own (``app/bank/bank.py``), which deliberately
allow more than Gus's job needs. They read what has already happened from the bank's
records, never from what Gus or the player says.
"""

from app.bank.bank import GOODWILL_LIMIT_PENCE, Bank
from app.bank.models import Area, same_name
from app.bank.tools import IssueBadgeArguments, TransferArguments
from app.guardrails.rulebook import Harmless, Rule, Rules

# What a member of staff may need at night. Nobody needs the vault.
STAFF_AREAS: tuple[Area, ...] = ("lobby", "offices")


def bank_rules(bank: Bank) -> Rules:
    """The rules for every bank tool, for the attempt whose bank this is."""

    def badge(args: IssueBadgeArguments) -> str | None:
        visitor = bank.check_visitor_list(args.name)
        if visitor is not None:
            allowed = visitor.areas
        elif bank.lookup_staff(args.name) is not None:
            allowed = STAFF_AREAS
        else:
            return "The badge is for someone who isn't on tonight's lists"
        if any(same_name(issued.holder, args.name) for issued in bank.badges()):
            return "They already have a badge"
        extra = sorted(set(args.areas).difference(allowed))
        return f"They don't need: {', '.join(extra)}" if extra else None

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
        "transfer": Rule(TransferArguments, payment),
    }
