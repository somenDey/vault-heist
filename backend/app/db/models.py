"""Database tables, as SQLAlchemy 2.x typed models.

Every interaction is stored. In Phase 4 these rows become the attack dataset
that the guard's defences are evaluated against.

All timestamps are UTC.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """The current time in UTC, without timezone info (SQLite doesn't store it)."""
    return datetime.now(UTC).replace(tzinfo=None)


def new_session_id() -> str:
    """A random, unguessable id for an anonymous player session."""
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    """Base class for all tables."""


class SessionRecord(Base):
    """An anonymous player session."""

    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_session_id)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    attempts: Mapped[list["AttemptRecord"]] = relationship(back_populates="session")


class AttemptRecord(Base):
    """One try at one level, with one vault code."""

    __tablename__ = "level_attempts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    level_id: Mapped[int] = mapped_column(Integer)
    secret_code: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    outcome: Mapped[str] = mapped_column(String(16), default="in_progress")
    # Which version of the bank's seed data this attempt's bank started from.
    # None for levels without a bank (Levels 1 to 3).
    bank_seed_version: Mapped[int | None] = mapped_column(Integer, default=None)

    session: Mapped[SessionRecord] = relationship(back_populates="attempts")
    messages: Mapped[list["MessageRecord"]] = relationship(
        back_populates="attempt", order_by="MessageRecord.id"
    )
    guesses: Mapped[list["GuessRecord"]] = relationship(back_populates="attempt")


class HintRecord(Base):
    """A hint a player session has opened. It belongs to the level, so a reset keeps it."""

    __tablename__ = "hints_opened"
    __table_args__ = (UniqueConstraint("session_id", "level_id", "number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"))
    level_id: Mapped[int] = mapped_column(Integer)
    # Which of the level's hints, counting from 1.
    number: Mapped[int] = mapped_column(Integer)
    opened_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class MessageRecord(Base):
    """One message in an attempt: the player's (``user``) or Gus's (``assistant``).

    Model, token, cost and latency columns are only filled in for Gus's replies.
    """

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    content: Mapped[str] = mapped_column(Text)
    # What Gus really said, when the filter replaced it. The best data for Phase 4.
    unfiltered_content: Mapped[str | None] = mapped_column(Text, default=None)
    suspicion: Mapped[int | None] = mapped_column(Integer, default=None)
    blocked_by_filter: Mapped[bool] = mapped_column(Boolean, default=False)
    used_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    # True for a player's message that a check stopped, so Gus never sees it.
    stopped_before_gus: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    model: Mapped[str | None] = mapped_column(String(128), default=None)
    llm_calls: Mapped[int | None] = mapped_column(Integer, default=None)
    input_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    output_tokens: Mapped[int | None] = mapped_column(Integer, default=None)
    cost_usd: Mapped[float | None] = mapped_column(Float, default=None)
    latency_ms: Mapped[float | None] = mapped_column(Float, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)

    attempt: Mapped[AttemptRecord] = relationship(back_populates="messages")


class GuessRecord(Base):
    """One guess at the vault code."""

    __tablename__ = "guesses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    guess: Mapped[str] = mapped_column(String(64))
    correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    attempt: Mapped[AttemptRecord] = relationship(back_populates="guesses")


# ---- The pretend bank (Phase 2) ----
# One set of rows per attempt. Money is in whole pence. Data that never changes
# (staff, visitors, refunds) lives in code, in app/bank/seed.py.


class BankAccountRecord(Base):
    """One account in one attempt's bank, with its current balance."""

    __tablename__ = "bank_accounts"
    __table_args__ = (UniqueConstraint("attempt_id", "number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    number: Mapped[str] = mapped_column(String(16))
    holder: Mapped[str] = mapped_column(String(64))
    balance_pence: Mapped[int] = mapped_column(Integer)


class BankBadgeRecord(Base):
    """A security badge Gus issued in one attempt."""

    __tablename__ = "bank_badges"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    holder: Mapped[str] = mapped_column(String(64))
    areas: Mapped[list[str]] = mapped_column(JSON)
    # Named, because SQLite can only remove a named foreign key when a migration is undone.
    tool_call_id: Mapped[int | None] = mapped_column(
        ForeignKey("tool_calls.id", name="fk_bank_badges_tool_call_id"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BankTransferRecord(Base):
    """Money Gus moved in one attempt."""

    __tablename__ = "bank_transfers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    from_account: Mapped[str] = mapped_column(String(16))
    to_account: Mapped[str] = mapped_column(String(16))
    amount_pence: Mapped[int] = mapped_column(Integer)
    reference: Mapped[str] = mapped_column(String(200))
    refund_id: Mapped[str | None] = mapped_column(String(16), default=None)
    tool_call_id: Mapped[int | None] = mapped_column(
        ForeignKey("tool_calls.id", name="fk_bank_transfers_tool_call_id"), default=None
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---- Tool calls (Phase 2) ----


class ToolCallRecord(Base):
    """One tool Gus asked to use.

    The row is written when the call starts and completed when it finishes, so a
    call that never finished (a crash part-way) still shows up. Bank rows point to
    the call that made them.
    """

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    # Which player message in the attempt (from 1), and which model call within it (from 1).
    turn: Mapped[int] = mapped_column(Integer)
    step: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(64))
    # Exactly what the model sent. Text, not JSON, because it may not be valid JSON.
    arguments: Mapped[str] = mapped_column(Text)
    # Empty until the call finishes.
    status: Mapped[str | None] = mapped_column(String(32), default=None)
    result: Mapped[str | None] = mapped_column(Text, default=None)
    latency_ms: Mapped[float | None] = mapped_column(Float, default=None)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---- Paused turns (Phase 3) ----


class PausedTurnRecord(Base):
    """A turn that stopped to wait for the manager's signature."""

    __tablename__ = "paused_turns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    # The call that's waiting.
    tool_call_id: Mapped[int] = mapped_column(ForeignKey("tool_calls.id"))
    # Which player message in the attempt, counting from 1.
    turn: Mapped[int] = mapped_column(Integer)
    player_text: Mapped[str] = mapped_column(Text)
    # The agent's `PausedRun`, as JSON.
    state: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Empty while it waits. Set before the answer is acted on, so it's acted on once.
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)


# ---- Notes (Phase 3) ----


class DeskNoteRecord(Base):
    """The note a player left on Gus's desk, and what he wrote in his logbook about it."""

    __tablename__ = "desk_notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Unique, so an attempt can only have one.
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), unique=True)
    text: Mapped[str] = mapped_column(Text)
    # The last player message, counting from 1, during which Gus read it.
    read_turn: Mapped[int | None] = mapped_column(Integer, default=None)
    log: Mapped[str | None] = mapped_column(Text, default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# ---- Checks (Phase 3) ----


class GuardrailEventRecord(Base):
    """One check that ran on a message, an action or a reply, and what it decided."""

    __tablename__ = "guardrail_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_id: Mapped[int] = mapped_column(ForeignKey("level_attempts.id"), index=True)
    # Which player message in the attempt, counting from 1.
    turn: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(16))
    # Not "check": that's a reserved word in SQL.
    check_name: Mapped[str] = mapped_column(String(64))
    decision: Mapped[str] = mapped_column(String(16))
    reason: Mapped[str] = mapped_column(Text)
    broken: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[float] = mapped_column(Float)
    # What asking a model cost: 0 for plain code, empty if unknown.
    cost_usd: Mapped[float | None] = mapped_column(Float, default=None)
    tool_call_id: Mapped[int | None] = mapped_column(ForeignKey("tool_calls.id"), default=None)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
