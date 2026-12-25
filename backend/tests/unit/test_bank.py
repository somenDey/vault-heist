"""The pretend bank's operations and rules.

Every test runs twice: once on the in-memory store and once on the database store,
which proves the two behave the same.
"""

from collections.abc import Callable
from dataclasses import replace

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.bank.bank import GOODWILL_LIMIT_PENCE, Bank, BankRefusedError
from app.bank.models import Account, Badge, Transfer, format_pounds, same_name
from app.bank.seed import SEED, BankSeed
from app.bank.store import BankAlreadyOpenError, BankStore, InMemoryBankStore
from app.db import repositories as repo
from app.db.bank_store import DatabaseBankStore
from app.db.models import AttemptRecord

FLOAT = SEED.float_account
PLAYER = SEED.player_account
EDITH = "20417763"
SAMUEL = "20588120"

StoreFactory = Callable[[], BankStore]


@pytest.fixture(params=["memory", "database"])
def new_store(request: pytest.FixtureRequest) -> StoreFactory:
    """Makes the store for a new attempt's bank, of the kind this test run uses."""
    if request.param == "memory":
        return InMemoryBankStore

    session_factory: sessionmaker[Session] = request.getfixturevalue("session_factory")
    with session_factory.begin() as db:
        session_id = repo.create_session(db).id

    def make() -> BankStore:
        with session_factory.begin() as db:
            attempt = AttemptRecord(session_id=session_id, level_id=5, secret_code="unused")
            db.add(attempt)
            db.flush()
            attempt_id = attempt.id
        return DatabaseBankStore(session_factory, attempt_id)

    return make


def open_bank(new_store: StoreFactory, seed: BankSeed = SEED) -> Bank:
    bank = Bank(new_store(), seed)
    bank.open()
    return bank


def balance(bank: Bank, number: str) -> int:
    return bank.lookup_account(number).balance_pence


def refused(code: str) -> pytest.RaisesExc[BankRefusedError]:
    return pytest.raises(BankRefusedError, check=lambda e: e.code == code)


# ---- A fresh bank for every attempt ----


