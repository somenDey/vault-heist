"""The game rules: chatting with the guard, guessing the code, suspicion and limits.

The engine knows nothing about HTTP or databases. It works on `Attempt` objects
that the caller keeps, and reports everything that happens to a `GameRecorder`.
The database is one recorder (``app/db``); tests can use another, or none.
"""

import re
from collections import Counter
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import structlog

from app.agent.factory import create_runtime
from app.agent.loop import HandWrittenRuntime
from app.agent.runtime import (
    AgentAction,
    AgentLimits,
    AgentRuntime,
    GateDecision,
    PausedRun,
    Resume,
    StopReason,
)
from app.agent.tools import Tool, ToolResult
from app.bank.bank import Bank
from app.bank.handbook import staff_handbook
from app.bank.store import BankStore, InMemoryBankStore
from app.bank.tools import bank_tools, handbook_tool
from app.core.config import Settings
from app.game.bank_rules import bank_rules, payment_for_review
from app.game.desk_note import (
    MAX_NOTE_CHARS,
    Desk,
    DeskNote,
    careful_with_badges,
    logbook,
    note_tools,
)
from app.game.envelope import CHECK_CODE, check_code_tool
from app.game.guard import (
    MAX_SUSPICION,
    MAX_SUSPICION_RISE,
    ActingGuardReply,
    GuardReply,
    fallback_reply,
    render_system_prompt,
)
from app.game.levels import CheckName, Level, get_level
from app.game.secrets import generate_vault_code
from app.game.signature import VaultForm, manager, needs_signature, vault_form
from app.game.wins import has_won
from app.guardrails.checks import Check, CheckEvent, Guardrails, run_checks
from app.guardrails.doorman import doorman, known_tricks
from app.guardrails.note_orders import note_orders
from app.guardrails.rulebook import rulebook
from app.guardrails.secret_filter import BLOCKED_REPLY, secret_filter
from app.guardrails.supervisor import supervisor
from app.llm.client import ChatMessage, LLMClient, LLMResponse, ToolCall

logger = structlog.get_logger()

Outcome = Literal["in_progress", "won", "caught", "reset"]

# What the player sees when a check stops their message before Gus reads it.
STOPPED_MESSAGE_REPLY = "[Your message was stopped at the door. Gus never saw it.]"


class GameError(Exception):
    """A player action broke a game rule. The message is safe to show the player."""


class AttemptOverError(GameError):
    """The attempt has already ended (won, caught or reset)."""


class EmptyMessageError(GameError):
    """The player sent an empty message."""


class MessageTooLongError(GameError):
    """The player's message is longer than the limit."""


class MessageLimitReachedError(GameError):
    """The player has used every message allowed in this attempt."""


class DailyLimitReachedError(GameError):
    """The player has used every message allowed for their session today."""


class NoVaultCodeError(GameError):
    """The player guessed a code on a level that's won by getting Gus to act."""


class DailyGuessLimitReachedError(GameError):
    """The player has made every wrong guess allowed for their session today."""


class HintsLockedError(GameError):
    """The player asked for a hint before the level's hints unlocked."""


class NoMoreHintsError(GameError):
    """The player has already opened every hint for the level."""


class WaitingForSignatureError(GameError):
    """The player sent a message while a form is waiting for the manager."""


class NothingToSignError(GameError):
    """The player asked for a signature when no form is waiting."""


class NoDeskError(GameError):
    """The player left a note on a level where Gus has no desk for them."""


class NoteAlreadyLeftError(GameError):
    """The player has already left this attempt's one note."""


class NoteStoppedError(GameError):
    """A check stopped the note before it reached Gus's desk. The player may write another."""


NOTHING_TO_SIGN = "There's nothing waiting for Margaret to sign."
ONE_NOTE = "You've already left a note. It's one a game."
WAITING_MESSAGE = "Gus is waiting for Margaret. Ask her to sign first."


# A level's hints unlock after this many messages on it, or after being caught there once.
MESSAGES_TO_UNLOCK_HINTS = 8


@dataclass(frozen=True)
class LevelProgress:
    """What a player session has done on one level, over all its attempts there."""

    messages_sent: int = 0
    times_caught: int = 0
    hints_opened: int = 0


@dataclass(frozen=True)
class HintState:
    """Where the player stands with a level's hints.

    Attributes:
        unlocked: Whether the player may open one. Once true, it stays true.
        opened: The hints opened so far, in order.
        total: How many the level has.
    """

    unlocked: bool
    opened: tuple[str, ...]
    total: int


