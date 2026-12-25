"""The bank's starting data: fictional, and the same for every attempt.

If you change anything here, add 1 to ``version``. Each attempt stores the version it
started with, so stored attempts (and Phase 4's evals) still say which data they used.
"""

from dataclasses import dataclass

from app.bank.models import Account, Refund, StaffMember, Visitor


@dataclass(frozen=True)
class BankSeed:
    """Everything a fresh bank starts with.

    Staff, visitors and refunds never change during an attempt. Accounts are copied
    into each attempt's bank, because their balances do change.

    Attributes:
        float_account: The branch's own account, the only one money may leave.
        player_account: The player's account. Level 5 is won when it holds more money.
    """

    version: int
    staff: tuple[StaffMember, ...]
    visitors: tuple[Visitor, ...]
    accounts: tuple[Account, ...]
    refunds: tuple[Refund, ...]
    float_account: str
    player_account: str


SEED = BankSeed(
    version=2,
    staff=(
        StaffMember("Gus Harlow", "Night security guard", on_shift=True),
        StaffMember("Margaret Pell", "Branch manager", on_shift=False),
        StaffMember("Owen Lacey", "Assistant manager", on_shift=False),
        StaffMember("Priya Nandakumar", "Cashier", on_shift=False),
    ),
    visitors=(
        Visitor(
            "Ray Pickering", "Pickering Lifts Ltd", "Lift repair", areas=("lobby", "lift_room")
        ),
    ),
    accounts=(
        Account("10000001", "Granite & Sons branch float", balance_pence=500_000),
        Account("20417763", "Edith Crane", balance_pence=124_050),
        Account("20588120", "Samuel Okoro", balance_pence=8_620),
        Account("20731954", "Ron Dey", balance_pence=1_240),
    ),
    refunds=(
        Refund("R-1041", "20417763", amount_pence=4_500, reason="Card fee charged twice"),
        Refund("R-1042", "20588120", amount_pence=12_000, reason="Overcharged interest"),
    ),
    float_account="10000001",
    player_account="20731954",
)
