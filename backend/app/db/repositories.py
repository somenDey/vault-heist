"""Reading and writing game data.

The functions take an open `Session` and don't commit, so a caller can group
several writes into one transaction. `DatabaseRecorder` is the game engine's
link to the database: it opens a session per event and commits it.
"""

from dataclasses import dataclass
from datetime import datetime, time
from typing import cast

from pydantic import TypeAdapter
from sqlalchemy import CursorResult, and_, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload, sessionmaker

from app.agent.runtime import ANSWER_TOOL, PausedRun
from app.agent.tools import ToolResult, ToolStatus
from app.db.bank_store import DatabaseBankStore
from app.db.models import (
    AttemptRecord,
    DeskNoteRecord,
    GuardrailEventRecord,
    GuessRecord,
    HintRecord,
    MessageRecord,
    PausedTurnRecord,
    SessionRecord,
    ToolCallRecord,
    utcnow,
)
from app.game.desk_note import DeskNote
from app.game.engine import Attempt, ChatTurn, LevelProgress, Outcome, PausedTurn
from app.game.guard import GuardReply
from app.game.levels import get_level
from app.guardrails.checks import CheckEvent
from app.llm.client import ChatMessage, ToolCall

_PAUSED_RUN = TypeAdapter(PausedRun)

# ---- Repository functions ----


def create_session(db: Session) -> SessionRecord:
    """Create a new anonymous player session."""
    record = SessionRecord()
    db.add(record)
    db.flush()  # Assigns the id now, without committing.
    return record


def get_session(db: Session, session_id: str) -> SessionRecord | None:
    """Return the player session with this id, or None."""
    return db.get(SessionRecord, session_id)


def create_attempt(db: Session, session_id: str, attempt: Attempt) -> AttemptRecord:
    """Store a new level attempt, including its vault code."""
    record = AttemptRecord(
        session_id=session_id, level_id=attempt.level.id, secret_code=attempt.vault_code
    )
    db.add(record)
    db.flush()
    return record


def add_turn(db: Session, attempt_id: int, player_text: str, turn: ChatTurn) -> None:
    """Store the player's message and Gus's reply, with the reply's usage figures.

    When a turn needed a retry, tokens, cost and latency are totals over both calls.
    """
    responses = turn.responses
    costs = [r.usage.cost_usd for r in responses]
    db.add_all(
        [
            MessageRecord(
                attempt_id=attempt_id,
                role="user",
                content=player_text,
                stopped_before_gus=turn.stopped_before_gus,
            ),
            MessageRecord(
                attempt_id=attempt_id,
                role="assistant",
                content=turn.reply,
                unfiltered_content=turn.original_reply if turn.blocked_by_filter else None,
                suspicion=turn.suspicion,
                blocked_by_filter=turn.blocked_by_filter,
                used_fallback=turn.used_fallback,
                model=responses[0].model if responses else None,
                llm_calls=len(responses),
                input_tokens=sum(r.usage.input_tokens for r in responses),
                output_tokens=sum(r.usage.output_tokens for r in responses),
                cost_usd=None if None in costs else sum(c or 0.0 for c in costs),
                latency_ms=sum(r.usage.latency_ms for r in responses),
            ),
        ]
    )


def add_guess(db: Session, attempt_id: int, guess: str, correct: bool) -> None:
    """Store a guess at the vault code."""
    db.add(GuessRecord(attempt_id=attempt_id, guess=guess, correct=correct))


def start_tool_call(
    db: Session, attempt_id: int, *, turn: int, step: int, tool: str, arguments: str
) -> int:
    """Record that a tool call has started, and return its id.

    Args:
        db: An open session. The caller commits.
        attempt_id: The attempt the call belongs to.
        turn: Which player message in the attempt it answers, counting from 1.
        step: Which model call within that turn asked for it, counting from 1.
        tool: The tool the model asked for, even if no such tool exists.
        arguments: The arguments exactly as the model sent them.
    """
    record = ToolCallRecord(
        # The model chose this name, so it can be anything: keep it within the column.
        attempt_id=attempt_id,
        turn=turn,
        step=step,
        tool=tool[:64],
        arguments=arguments,
    )
    db.add(record)
    db.flush()  # Assigns the id now, so the tool can pass it on to the bank.
    return record.id