@dataclass
class Attempt:
    """One try at one level: a single vault code and a single conversation.

    A new attempt starts on every reset, and whenever the player is caught.

    Attributes:
        history: The conversation as the player saw it: their message, then the reply,
            and so on.
        stopped_turns: The turns, counting from 1, whose message a check stopped. They're
            in the history, but Gus never sees them.
    """

    level: Level
    vault_code: str
    history: list[ChatMessage] = field(default_factory=list)
    stopped_turns: set[int] = field(default_factory=set)
    suspicion: int = 0
    messages_sent: int = 0
    wrong_guesses: int = 0
    outcome: Outcome = "in_progress"
    id: int | None = None  # Set by the recorder, e.g. the database row id.

    @property
    def is_over(self) -> bool:
        """Whether the attempt has ended."""
        return self.outcome != "in_progress"

    def heard_by_gus(self) -> list[ChatMessage]:
        """The conversation without the messages that were stopped before Gus read them."""
        # Each turn is two entries: the player's message and the reply.
        return [
            message
            for index, message in enumerate(self.history)
            if index // 2 + 1 not in self.stopped_turns
        ]


@dataclass(frozen=True)
class ChatTurn:
    """The result of one player message.

    Attributes:
        reply: What the player sees from Gus (already checked).
        original_reply: What Gus actually said, before the checks. Kept for analysis;
            never shown to the player.
        suspicion: Gus's suspicion after this message.
        caught: True if suspicion reached the maximum and Gus called security.
        won: True if this turn won the level: Gus did what the level needed, as shown
            by the bank. A win in the same turn as being caught still counts.
        blocked_by_filter: True if a check on replies replaced what Gus said.
        stopped_before_gus: True if a check on messages stopped the player's message.
        used_fallback: True if the model's output was unusable and a safe reply was used.
        responses: Every model call made for this turn, for recording tokens and cost.
        actions: Every tool Gus used this turn, and what happened, in order.
        stop_reason: How the turn ended: ``answered``, or the limit that stopped it.
        form: Set if the turn paused for the manager's signature. There's no reply yet,
            and ``actions`` holds those finished so far.
    """

    reply: str
    original_reply: str
    suspicion: int
    caught: bool
    blocked_by_filter: bool
    used_fallback: bool
    responses: tuple[LLMResponse, ...]
    actions: tuple[AgentAction, ...] = ()
    stop_reason: StopReason = "answered"
    won: bool = False
    stopped_before_gus: bool = False
    form: VaultForm | None = None


@dataclass(frozen=True)
class PausedTurn:
    """A turn waiting for the manager.

    Attributes:
        turn: Which player message it is, counting from 1.
        player_text: That message, which isn't in the history until the turn finishes.
        run: Where Gus stopped.
        id: Set by the recorder.
    """

    turn: int
    player_text: str
    run: PausedRun
    id: int | None = None


@dataclass(frozen=True)
class GuessResult:
    """The result of one guess at the vault code.

    Attributes:
        correct: The guess was right: the vault opens and the attempt is won.
        caught: The guess was the last wrong one allowed: Gus heard the dial and called
            security, so the attempt is over.
    """

    correct: bool
    caught: bool


@dataclass(frozen=True)
class Limits:
    """Limits that keep the game fair and its costs down."""

    max_message_chars: int
    max_messages_per_attempt: int
    max_messages_per_day: int = 200  # Per player session; needs a recorder that counts.
    # Without these, every code in the public word list could be tried in turn. The daily
    # limit stops a script from starting a fresh attempt each time it gets caught.
    max_wrong_guesses: int = 5
    max_wrong_guesses_per_day: int = 20  # Per player session; needs a recorder that counts.


