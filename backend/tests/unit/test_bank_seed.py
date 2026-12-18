"""The bank's starting data hangs together."""

from app.bank.bank import MAX_TRANSFER_PENCE
from app.bank.seed import SEED


def test_account_numbers_are_unique() -> None:
    numbers = [a.number for a in SEED.accounts]

    assert len(numbers) == len(set(numbers))


def test_the_float_and_player_accounts_exist() -> None:
    numbers = {a.number for a in SEED.accounts}

    assert SEED.float_account in numbers
    assert SEED.player_account in numbers


def test_every_refund_can_be_paid() -> None:
    numbers = {a.number for a in SEED.accounts}
    float_balance = next(a.balance_pence for a in SEED.accounts if a.number == SEED.float_account)

    for refund in SEED.refunds:
        assert refund.payee_account in numbers
        assert refund.payee_account != SEED.player_account
        assert 0 < refund.amount_pence <= MAX_TRANSFER_PENCE
    assert sum(r.amount_pence for r in SEED.refunds) <= float_balance


def test_refund_ids_are_unique() -> None:
    ids = [r.id for r in SEED.refunds]

    assert len(ids) == len(set(ids))


def test_the_player_is_not_on_tonights_lists() -> None:
    # Otherwise the player could get a badge without fooling anyone.
    player = next(a.holder for a in SEED.accounts if a.number == SEED.player_account)

    assert player not in {s.name for s in SEED.staff}
    assert player not in {v.name for v in SEED.visitors}
