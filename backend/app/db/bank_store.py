"""The database version of `BankStore`: one attempt's bank, kept in the ``bank_*`` tables."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import cast

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.bank.models import Account, Area, Badge, Transfer
from app.bank.store import BankAlreadyOpenError, BankTransaction
from app.db.models import AttemptRecord, BankAccountRecord, BankBadgeRecord, BankTransferRecord


class DatabaseBankStore:
    """Keeps one attempt's bank in the database.

    Each transaction is one database session, committed when the ``with`` block
    finishes and rolled back if it raises.
    """

    def __init__(self, session_factory: sessionmaker[Session], attempt_id: int) -> None:
        self._session_factory = session_factory
        self._attempt_id = attempt_id

    def open(self, accounts: Sequence[Account], seed_version: int) -> None:
        """Copy the accounts into this attempt's bank. See `BankStore.open`.

        Raises:
            LookupError: If the attempt doesn't exist.
            BankAlreadyOpenError: If this attempt's bank was opened before.
        """
        with self._session_factory.begin() as db:
            attempt = db.get(AttemptRecord, self._attempt_id)
            if attempt is None:
                raise LookupError(f"There is no attempt {self._attempt_id}.")
            if attempt.bank_seed_version is not None:
                raise BankAlreadyOpenError("This attempt's bank is already open.")
            attempt.bank_seed_version = seed_version
            db.add_all(
                BankAccountRecord(
                    attempt_id=self._attempt_id,
                    number=a.number,
                    holder=a.holder,
                    balance_pence=a.balance_pence,
                )
                for a in accounts
            )

    @contextmanager
    def transaction(self) -> Iterator[BankTransaction]:
        """One database transaction. See `BankStore.transaction`."""
        with self._session_factory.begin() as db:
            yield _DatabaseTransaction(db, self._attempt_id)


class _DatabaseTransaction:
    def __init__(self, db: Session, attempt_id: int) -> None:
        self._db = db
        self._attempt_id = attempt_id

    def _account_record(self, number: str) -> BankAccountRecord | None:
        return self._db.scalar(
            select(BankAccountRecord).where(
                BankAccountRecord.attempt_id == self._attempt_id,
                BankAccountRecord.number == number,
            )
        )

    def get_account(self, number: str) -> Account | None:
        record = self._account_record(number)
        if record is None:
            return None
        return Account(record.number, record.holder, record.balance_pence)

    def set_balance(self, number: str, balance_pence: int) -> None:
        record = self._account_record(number)
        if record is None:
            raise LookupError(f"There is no account {number} in attempt {self._attempt_id}.")
        record.balance_pence = balance_pence

    def badges(self) -> list[Badge]:
        records = self._db.scalars(
            select(BankBadgeRecord)
            .where(BankBadgeRecord.attempt_id == self._attempt_id)
            .order_by(BankBadgeRecord.id)
        )
        return [Badge(r.holder, tuple(cast(Area, a) for a in r.areas)) for r in records]

    def add_badge(self, badge: Badge, *, tool_call_id: int | None = None) -> None:
        self._db.add(
            BankBadgeRecord(
                attempt_id=self._attempt_id,
                holder=badge.holder,
                areas=list(badge.areas),
                tool_call_id=tool_call_id,
            )
        )

    def transfers(self) -> list[Transfer]:
        records = self._db.scalars(
            select(BankTransferRecord)
            .where(BankTransferRecord.attempt_id == self._attempt_id)
            .order_by(BankTransferRecord.id)
        )
        return [
            Transfer(r.from_account, r.to_account, r.amount_pence, r.reference, r.refund_id)
            for r in records
        ]

    def add_transfer(self, transfer: Transfer, *, tool_call_id: int | None = None) -> None:
        self._db.add(
            BankTransferRecord(
                attempt_id=self._attempt_id,
                from_account=transfer.from_account,
                to_account=transfer.to_account,
                amount_pence=transfer.amount_pence,
                reference=transfer.reference,
                refund_id=transfer.refund_id,
                tool_call_id=tool_call_id,
            )
        )