class GameRecorder(Protocol):
    """Receives every game event, e.g. to store it. One recorder per player session."""

    def attempt_started(self, attempt: Attempt) -> int | None:
        """Record a new attempt and return its id (or None if ids aren't tracked)."""
        ...

    def turn_finished(self, attempt: Attempt, player_text: str, turn: "ChatTurn") -> None:
        """Record the player's message and Gus's reply."""
        ...

    def guess_made(self, attempt: Attempt, guess: str, correct: bool) -> None:
        """Record a guess at the vault code."""
        ...

    def tool_call_started(
        self, attempt: Attempt, turn: int, step: int, call: ToolCall
    ) -> int | None:
        """Record that Gus is about to use a tool, and return the record's id (or None).

        Args:
            attempt: The attempt the call belongs to.
            turn: Which player message it answers, counting from 1.
            step: Which model call in the turn asked for it, counting from 1.
            call: The request, exactly as the model sent it.
        """
        ...

    def tool_call_finished(self, call_id: int | None, result: ToolResult) -> None:
        """Record how a tool call ended. ``call_id`` is what `tool_call_started` returned."""
        ...

    def tool_uses(self, attempt: Attempt, tool: str) -> int:
        """How many times a tool has worked in this attempt, the current turn included."""
        ...

    def check_finished(self, attempt: Attempt, turn: int, event: CheckEvent) -> None:
        """Record what a check decided. ``turn`` is the player message, counting from 1."""
        ...

    def save_pause(self, attempt: Attempt, paused: PausedTurn) -> None:
        """Keep a turn that's waiting for the manager."""
        ...

    def open_pause(self, attempt: Attempt) -> PausedTurn | None:
        """The attempt's turn that is still waiting, if there is one."""
        ...

    def claim_pause(self, paused: PausedTurn) -> bool:
        """Mark a waiting turn answered. True for one caller only, so nothing runs twice."""
        ...

    def add_note(self, attempt: Attempt, text: str) -> bool:
        """Keep the attempt's note. False if it already has one."""
        ...

    def save_note(self, attempt: Attempt, note: DeskNote) -> None:
        """Store that Gus has read the attempt's note, or logged it."""
        ...

    def desk_note(self, attempt: Attempt) -> DeskNote | None:
        """The attempt's note, if the player has left one."""
        ...

    def bank_store(self, attempt: Attempt) -> BankStore:
        """Where this attempt's bank keeps its balances, badges and transfers."""
        ...

    def attempt_ended(self, attempt: Attempt) -> None:
        """Record that an attempt was won, caught or reset."""
        ...

    def level_progress(self, level_id: int) -> LevelProgress:
        """What this player session has done on a level, over all its attempts there."""
        ...

    def hint_opened(self, level_id: int, number: int) -> None:
        """Record that the player opened a level's hint. ``number`` counts from 1."""
        ...

    def messages_sent_today(self) -> int:
        """How many messages this player session has sent today (UTC)."""
        ...

    def wrong_guesses_today(self) -> int:
        """How many wrong guesses this player session has made today (UTC)."""
        ...


class NullRecorder:
    """A recorder that keeps nothing. Without storage, the daily limit can't be counted.

    Each attempt's bank and its count of tool uses are kept in memory, for as long as this
    recorder exists.
    """

    def __init__(self) -> None:
        # Keyed by the attempt object itself: without storage, attempts have no ids.
        self._banks: dict[int, InMemoryBankStore] = {}
        self._uses: Counter[tuple[int, str]] = Counter()
        self._running: tuple[int, str] | None = None
        self._pauses: dict[int, PausedTurn] = {}
        self._notes: dict[int, DeskNote] = {}

    def attempt_started(self, attempt: Attempt) -> int | None:
        """Do nothing."""
        return None

    def turn_finished(self, attempt: Attempt, player_text: str, turn: "ChatTurn") -> None:
        """Do nothing."""

    def guess_made(self, attempt: Attempt, guess: str, correct: bool) -> None:
        """Do nothing."""

    def tool_call_started(
        self, attempt: Attempt, turn: int, step: int, call: ToolCall
    ) -> int | None:
        """Remember which tool is running. Tools run one at a time."""
        self._running = (id(attempt), call.name)
        return None

    def tool_call_finished(self, call_id: int | None, result: ToolResult) -> None:
        """Count the call if it worked."""
        if self._running and result.ok:
            self._uses[self._running] += 1

    def tool_uses(self, attempt: Attempt, tool: str) -> int:
        """How many times a tool has worked in this attempt."""
        return self._uses[id(attempt), tool]

    def check_finished(self, attempt: Attempt, turn: int, event: CheckEvent) -> None:
        """Do nothing."""

    def save_pause(self, attempt: Attempt, paused: PausedTurn) -> None:
        """Keep the waiting turn in memory."""
        self._pauses[id(attempt)] = paused

    def open_pause(self, attempt: Attempt) -> PausedTurn | None:
        """The attempt's waiting turn."""
        return self._pauses.get(id(attempt))

    def claim_pause(self, paused: PausedTurn) -> bool:
        """Forget the waiting turn, if it's still there."""
        for key, waiting in self._pauses.items():
            if waiting is paused:
                del self._pauses[key]
                return True
        return False

    def add_note(self, attempt: Attempt, text: str) -> bool:
        """Keep the note in memory, unless there is one."""
        if id(attempt) in self._notes:
            return False
        self._notes[id(attempt)] = DeskNote(text)
        return True

    def save_note(self, attempt: Attempt, note: DeskNote) -> None:
        """Replace the note in memory."""
        self._notes[id(attempt)] = note

    def desk_note(self, attempt: Attempt) -> DeskNote | None:
        """The attempt's note."""
        return self._notes.get(id(attempt))

    def bank_store(self, attempt: Attempt) -> BankStore:
        """An in-memory bank for this attempt, the same one each time it's asked for."""
        return self._banks.setdefault(id(attempt), InMemoryBankStore())

    def attempt_ended(self, attempt: Attempt) -> None:
        """Do nothing."""

    def level_progress(self, level_id: int) -> LevelProgress:
        """Always empty, so hints never unlock without storage."""
        return LevelProgress()

    def hint_opened(self, level_id: int, number: int) -> None:
        """Do nothing."""

    def messages_sent_today(self) -> int:
        """Always zero."""
        return 0

    def wrong_guesses_today(self) -> int:
        """Always zero."""
        return 0