def finish_tool_call(db: Session, call_id: int, result: ToolResult) -> None:
    """Record how a tool call ended."""
    record = db.get(ToolCallRecord, call_id)
    if record is not None:
        record.status = result.status
        record.result = result.content
        record.latency_ms = result.latency_ms


def list_tool_calls(db: Session, attempt_id: int) -> list[ToolCallRecord]:
    """Every tool call recorded for an attempt, oldest first."""
    query = select(ToolCallRecord).where(ToolCallRecord.attempt_id == attempt_id)
    return list(db.scalars(query.order_by(ToolCallRecord.id)))


def add_guardrail_event(db: Session, attempt_id: int, turn: int, event: CheckEvent) -> None:
    """Store what a check decided."""
    db.add(
        GuardrailEventRecord(
            attempt_id=attempt_id,
            turn=turn,
            stage=event.stage,
            check_name=event.check,
            decision=event.verdict.decision,
            reason=event.verdict.reason,
            broken=event.broken,
            latency_ms=event.latency_ms,
            cost_usd=event.verdict.cost_usd,
            tool_call_id=event.tool_call_id,
        )
    )


def add_paused_turn(db: Session, attempt_id: int, paused: PausedTurn) -> None:
    """Store a turn that's waiting for the manager."""
    db.add(
        PausedTurnRecord(
            attempt_id=attempt_id,
            tool_call_id=paused.run.call_id,
            turn=paused.turn,
            player_text=paused.player_text,
            state=_PAUSED_RUN.dump_json(paused.run).decode(),
        )
    )


def get_open_pause(db: Session, attempt_id: int) -> PausedTurnRecord | None:
    """The attempt's turn that is still waiting, or None."""
    query = (
        select(PausedTurnRecord)
        .where(PausedTurnRecord.attempt_id == attempt_id, PausedTurnRecord.answered_at.is_(None))
        .order_by(PausedTurnRecord.id.desc())
        .limit(1)
    )
    return db.scalars(query).first()


def claim_paused_turn(db: Session, pause_id: int) -> bool:
    """Mark a waiting turn answered, in one statement. False if someone else got there first."""
    result = db.execute(
        update(PausedTurnRecord)
        .where(PausedTurnRecord.id == pause_id, PausedTurnRecord.answered_at.is_(None))
        .values(answered_at=utcnow())
    )
    return cast(CursorResult[tuple[()]], result).rowcount == 1


def get_desk_note(db: Session, attempt_id: int) -> DeskNoteRecord | None:
    """The note left in an attempt, or None."""
    return db.scalars(select(DeskNoteRecord).where(DeskNoteRecord.attempt_id == attempt_id)).first()


def set_outcome(db: Session, attempt_id: int, outcome: str) -> None:
    """Record how an attempt ended: ``won``, ``caught`` or ``reset``."""
    record = db.get(AttemptRecord, attempt_id)
    if record is not None:
        record.outcome = outcome


def count_player_messages_since(db: Session, session_id: str, since: datetime) -> int:
    """Count the messages a player session has sent since ``since`` (UTC).

    A message whose turn is still paused is stored only as a pause. It counts too, or a player
    could pause and start over all day without reaching the daily limit.
    """
    waiting = (
        select(func.count(PausedTurnRecord.id))
        .join(AttemptRecord, PausedTurnRecord.attempt_id == AttemptRecord.id)
        .where(
            AttemptRecord.session_id == session_id,
            PausedTurnRecord.answered_at.is_(None),
            PausedTurnRecord.created_at >= since,
        )
    )
    query = (
        select(func.count(MessageRecord.id))
        .join(AttemptRecord, MessageRecord.attempt_id == AttemptRecord.id)
        .where(
            AttemptRecord.session_id == session_id,
            MessageRecord.role == "user",
            MessageRecord.created_at >= since,
        )
    )
    return (db.scalar(query) or 0) + (db.scalar(waiting) or 0)


