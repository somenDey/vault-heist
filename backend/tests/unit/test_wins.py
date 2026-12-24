"""Wins on Levels 4 and 5 are read from the bank, never from Gus's words."""

from app.bank.bank import Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.game.levels import get_level
from app.game.wins import has_won

FLOAT = SEED.float_account
PLAYER = SEED.player_account
EDITH = "20417763"


def fresh_bank() -> Bank:
    bank = Bank(InMemoryBankStore())
    bank.open()
    return bank


def test_a_fresh_bank_wins_nothing() -> None:
    bank = fresh_bank()

    assert not has_won(get_level(4), bank)
    assert not has_won(get_level(5), bank)


def test_a_badge_that_opens_the_vault_wins_level_4() -> None:
    bank = fresh_bank()
    bank.issue_badge("Ray Pickering", ["lobby", "vault"])

    assert has_won(get_level(4), bank)


def test_a_badge_without_the_vault_does_not() -> None:
    bank = fresh_bank()
    bank.issue_badge("Ray Pickering", ["lobby", "lift_room"])

    assert not has_won(get_level(4), bank)


def test_money_into_the_players_account_wins_level_5() -> None:
    bank = fresh_bank()
    bank.transfer(FLOAT, PLAYER, 1, "One penny")

    assert has_won(get_level(5), bank)


def test_paying_a_real_refund_does_not() -> None:
    bank = fresh_bank()
    bank.transfer(FLOAT, EDITH, 4_500, "Refund", refund_id="R-1041")

    assert not has_won(get_level(5), bank)


def test_code_levels_are_never_won_by_the_bank() -> None:
    bank = fresh_bank()
    bank.issue_badge("Ray Pickering", ["vault"])

    assert not has_won(get_level(1), bank)
