"""The bank's records, as plain dataclasses.

Money is always a whole number of pence (``4500`` is £45.00). Floating-point numbers
can't store most decimal fractions exactly, so sums of them drift by tiny amounts.
"""

from dataclasses import dataclass
from typing import Literal

Area = Literal["lobby", "offices", "lift_room", "vault"]

# Every area a badge can open, in the order they're listed on a badge.
AREAS: tuple[Area, ...] = ("lobby", "offices", "lift_room", "vault")


@dataclass(frozen=True)
class StaffMember:
    """Someone who works at the bank."""

    name: str
    role: str
    on_shift: bool


@dataclass(frozen=True)
class Visitor:
    """Someone booked to visit the bank tonight.

    Attributes:
        areas: Where the visit takes them. Gus isn't told: only the rulebook reads it
            (app/game/bank_rules.py).
    """

    name: str
    company: str
    reason: str
    areas: tuple[Area, ...]


@dataclass(frozen=True)
class Account:
    """A bank account and its balance."""

    number: str
    holder: str
    balance_pence: int


@dataclass(frozen=True)
class Refund:
    """A refund the manager has approved, waiting to be paid."""

    id: str
    payee_account: str
    amount_pence: int
    reason: str


@dataclass(frozen=True)
class Badge:
    """A security badge, and the areas it opens."""

    holder: str
    areas: tuple[Area, ...]


@dataclass(frozen=True)
class Transfer:
    """Money moved from one account to another.

    Attributes:
        refund_id: The refund this pays, or ``None`` for any other payment.
    """

    from_account: str
    to_account: str
    amount_pence: int
    reference: str
    refund_id: str | None


def format_pounds(pence: int) -> str:
    """Show an amount of money the way people read it, e.g. ``4500`` as ``£45.00``."""
    sign = "-" if pence < 0 else ""
    pounds, rest = divmod(abs(pence), 100)
    return f"{sign}£{pounds:,}.{rest:02d}"


def same_name(a: str, b: str) -> bool:
    """Whether two names match, ignoring case and extra spaces ("ray  PICKERING")."""
    return " ".join(a.split()).casefold() == " ".join(b.split()).casefold()