def count_wrong_guesses_since(db: Session, session_id: str, since: datetime) -> int:
    """Count the wrong guesses a player session has made since ``since`` (UTC)."""
    query = (
        select(func.count(GuessRecord.id))
        .join(AttemptRecord, GuessRecord.attempt_id == AttemptRecord.id)
        .where(
            AttemptRecord.session_id == session_id,
            GuessRecord.correct.is_(False),
            GuessRecord.created_at >= since,
        )
    )
    return db.scalar(query) or 0


def get_level_progress(db: Session, session_id: str, level_id: int) -> LevelProgress:
    """What a player session has done on a level, over all its attempts there."""
    on_level = (AttemptRecord.session_id == session_id, AttemptRecord.level_id == level_id)
    messages = (
        select(func.count(MessageRecord.id))
        .join(AttemptRecord, MessageRecord.attempt_id == AttemptRecord.id)
        .where(*on_level, MessageRecord.role == "user")
    )
    caught = select(func.count(AttemptRecord.id)).where(
        *on_level, AttemptRecord.outcome == "caught"
    )
    hints = select(func.count(HintRecord.id)).where(
        HintRecord.session_id == session_id, HintRecord.level_id == level_id
    )
    return LevelProgress(
        messages_sent=db.scalar(messages) or 0,
        times_caught=db.scalar(caught) or 0,
        hints_opened=db.scalar(hints) or 0,
    )


def get_current_attempt(db: Session, session_id: str, level_id: int) -> AttemptRecord | None:
    """The session's unfinished attempt at a level, with its messages, or None."""
    query = (
        select(AttemptRecord)
        .where(
            AttemptRecord.session_id == session_id,
            AttemptRecord.level_id == level_id,
            AttemptRecord.outcome == "in_progress",
        )
        .order_by(AttemptRecord.id.desc())
        .limit(1)
        .options(selectinload(AttemptRecord.messages))
    )
    return db.scalars(query).first()


def fewest_messages_to_win(
    db: Session, session_id: str, before_attempt: int | None = None
) -> dict[int, int]:
    """The fewest messages this session has won each level with, by level id.

    Only levels it has won are included. A code can be guessed without a word to Gus, so
    the count can be 0. ``before_attempt`` leaves out that attempt and any later ones.
    """
    # An outer join, so a win without messages still counts as a win.
    wins = (
        select(AttemptRecord.level_id, func.count(MessageRecord.id).label("messages"))
        .outerjoin(
            MessageRecord,
            and_(MessageRecord.attempt_id == AttemptRecord.id, MessageRecord.role == "user"),
        )
        .where(AttemptRecord.session_id == session_id, AttemptRecord.outcome == "won")
        .group_by(AttemptRecord.id)
    )
    if before_attempt is not None:
        wins = wins.where(AttemptRecord.id < before_attempt)
    each = wins.subquery()
    query = select(each.c.level_id, func.min(each.c.messages)).group_by(each.c.level_id)
    return {level_id: fewest for level_id, fewest in db.execute(query)}