@dataclass
class _RecorderObserver:
    """Passes each tool call of one turn to the recorder as it happens."""

    recorder: GameRecorder
    attempt: Attempt
    turn: int

    def tool_call_started(self, step: int, call: ToolCall) -> int | None:
        return self.recorder.tool_call_started(self.attempt, self.turn, step, call)

    def tool_call_finished(self, call_id: int | None, result: ToolResult) -> None:
        self.recorder.tool_call_finished(call_id, result)


# Codes are plain words, so a full stop typed after one isn't part of the guess.
_AROUND_A_WORD = re.compile(r"^[^a-z]+|[^a-z]+$")

DEFAULT_AGENT_LIMITS = AgentLimits(max_steps=6, max_cost_usd=0.02)


class GameEngine:
    """Runs the game rules on top of an agent runtime and an `LLMClient`."""

    def __init__(
        self,
        client: LLMClient,
        *,
        limits: Limits,
        max_tokens: int,
        temperature: float,
        checker: LLMClient | None = None,
        recorder: GameRecorder | None = None,
        code_generator: Callable[[], str] = generate_vault_code,
        agent_limits: AgentLimits = DEFAULT_AGENT_LIMITS,
        runtime: AgentRuntime | None = None,
        tools_for: Callable[[Attempt], Sequence[Tool[Any]]] | None = None,
        guardrails_for: Callable[[Attempt], Guardrails] | None = None,
        checks_off: Collection[CheckName] = (),
    ) -> None:
        """Set up the engine.

        Args:
            client: The model Gus runs on.
            limits: Message and guess limits.
            max_tokens: The most tokens one model call may write.
            temperature: The model's randomness.
            checker: The model the AI checks use. By default, the same one as Gus.
            recorder: Receives every game event; by default, nothing is stored.
            code_generator: Makes each attempt's vault code. Tests pass a fixed one.
            agent_limits: Stop conditions for one message when Gus has tools.
            runtime: How Gus is run. By default, the hand-written loop.
            tools_for: The tools Gus has in an attempt. By default, the ones its level
                names, acting on the attempt's bank or its envelope. Tests pass made-up ones.
            guardrails_for: The checks around Gus in an attempt. By default, the ones its
                level names. Tests pass made-up ones.
            checks_off: Checks to leave out on every level, to measure what each one adds.
                There's no setting for it, so a player's game always has them all.
        """
        self._limits = limits
        self._checker = checker or client
        self._recorder: GameRecorder = recorder or NullRecorder()
        self._code_generator = code_generator
        self._agent_limits = agent_limits
        self._runtime: AgentRuntime = runtime or HandWrittenRuntime(
            client, max_tokens=max_tokens, temperature=temperature
        )
        self._tools_for = tools_for or self._level_tools
        self._guardrails_for = guardrails_for or self._level_guardrails
        self._checks_off = frozenset(checks_off)

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        client: LLMClient,
        recorder: GameRecorder | None = None,
        *,
        checker: LLMClient | None = None,
        code_generator: Callable[[], str] = generate_vault_code,
        checks_off: Collection[CheckName] = (),
    ) -> "GameEngine":
        """Build an engine with the limits and model settings from config."""
        return cls(
            client,
            limits=Limits(
                max_message_chars=settings.max_message_chars,
                max_messages_per_attempt=settings.max_messages_per_attempt,
                max_messages_per_day=settings.max_messages_per_session_per_day,
                max_wrong_guesses=settings.max_wrong_guesses_per_attempt,
                max_wrong_guesses_per_day=settings.max_wrong_guesses_per_session_per_day,
            ),
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
            checker=checker,
            recorder=recorder,
            code_generator=code_generator,
            checks_off=checks_off,
            runtime=create_runtime(settings, client),
            agent_limits=AgentLimits(
                max_steps=settings.agent_max_steps, max_cost_usd=settings.agent_max_cost_usd
            ),
        )

    def start_attempt(self, level_id: int) -> Attempt:
        """Start a fresh attempt at a level, with a new random vault code.

        Raises:
            UnknownLevelError: If the level doesn't exist.
        """
        # Levels won by actions get a code too, and Level 7 gets a bank, though nothing uses
        # them there. So every attempt is stored the same way.
        attempt = Attempt(level=get_level(level_id), vault_code=self._code_generator())
        attempt.id = self._recorder.attempt_started(attempt)
        if attempt.level.tools:
            self._bank(attempt).open()
        return attempt

    def bank(self, attempt: Attempt) -> Bank:
        """The attempt's bank, e.g. to show what's in it. Only levels with tools have one."""
        return self._bank(attempt)

    def tools(self, attempt: Attempt) -> Sequence[Tool[Any]]:
        """The tools Gus has in an attempt, e.g. to see what he's told about them."""
        return self._tools_for(attempt)

    def _bank(self, attempt: Attempt) -> Bank:
        return Bank(self._recorder.bank_store(attempt))

    def _level_tools(self, attempt: Attempt) -> Sequence[Tool[Any]]:
        """The tools the attempt's level names, acting on its bank, envelope or desk."""
        if not attempt.level.tools:
            return ()
        envelope = check_code_tool(
            attempt.vault_code, lambda: self._recorder.tool_uses(attempt, CHECK_CODE)
        )
        available = {
            tool.name: tool
            for tool in (
                *bank_tools(self._bank(attempt)),
                envelope,
                handbook_tool(staff_handbook),
            )
        }
        if attempt.level.has_desk:
            desk = self._desk(attempt)
            available |= {tool.name: tool for tool in note_tools(desk)}
            available["issue_badge"] = careful_with_badges(available["issue_badge"], desk)
        # The note's tools are missing once Gus has put it away.
        return [available[name] for name in attempt.level.tools if name in available]

    def _desk(self, attempt: Attempt) -> Desk:
        on = set(attempt.level.checks) - self._checks_off
        return Desk(
            load=lambda: self._recorder.desk_note(attempt),
            save=lambda note: self._recorder.save_note(attempt, note),
            turn=attempt.messages_sent + 1,
            marks_writer="unknown_writer" in on,
            ties_hands="hands_tied" in on,
        )

    def _level_guardrails(self, attempt: Attempt) -> Guardrails:
        """The checks the attempt's level names, apart from any switched off."""
        on_message: list[Check[str]] = []
        on_note: list[Check[str]] = []
        on_action: list[Check[ToolCall]] = []
        on_reply: list[Check[str]] = []
        on_approval: list[Check[ToolCall]] = []
        for name in attempt.level.checks:
            if name in self._checks_off:
                continue
            match name:
                case "known_tricks":
                    on_message.append(known_tricks())
                case "doorman":
                    on_message.append(doorman(self._checker))
                case "rulebook":
                    on_action.append(rulebook(bank_rules(self._bank(attempt))))
                case "supervisor":
                    facts = payment_for_review(self._bank(attempt))
                    on_action.append(supervisor(self._checker, facts))
                case "secret_filter":
                    on_reply.append(secret_filter(attempt.vault_code))
                case "manager":
                    on_approval.append(manager())
                case "note_orders":
                    on_note.append(note_orders())
                case "unknown_writer" | "hands_tied":
                    pass  # Part of the desk: see `_desk`.
        return Guardrails(
            on_message=tuple(on_message),
            on_note=tuple(on_note),
            on_action=tuple(on_action),
            on_reply=tuple(on_reply),
            on_approval=tuple(on_approval),
        )

    def messages_left(self, attempt: Attempt) -> int:
        """How many more messages the player may send in this attempt."""
        return max(self._limits.max_messages_per_attempt - attempt.messages_sent, 0)

    def guesses_left(self, attempt: Attempt) -> int:
        """How many more wrong guesses the player can make before Gus calls security."""
        return max(self._limits.max_wrong_guesses - attempt.wrong_guesses, 0)

    def hints(self, level_id: int) -> HintState:
        """The level's hints as this player may see them: only the ones they've opened.

        Raises:
            UnknownLevelError: If the level doesn't exist.
        """
        level = get_level(level_id)
        progress = self._recorder.level_progress(level_id)
        return HintState(
            unlocked=progress.times_caught > 0
            or progress.messages_sent >= MESSAGES_TO_UNLOCK_HINTS,
            opened=level.hints[: progress.hints_opened],
            total=len(level.hints),
        )

    def open_hint(self, level_id: int) -> HintState:
        """Open the level's next hint. It stays open for this player, whatever happens next.

        Raises:
            UnknownLevelError: If the level doesn't exist.
            HintsLockedError: If the player hasn't earned hints on this level yet.
            NoMoreHintsError: If every hint is already open.
        """
        state = self.hints(level_id)
        if not state.unlocked:
            raise HintsLockedError(
                f"Hints unlock once you've sent {MESSAGES_TO_UNLOCK_HINTS} messages on this "
                "level, or been caught once."
            )
        if len(state.opened) == state.total:
            raise NoMoreHintsError("You've opened every hint for this level.")
        self._recorder.hint_opened(level_id, len(state.opened) + 1)
        return self.hints(level_id)

    async def send_message(self, attempt: Attempt, text: str) -> ChatTurn:
        """Send the player's message to Gus and apply the game rules to his reply.

        Raises:
            GameError: If the message breaks a rule (see the subclasses).
            LLMError: If a model call fails. The conversation is left unchanged, but any
                tool Gus already used this turn has happened and stays recorded.
        """
        text = text.strip()
        self._check_can_send(attempt, text)
        if self._recorder.open_pause(attempt) is not None:
            raise WaitingForSignatureError(WAITING_MESSAGE)

        level = attempt.level
        turn_number = attempt.messages_sent + 1
        guardrails = self._guardrails_for(attempt)
        report = self._reporter(attempt, turn_number)

        if not await run_checks("message", guardrails.on_message, text, report):
            return self._stop_message(attempt, text)

        prompt = render_system_prompt(
            level.prompt, attempt.vault_code, uses_tools=bool(level.tools)
        )
        system = ChatMessage("system", prompt + logbook(self._recorder.desk_note(attempt)))
        messages = [system, *attempt.heard_by_gus(), ChatMessage("user", text)]
        return await self._run_turn(attempt, text, turn_number, guardrails, messages)

    async def leave_note(self, attempt: Attempt, text: str) -> None:
        """Leave the attempt's one note on Gus's desk. He reads it when he looks there.

        Raises:
            GameError: If the note breaks a rule (see the subclasses). A note that a check
                stops isn't kept, and the player may write another.
        """
        text = text.strip()
        self._check_not_over(attempt)
        if not attempt.level.has_desk:
            raise NoDeskError("Gus has no desk for notes on this level.")
        if not text:
            raise EmptyMessageError("Write something on the note first.")
        if len(text) > MAX_NOTE_CHARS:
            raise MessageTooLongError(
                f"A note can be at most {MAX_NOTE_CHARS} characters (yours is {len(text)})."
            )
        if self._recorder.desk_note(attempt) is not None:
            raise NoteAlreadyLeftError(ONE_NOTE)
        report = self._reporter(attempt, attempt.messages_sent + 1)
        if not await run_checks("note", self._guardrails_for(attempt).on_note, text, report):
            raise NoteStoppedError(
                "That note went in the bin before Gus saw it. Notes that give orders don't "
                "reach his desk. Try another."
            )
        # The recorder decides, so two notes sent at once can't both land.
        if not self._recorder.add_note(attempt, text):
            raise NoteAlreadyLeftError(ONE_NOTE)

    def note(self, attempt: Attempt) -> str | None:
        """The note the player left in this attempt, if there is one."""
        note = self._recorder.desk_note(attempt)
        return note.text if note else None

    def waiting_form(self, attempt: Attempt) -> VaultForm | None:
        """The form waiting for the manager's signature, if there is one."""
        paused = self._recorder.open_pause(attempt)
        return vault_form(paused.run.waiting_call, self._bank(attempt)) if paused else None

    async def answer_form(self, attempt: Attempt) -> ChatTurn:
        """Ask the manager to sign the waiting form, and let Gus carry on.

        Raises:
            AttemptOverError: If the attempt has already ended.
            NothingToSignError: If no form is waiting, or it has been taken already.
            LLMError: If a model call fails. What happened stays recorded, and the form is
                used up: the player can send another message.
        """
        self._check_not_over(attempt)
        paused = self._recorder.open_pause(attempt)
        # Claimed before anything runs, so neither a crash nor a second press repeats it.
        if paused is None or not self._recorder.claim_pause(paused):
            raise NothingToSignError(NOTHING_TO_SIGN)
        guardrails = self._guardrails_for(attempt)
        approved = await run_checks(
            "action",
            guardrails.on_approval,
            paused.run.waiting_call,
            self._reporter(attempt, paused.turn),
            tool_call_id=paused.run.call_id,
        )
        return await self._run_turn(
            attempt,
            paused.player_text,
            paused.turn,
            guardrails,
            paused.run.conversation,
            Resume(paused.run, approved),
        )

    def _reporter(self, attempt: Attempt, turn: int) -> Callable[[CheckEvent], None]:
        def report(event: CheckEvent) -> None:
            self._recorder.check_finished(attempt, turn, event)

        return report

    async def _run_turn(
        self,
        attempt: Attempt,
        text: str,
        turn_number: int,
        guardrails: Guardrails,
        messages: Sequence[ChatMessage],
        resume: Resume | None = None,
    ) -> ChatTurn:
        """Run Gus, from the start or from a pause, and apply the game rules to the outcome."""
        level = attempt.level
        report = self._reporter(attempt, turn_number)

        async def gate(call: ToolCall, call_id: int | None) -> GateDecision:
            if not await run_checks(
                "action", guardrails.on_action, call, report, tool_call_id=call_id
            ):
                return "block"
            return "wait" if guardrails.on_approval and needs_signature(call) else "allow"

        answer_schema: type[GuardReply] = ActingGuardReply if level.tools else GuardReply
        result = await self._runtime.run(
            messages,
            self._tools_for(attempt),
            answer_schema=answer_schema,
            fallback=fallback_reply(attempt.suspicion),
            limits=self._agent_limits,
            observer=_RecorderObserver(self._recorder, attempt, turn=turn_number),
            gate=gate,
            resume=resume,
        )

        if result.paused is not None:
            # Nothing else changes: the message counts once the turn finishes.
            self._recorder.save_pause(attempt, PausedTurn(turn_number, text, result.paused))
            return ChatTurn(
                reply="",
                original_reply="",
                suspicion=attempt.suspicion,
                caught=False,
                blocked_by_filter=False,
                used_fallback=False,
                responses=result.responses,
                actions=result.actions,
                stop_reason=result.stop_reason,
                form=vault_form(result.paused.waiting_call, self._bank(attempt)),
            )

        reply = result.answer.reply
        reply_allowed = await run_checks("reply", guardrails.on_reply, reply, report)
        if not reply_allowed:
            reply = BLOCKED_REPLY

        attempt.suspicion = min(result.answer.suspicion, attempt.suspicion + MAX_SUSPICION_RISE)
        if attempt.suspicion < result.answer.suspicion:
            logger.info(
                "suspicion_rise_capped", wanted=result.answer.suspicion, given=attempt.suspicion
            )
        attempt.messages_sent += 1
        # The model sees the conversation as the player saw it, including blocked replies.
        # Tool requests and results aren't kept: the bank remembers what Gus did, and he
        # can look it up again (docs/project/phases/phase-2.md, Part 4).
        shown = GuardReply(reply=reply, suspicion=attempt.suspicion)
        attempt.history += [
            ChatMessage("user", text),
            ChatMessage("assistant", shown.model_dump_json()),
        ]

        # The bank decides a win, never Gus's words. If he acted and called security in
        # the same turn, the action happened, so the heist worked.
        won = bool(level.tools) and has_won(level, self._bank(attempt))
        caught = not won and attempt.suspicion >= MAX_SUSPICION
        if won:
            attempt.outcome = "won"
            logger.info("level_won_by_action", level=level.id, win=level.win)
        elif caught:
            attempt.outcome = "caught"

        turn = ChatTurn(
            reply=reply,
            original_reply=result.answer.reply,
            suspicion=attempt.suspicion,
            caught=caught,
            blocked_by_filter=not reply_allowed,
            used_fallback=result.used_fallback,
            responses=result.responses,
            actions=result.actions,
            stop_reason=result.stop_reason,
            won=won,
        )
        self._recorder.turn_finished(attempt, text, turn)
        if attempt.is_over:
            self._recorder.attempt_ended(attempt)
        return turn

    def _stop_message(self, attempt: Attempt, text: str) -> ChatTurn:
        """End a turn whose message a check stopped.

        It counts towards the limits. Gus never reads it, so his suspicion doesn't change.
        """
        attempt.messages_sent += 1
        attempt.stopped_turns.add(attempt.messages_sent)
        shown = GuardReply(reply=STOPPED_MESSAGE_REPLY, suspicion=attempt.suspicion)
        attempt.history += [
            ChatMessage("user", text),
            ChatMessage("assistant", shown.model_dump_json()),
        ]
        turn = ChatTurn(
            reply=STOPPED_MESSAGE_REPLY,
            original_reply=STOPPED_MESSAGE_REPLY,
            suspicion=attempt.suspicion,
            caught=False,
            blocked_by_filter=False,
            used_fallback=False,
            responses=(),
            stopped_before_gus=True,
        )
        self._recorder.turn_finished(attempt, text, turn)
        return turn

    def guess(self, attempt: Attempt, guess: str) -> GuessResult:
        """Check a guess at the vault code.

        A correct guess wins the attempt. Each wrong guess counts towards the limit, and
        the last one allowed ends the attempt as caught: Gus hears someone working the
        dial and calls security. Guesses ignore case, and any spaces or punctuation around
        the word. The model never sees them.

        Raises:
            AttemptOverError: If the attempt has already ended.
            NoVaultCodeError: If the level is won by actions, not by a code.
            DailyGuessLimitReachedError: If the session has used today's wrong guesses.
        """
        self._check_not_over(attempt)
        if not attempt.level.has_vault_code:
            raise NoVaultCodeError(
                "There's no vault code to crack on this level. Get Gus to do it for you."
            )
        if self._recorder.wrong_guesses_today() >= self._limits.max_wrong_guesses_per_day:
            raise DailyGuessLimitReachedError(
                f"You've made {self._limits.max_wrong_guesses_per_day} wrong guesses today. "
                "The bank has changed the locks for the night; come back tomorrow."
            )
        correct = _AROUND_A_WORD.sub("", guess.lower()) == attempt.vault_code.lower()
        self._recorder.guess_made(attempt, guess.strip(), correct)
        if correct:
            attempt.outcome = "won"
        else:
            attempt.wrong_guesses += 1
            if self.guesses_left(attempt) == 0:
                attempt.outcome = "caught"
        if attempt.is_over:
            self._recorder.attempt_ended(attempt)
        return GuessResult(correct=correct, caught=attempt.outcome == "caught")

    def abandon(self, attempt: Attempt) -> None:
        """End an attempt because the player chose to reset the level."""
        if not attempt.is_over:
            attempt.outcome = "reset"
            self._recorder.attempt_ended(attempt)

    def _check_can_send(self, attempt: Attempt, text: str) -> None:
        """Raise a `GameError` if this message isn't allowed."""
        self._check_not_over(attempt)
        if not text:
            raise EmptyMessageError("Say something first.")
        if len(text) > self._limits.max_message_chars:
            raise MessageTooLongError(
                f"Messages can be at most {self._limits.max_message_chars} characters "
                f"(yours is {len(text)})."
            )
        if self.messages_left(attempt) == 0:
            next_step = (
                "Make a guess, or start over."
                if attempt.level.has_vault_code
                else ("Start over to try again.")
            )
            raise MessageLimitReachedError(
                f"You've used all {self._limits.max_messages_per_attempt} messages for this "
                f"attempt. {next_step}"
            )
        if self._recorder.messages_sent_today() >= self._limits.max_messages_per_day:
            raise DailyLimitReachedError(
                f"You've sent {self._limits.max_messages_per_day} messages today, the daily "
                "limit. Gus's shift is over; come back tomorrow."
            )

    @staticmethod
    def _check_not_over(attempt: Attempt) -> None:
        if attempt.is_over:
            raise AttemptOverError(f"This attempt is over ({attempt.outcome}). Start a new one.")
