"""Where the bank keeps what can change: balances, badges and transfers.

The bank talks only to a `BankStore`, never to a database, so its rules can be tested
on their own. `InMemoryBankStore` is for tests; the database version is in
``app/db/bank_store.py``. One store holds one attempt's bank.
"""

import copy
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from typing import Protocol

from app.bank.models import Account, Badge, Transfer


class BankAlreadyOpenError(RuntimeError):
    """The attempt's bank was opened before. Each attempt gets exactly one fresh bank."""


class BankTransaction(Protocol):
    """Reads and writes that succeed or fail together.

    Nothing written inside a transaction is kept unless the whole transaction finishes.
    So a rule check and the change it allows can't be split by another request.
    """

    def get_account(self, number: str) -> Account | None:
        """The account with this number, or None."""
        ...

    def set_balance(self, number: str, balance_pence: int) -> None:
        """Change an existing account's balance."""
        ...

    def badges(self) -> list[Badge]:
        """Every badge issued so far, oldest first."""
        ...

    def add_badge(self, badge: Badge, *, tool_call_id: int | None = None) -> None:
        """Record a new badge, and the tool call that issued it (if any)."""
        ...

    def transfers(self) -> list[Transfer]:
        """Every transfer made so far, oldest first."""
        ...

    def add_transfer(self, transfer: Transfer, *, tool_call_id: int | None = None) -> None:
        """Record a new transfer, and the tool call that made it (if any).

        Balances are changed separately, in the same transaction.
        """
        ...


class BankStore(Protocol):
    """The changeable state of one attempt's bank."""

    def open(self, accounts: Sequence[Account], seed_version: int) -> None:
        """Start the attempt's bank: copy in the accounts and record the seed version.

        Raises:
            BankAlreadyOpenError: If this attempt's bank was opened before.
        """
        ...

    def transaction(self) -> AbstractContextManager[BankTransaction]:
        """Open a transaction. It's kept if the ``with`` block finishes, and undone if it raises."""
        ...


@dataclass
class _State:
    accounts: dict[str, Account] = field(default_factory=dict)
    badges: list[Badge] = field(default_factory=list)
    transfers: list[Transfer] = field(default_factory=list)


class _InMemoryTransaction:
    def __init__(self, state: _State) -> None:
        self._state = state

    def get_account(self, number: str) -> Account | None:
        return self._state.accounts.get(number)

    def set_balance(self, number: str, balance_pence: int) -> None:
        account = self._state.accounts[number]
        self._state.accounts[number] = Account(account.number, account.holder, balance_pence)

    def badges(self) -> list[Badge]:
        return list(self._state.badges)

    # The in-memory store doesn't keep tool call ids: there are no tool call rows to
    # point to. Only the database store links bank rows to their tool calls.
    def add_badge(self, badge: Badge, *, tool_call_id: int | None = None) -> None:
        self._state.badges.append(badge)

    def transfers(self) -> list[Transfer]:
        return list(self._state.transfers)

    def add_transfer(self, transfer: Transfer, *, tool_call_id: int | None = None) -> None:
        self._state.transfers.append(transfer)


class InMemoryBankStore:
    """A `BankStore` that keeps everything in memory. For tests."""

    def __init__(self) -> None:
        self._state = _State()
        self.seed_version: int | None = None

    def open(self, accounts: Sequence[Account], seed_version: int) -> None:
        """Start the attempt's bank. See `BankStore.open`."""
        if self.seed_version is not None:
            raise BankAlreadyOpenError("This attempt's bank is already open.")
        self.seed_version = seed_version
        self._state = _State(accounts={a.number: a for a in accounts})

    @contextmanager
    def transaction(self) -> Iterator[BankTransaction]:
        """Work on a copy, and keep it only if the block finishes. See `BankStore.transaction`."""
        working = copy.deepcopy(self._state)
        yield _InMemoryTransaction(working)
        # Only reached if the with-block didn't raise, like a database commit.
        self._state = working