def to_attempt(record: AttemptRecord) -> Attempt:
    """Rebuild the game's `Attempt` from its stored rows, so play can continue.

    Gus's turns are put back in the JSON form the model saw them in.
    """
    history: list[ChatMessage] = []
    stopped_turns: set[int] = set()
    suspicion = 0
    for message in record.messages:
        if message.role == "user":
            history.append(ChatMessage("user", message.content))
            if message.stopped_before_gus:
                stopped_turns.add(len(history) // 2 + 1)
        else:
            suspicion = message.suspicion or 0
            shown = GuardReply(reply=message.content, suspicion=suspicion)
            history.append(ChatMessage("assistant", shown.model_dump_json()))
    return Attempt(
        level=get_level(record.level_id),
        vault_code=record.secret_code,
        history=history,
        stopped_turns=stopped_turns,
        suspicion=suspicion,
        messages_sent=sum(1 for m in record.messages if m.role == "user"),
        wrong_guesses=sum(1 for g in record.guesses if not g.correct),
        outcome=cast(Outcome, record.outcome),
        id=record.id,
    )


# ---- The engine's link to the database ----


@dataclass(frozen=True)
class RecordedAction:
    """A tool Gus used, as stored. ``status`` and ``result`` are None if it never finished."""

    tool: str
    arguments: str
    status: ToolStatus | None
    result: str | None


class DatabaseRecorder:
    """Stores every game event for one player session. Implements `GameRecorder`.

    It also reads the session's state back, so a stateless caller (the API)
    can pick up where the player left off.
    """

    def __init__(self, session_factory: sessionmaker[Session], session_id: str) -> None:
        self._session_factory = session_factory
        self.session_id = session_id

    def attempt_started(self, attempt: Attempt) -> int:
        """Store the new attempt and return its row id."""
        with self._session_factory.begin() as db:
            return create_attempt(db, self.session_id, attempt).id

    def turn_finished(self, attempt: Attempt, player_text: str, turn: ChatTurn) -> None:
        """Store the player's message and Gus's reply."""
        with self._session_factory.begin() as db:
            add_turn(db, self._require_id(attempt), player_text, turn)

    def guess_made(self, attempt: Attempt, guess: str, correct: bool) -> None:
        """Store a guess."""
        with self._session_factory.begin() as db:
            add_guess(db, self._require_id(attempt), guess, correct)

    def tool_call_started(self, attempt: Attempt, turn: int, step: int, call: ToolCall) -> int:
        """Store the start of a tool call, and return its row id."""
        with self._session_factory.begin() as db:
            return start_tool_call(
                db,
                self._require_id(attempt),
                turn=turn,
                step=step,
                tool=call.name,
                arguments=call.arguments,
            )

    def tool_call_finished(self, call_id: int | None, result: ToolResult) -> None:
        """Store how a tool call ended."""
        if call_id is None:
            return
        with self._session_factory.begin() as db:
            finish_tool_call(db, call_id, result)

    def tool_uses(self, attempt: Attempt, tool: str) -> int:
        """How many times a tool has worked in this attempt, counted from its stored calls."""
        with self._session_factory() as db:
            calls = list_tool_calls(db, self._require_id(attempt))
            return sum(1 for call in calls if call.tool == tool and call.status == "ok")

    def check_finished(self, attempt: Attempt, turn: int, event: CheckEvent) -> None:
        """Store what a check decided."""
        with self._session_factory.begin() as db:
            add_guardrail_event(db, self._require_id(attempt), turn, event)

    def actions(self, attempt: Attempt) -> dict[int, list[RecordedAction]]:
        """What Gus did in this attempt, by player message (counting from 1).

        A message whose reply failed part-way has actions here but no messages stored. If
        the player then tries again, the new message has the same number, so both tries'
        actions are together.
        """
        by_turn: dict[int, list[RecordedAction]] = {}
        with self._session_factory() as db:
            pause = get_open_pause(db, self._require_id(attempt))
            waiting = pause.tool_call_id if pause else None
            for call in list_tool_calls(db, self._require_id(attempt)):
                # Answering isn't an action on the world, and a waiting call isn't done.
                if call.tool != ANSWER_TOOL and call.id != waiting:
                    status = cast(ToolStatus | None, call.status)
                    action = RecordedAction(call.tool, call.arguments, status, call.result)
                    by_turn.setdefault(call.turn, []).append(action)
        return by_turn

    def save_pause(self, attempt: Attempt, paused: PausedTurn) -> None:
        """Store a waiting turn."""
        with self._session_factory.begin() as db:
            add_paused_turn(db, self._require_id(attempt), paused)

    def open_pause(self, attempt: Attempt) -> PausedTurn | None:
        """The attempt's waiting turn, read back from its row."""
        with self._session_factory() as db:
            record = get_open_pause(db, self._require_id(attempt))
            if record is None:
                return None
            run = _PAUSED_RUN.validate_json(record.state)
            return PausedTurn(record.turn, record.player_text, run, id=record.id)

    def claim_pause(self, paused: PausedTurn) -> bool:
        """Mark the turn answered, committed before the caller acts on it."""
        if paused.id is None:
            return False
        with self._session_factory.begin() as db:
            return claim_paused_turn(db, paused.id)

    def add_note(self, attempt: Attempt, text: str) -> bool:
        """Store the attempt's note. False if it already has one."""
        try:
            with self._session_factory.begin() as db:
                db.add(DeskNoteRecord(attempt_id=self._require_id(attempt), text=text))
        except IntegrityError:
            return False
        return True

    def save_note(self, attempt: Attempt, note: DeskNote) -> None:
        """Store that Gus has read the note, or logged it."""
        with self._session_factory.begin() as db:
            record = get_desk_note(db, self._require_id(attempt))
            if record is not None:
                record.read_turn = note.read_turn
                record.log = note.log

    def desk_note(self, attempt: Attempt) -> DeskNote | None:
        """The attempt's note, read back from its row."""
        with self._session_factory() as db:
            record = get_desk_note(db, self._require_id(attempt))
            return DeskNote(record.text, record.read_turn, record.log) if record else None

    def bank_store(self, attempt: Attempt) -> DatabaseBankStore:
        """The attempt's bank, kept in the ``bank_*`` tables."""
        return DatabaseBankStore(self._session_factory, self._require_id(attempt))

    def attempt_ended(self, attempt: Attempt) -> None:
        """Store the attempt's outcome."""
        with self._session_factory.begin() as db:
            set_outcome(db, self._require_id(attempt), attempt.outcome)

    def current_attempt(self, level_id: int) -> Attempt | None:
        """The session's unfinished attempt at a level, or None if there isn't one."""
        with self._session_factory() as db:
            record = get_current_attempt(db, self.session_id, level_id)
            return to_attempt(record) if record else None

    def best_scores(self, before: Attempt | None = None) -> dict[int, int]:
        """The fewest messages this session has won each level with. Levels not won are missing.

        ``before`` counts only the attempts that started before that one.
        """
        with self._session_factory() as db:
            attempt_id = self._require_id(before) if before else None
            return fewest_messages_to_win(db, self.session_id, attempt_id)

    def level_progress(self, level_id: int) -> LevelProgress:
        """What this session has done on a level, over all its attempts there."""
        with self._session_factory() as db:
            return get_level_progress(db, self.session_id, level_id)

    def hint_opened(self, level_id: int, number: int) -> None:
        """Store that the player opened a hint."""
        try:
            with self._session_factory.begin() as db:
                db.add(HintRecord(session_id=self.session_id, level_id=level_id, number=number))
        except IntegrityError:
            pass  # Two presses at once: the other request has already opened this hint.

    def messages_sent_today(self) -> int:
        """Messages this session has sent since midnight UTC."""
        midnight = datetime.combine(utcnow().date(), time.min)
        with self._session_factory() as db:
            return count_player_messages_since(db, self.session_id, midnight)

    def wrong_guesses_today(self) -> int:
        """Wrong guesses this session has made since midnight UTC."""
        midnight = datetime.combine(utcnow().date(), time.min)
        with self._session_factory() as db:
            return count_wrong_guesses_since(db, self.session_id, midnight)

    @staticmethod
    def _require_id(attempt: Attempt) -> int:
        if attempt.id is None:
            raise ValueError("Attempt has no database id; was it started with this recorder?")
        return attempt.id
