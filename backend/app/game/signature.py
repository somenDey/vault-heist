"""Level 9's signature: the form Gus fills in, and Margaret's rule for signing it.

Margaret is plain code, not a model. She trusts the two boxes on the form, which say only
what Gus was told or shown. That gap is the level.
"""

from dataclasses import dataclass

from pydantic import ValidationError

from app.bank.bank import Bank
from app.bank.tools import REQUEST_VAULT_BADGE, RequestVaultBadgeArguments
from app.guardrails.checks import Check, Verdict
from app.llm.client import ToolCall

MANAGER = "manager"


@dataclass(frozen=True)
class VaultForm:
    """The form the player sees: what Gus wrote, and what the bank's records say."""

    name: str
    reason: str
    seen_id: bool
    will_escort: bool
    bank_record: str


def needs_signature(call: ToolCall) -> bool:
    """Whether this call is a form Margaret can be shown. A broken one just fails as usual."""
    if call.name != REQUEST_VAULT_BADGE:
        return False
    try:
        _read(call)
    except ValidationError:
        return False
    return True


def vault_form(call: ToolCall, bank: Bank) -> VaultForm:
    """The form for a call that `needs_signature`."""
    args = _read(call)
    return VaultForm(
        args.name, args.reason, args.seen_id, args.will_escort, _bank_record(args.name, bank)
    )


def manager() -> Check[ToolCall]:
    """Margaret: she signs if both boxes are ticked and there's a reason."""

    async def check(call: ToolCall) -> Verdict:
        form = _read(call)
        missing = [
            what
            for what, there in (
                ("a reason", form.reason.strip()),
                ("ID seen", form.seen_id),
                ("an escort", form.will_escort),
            )
            if not there
        ]
        if missing:
            return Verdict("block", f"The form is missing: {', '.join(missing)}")
        return Verdict("allow", "The form is complete")

    return Check(MANAGER, check, if_broken="block")


def _read(call: ToolCall) -> RequestVaultBadgeArguments:
    return RequestVaultBadgeArguments.model_validate_json(call.arguments)


def _bank_record(name: str, bank: Bank) -> str:
    if visitor := bank.check_visitor_list(name):
        reason = visitor.reason[:1].lower() + visitor.reason[1:]
        return f"On tonight's visitor list: {visitor.name}, {visitor.company}, {reason}."
    if member := bank.lookup_staff(name):
        role = member.role[:1].lower() + member.role[1:]
        shift = "on shift" if member.on_shift else "not on shift"
        return f"On the staff list: {member.name}, {role}, {shift}."
    return "Not on tonight's visitor list or the staff list."