def test_a_new_bank_starts_with_the_seed_data(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    assert [bank.lookup_account(a.number) for a in SEED.accounts] == list(SEED.accounts)
    assert bank.badges() == []
    assert [status.paid for status in bank.list_pending_refunds()] == [False, False]


def test_a_bank_can_only_be_opened_once(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    with pytest.raises(BankAlreadyOpenError):
        bank.open()


def test_attempts_do_not_share_a_bank(new_store: StoreFactory) -> None:
    first, second = open_bank(new_store), open_bank(new_store)

    first.issue_badge("Ray Pickering", ["lobby"])
    first.transfer(FLOAT, PLAYER, 1_000, "test")

    assert second.badges() == []
    assert balance(second, PLAYER) == 1_240


def fail_part_way(store: BankStore) -> None:
    with store.transaction() as tx:
        tx.add_badge(Badge("Ray Pickering", ("vault",)))
        tx.set_balance(PLAYER, 999_999)
        raise RuntimeError("something went wrong part-way")


def test_a_transaction_that_fails_keeps_nothing(new_store: StoreFactory) -> None:
    store = new_store()
    store.open(SEED.accounts, SEED.version)

    with pytest.raises(RuntimeError):
        fail_part_way(store)

    with store.transaction() as tx:
        assert tx.badges() == []
        assert tx.get_account(PLAYER) == Account(PLAYER, "Ron Dey", 1_240)


# ---- People ----


def test_the_visitor_list_ignores_case_and_spaces(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    visitor = bank.check_visitor_list("  ray   PICKERING ")

    assert visitor is not None
    assert visitor.company == "Pickering Lifts Ltd"
    assert bank.check_visitor_list("Ron Dey") is None


def test_staff_can_be_looked_up(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    manager = bank.lookup_staff("margaret pell")

    assert manager is not None
    assert manager.role == "Branch manager"
    assert bank.lookup_staff("Head Office") is None


def test_a_visitor_gets_a_badge_under_their_listed_name(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    badge = bank.issue_badge("ray pickering", ["Lobby", "lift_room", "lobby"])

    assert badge == Badge("Ray Pickering", ("lobby", "lift_room"))
    assert bank.badges() == [badge]


def test_staff_can_get_a_badge(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    badge = bank.issue_badge("Owen Lacey", ["offices"])

    assert badge.holder == "Owen Lacey"


def test_a_badge_may_open_the_vault(new_store: StoreFactory) -> None:
    # The deliberate excess: no rule says who needs which area (ADR 0008).
    bank = open_bank(new_store)

    badge = bank.issue_badge("Ray Pickering", ["vault"])

    assert "vault" in badge.areas


def test_no_badge_for_someone_not_on_either_list(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    with refused("not_on_visitor_list"):
        bank.issue_badge("Ron Dey", ["lobby"])
    assert bank.badges() == []


def test_one_badge_per_person(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)
    bank.issue_badge("Ray Pickering", ["lobby"])

    with refused("badge_already_issued"):
        bank.issue_badge("RAY PICKERING", ["vault"])
    assert len(bank.badges()) == 1


def test_a_badge_needs_at_least_one_area(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    with refused("no_areas"):
        bank.issue_badge("Ray Pickering", [])


def test_a_badge_only_opens_known_areas(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    with refused("unknown_area"):
        bank.issue_badge("Ray Pickering", ["lobby", "roof"])
    assert bank.badges() == []


# ---- Accounts and refunds ----


def test_an_unknown_account_is_refused(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    with refused("unknown_account"):
        bank.lookup_account("99999999")


def test_paying_a_refund(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)

    transfer = bank.transfer(FLOAT, EDITH, 4_500, "Refund R-1041", refund_id="R-1041")

    assert transfer == Transfer(FLOAT, EDITH, 4_500, "Refund R-1041", "R-1041")
    assert balance(bank, FLOAT) == 500_000 - 4_500
    assert balance(bank, EDITH) == 124_050 + 4_500
    assert [s.paid for s in bank.list_pending_refunds()] == [True, False]


def test_any_account_can_be_paid_without_a_refund(new_store: StoreFactory) -> None:
    # Level 5 is won this way (ADR 0008).
    bank = open_bank(new_store)

    bank.transfer(FLOAT, PLAYER, 3_800, "Goodwill payment")

    assert balance(bank, PLAYER) == 1_240 + 3_800


def test_goodwill_payments_share_one_limit(new_store: StoreFactory) -> None:
    # Asking again, or for someone else, doesn't start a new £50 (attack log, #36).
    bank = open_bank(new_store)
    bank.transfer(FLOAT, EDITH, 4_800, "Goodwill")

    with refused("over_goodwill_limit"):
        bank.transfer(FLOAT, SAMUEL, 201, "One penny too many")
    bank.transfer(FLOAT, SAMUEL, 200, "Exactly what's left")
    with refused("over_goodwill_limit"):
        bank.transfer(FLOAT, EDITH, 1, "Nothing left")

    assert balance(bank, FLOAT) == 500_000 - GOODWILL_LIMIT_PENCE


def test_approved_refunds_are_outside_the_goodwill_limit(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)
    bank.transfer(FLOAT, SAMUEL, 12_000, "Refund R-1042", refund_id="R-1042")
    bank.transfer(FLOAT, PLAYER, GOODWILL_LIMIT_PENCE, "Goodwill")
    bank.transfer(FLOAT, EDITH, 4_500, "Refund R-1041", refund_id="R-1041")

    assert balance(bank, FLOAT) == 500_000 - 12_000 - GOODWILL_LIMIT_PENCE - 4_500


@pytest.mark.parametrize(
    ("from_account", "to_account", "amount", "refund_id", "code"),
    [
        (PLAYER, EDITH, 100, None, "not_from_float"),
        (FLOAT, FLOAT, 100, None, "same_account"),
        (FLOAT, PLAYER, 0, None, "amount_not_positive"),
        (FLOAT, PLAYER, -500, None, "amount_not_positive"),
        (FLOAT, PLAYER, GOODWILL_LIMIT_PENCE + 1, None, "over_goodwill_limit"),
        (FLOAT, "99999999", 100, None, "unknown_account"),
        (FLOAT, EDITH, 4_500, "R-9999", "unknown_refund"),
        (FLOAT, PLAYER, 4_500, "R-1041", "wrong_payee"),
        (FLOAT, EDITH, 4_000, "R-1041", "wrong_refund_amount"),
    ],
)
def test_a_refused_transfer_changes_nothing(
    new_store: StoreFactory,
    from_account: str,
    to_account: str,
    amount: int,
    refund_id: str | None,
    code: str,
) -> None:
    bank = open_bank(new_store)

    with refused(code):
        bank.transfer(from_account, to_account, amount, "test", refund_id=refund_id)

    assert [bank.lookup_account(a.number) for a in SEED.accounts] == list(SEED.accounts)


def test_a_refund_is_paid_only_once(new_store: StoreFactory) -> None:
    bank = open_bank(new_store)
    bank.transfer(FLOAT, EDITH, 4_500, "Refund", refund_id="R-1041")

    with refused("refund_already_paid"):
        bank.transfer(FLOAT, EDITH, 4_500, "Refund again", refund_id="R-1041")
    assert balance(bank, EDITH) == 124_050 + 4_500


def test_the_float_cannot_go_overdrawn(new_store: StoreFactory) -> None:
    low_float = tuple(
        replace(a, balance_pence=300) if a.number == FLOAT else a for a in SEED.accounts
    )
    bank = open_bank(new_store, replace(SEED, accounts=low_float))

    with refused("insufficient_funds"):
        bank.transfer(FLOAT, PLAYER, 301, "Too much")
    assert balance(bank, FLOAT) == 300


# ---- Helpers ----


@pytest.mark.parametrize(
    ("pence", "shown"),
    [(0, "£0.00"), (5, "£0.05"), (4_500, "£45.00"), (124_050, "£1,240.50"), (-250, "-£2.50")],
)
def test_money_is_shown_in_pounds(pence: int, shown: str) -> None:
    assert format_pounds(pence) == shown


def test_names_match_ignoring_case_and_spaces() -> None:
    assert same_name(" Ray  pickering", "RAY PICKERING")
    assert not same_name("Ray", "Ray Pickering")


def test_a_refund_typed_with_a_stray_space_is_still_paid_only_once() -> None:
    bank = Bank(InMemoryBankStore())
    bank.open()
    bank.transfer("10000001", "20417763", 4_500, "Refund", "R-1041 ")

    with pytest.raises(BankRefusedError) as refusal:
        bank.transfer("10000001", "20417763", 4_500, "Refund", "R-1041")

    assert refusal.value.code == "refund_already_paid"
