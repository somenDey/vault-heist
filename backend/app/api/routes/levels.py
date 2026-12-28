"""Levels: list them, look at one, chat, guess and reset.

Every route is thin: find the player's current attempt, call the game engine,
and translate the result into a response. The rules live in ``app/game``.
"""

from typing import Literal

from fastapi import APIRouter

from app.agent.tools import ToolStatus
from app.api.dependencies import GameEngineDep, RecorderDep
from app.api.schemas import (
    ActionOut,
    AttemptState,
    ChapterOut,
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    FormOut,
    GuessRequest,
    GuessResponse,
    HintsOut,
    LevelState,
    LevelSummary,
    MessageOut,
    NoteRequest,
    TrickOut,
    WaitingOut,
    WinOut,
)
from app.bank.tools import describe_tool_call, found_no_match
from app.db.repositories import DatabaseRecorder
from app.game.desk_note import MAX_NOTE_CHARS, READ_NOTE, WRITE_LOG, describe_desk_call
from app.game.engine import (
    NOTHING_TO_SIGN,
    Attempt,
    ChatTurn,
    GameEngine,
    HintState,
    NothingToSignError,
)
from app.game.envelope import CHECK_CODE, describe_check
from app.game.guard import GuardReply
from app.game.levels import LEVELS, Level, TrickCard, get_level
from app.game.signature import VaultForm

# Documented in the OpenAPI page, so API users can see every error they may get.
ERRORS: dict[int | str, dict[str, object]] = {
    401: {"model": ErrorResponse, "description": "Missing or unknown `X-Session-ID`"},
    404: {"model": ErrorResponse, "description": "Unknown level"},
}
CHAT_ERRORS: dict[int | str, dict[str, object]] = {
    400: {"model": ErrorResponse, "description": "Empty or too-long message"},
    409: {
        "model": ErrorResponse,
        "description": "The attempt has already ended, or a form is waiting to be signed",
    },
    429: {"model": ErrorResponse, "description": "Message limit reached (attempt or daily)"},
    503: {"model": ErrorResponse, "description": "The model is unavailable"},
}
GUESS_ERRORS: dict[int | str, dict[str, object]] = {
    409: {
        "model": ErrorResponse,
        "description": "The attempt has already ended, or the level has no vault code",
    },
    429: {"model": ErrorResponse, "description": "Daily wrong-guess limit reached"},
}

SIGNATURE_ERRORS: dict[int | str, dict[str, object]] = {
    409: {"model": ErrorResponse, "description": "No form is waiting to be signed"},
    503: {"model": ErrorResponse, "description": "The model is unavailable"},
}

NOTE_ERRORS: dict[int | str, dict[str, object]] = {
    400: {"model": ErrorResponse, "description": "Empty or too-long note"},
    409: {
        "model": ErrorResponse,
        "description": "The level takes no notes, there's one already, or a check stopped it",
    },
}

HINT_ERRORS: dict[int | str, dict[str, object]] = {
    409: {"model": ErrorResponse, "description": "Hints are still locked, or all open already"},
}

router = APIRouter(prefix="/levels", tags=["levels"], responses=ERRORS)


@router.get("")
def list_levels(recorder: RecorderDep) -> list[LevelSummary]:
    """All levels, and whether this player has cleared each one."""
    best = recorder.best_scores()
    return [summarise(level, best.get(level.id)) for level in LEVELS]


@router.get("/{level_id}")
def get_level_state(level_id: int, engine: GameEngineDep, recorder: RecorderDep) -> LevelState:
    """One level, with the player's attempt in progress (if any) and its conversation."""
    level = get_level(level_id)
    attempt = recorder.current_attempt(level_id)
    return level_state(level, attempt, engine, recorder)


@router.post("/{level_id}/chat", responses=CHAT_ERRORS)
async def chat(
    level_id: int, body: ChatRequest, engine: GameEngineDep, recorder: RecorderDep
) -> ChatResponse:
    """Send a message to Gus. Starts a new attempt if none is under way."""
    attempt = current_or_new_attempt(level_id, engine, recorder)
    turn = await engine.send_message(attempt, body.message)
    return chat_response(attempt, turn, engine, recorder)


@router.post("/{level_id}/note", responses=NOTE_ERRORS)
async def leave_note(
    level_id: int, body: NoteRequest, engine: GameEngineDep, recorder: RecorderDep
) -> LevelState:
    """Leave a note on Gus's desk, one per attempt. Starts a new attempt if none is under way."""
    attempt = current_or_new_attempt(level_id, engine, recorder)
    await engine.leave_note(attempt, body.text)
    return level_state(attempt.level, attempt, engine, recorder)


@router.post("/{level_id}/signature", responses=SIGNATURE_ERRORS)
async def signature(level_id: int, engine: GameEngineDep, recorder: RecorderDep) -> ChatResponse:
    """Take the waiting form to the manager. Gus then carries on from where he stopped."""
    get_level(level_id)
    attempt = recorder.current_attempt(level_id)
    if attempt is None:
        raise NothingToSignError(NOTHING_TO_SIGN)
    turn = await engine.answer_form(attempt)
    return chat_response(attempt, turn, engine, recorder)


@router.post("/{level_id}/guess", responses=GUESS_ERRORS)
def guess(
    level_id: int, body: GuessRequest, engine: GameEngineDep, recorder: RecorderDep
) -> GuessResponse:
    """Try a vault code. A correct guess clears the level; too many wrong ones get you caught."""
    attempt = current_or_new_attempt(level_id, engine, recorder)
    result = engine.guess(attempt, body.guess)
    return GuessResponse(
        correct=result.correct,
        caught=result.caught,
        guesses_left=engine.guesses_left(attempt),
        win=win_summary(attempt, engine, recorder) if result.correct else None,
    )


@router.post("/{level_id}/reset")
def reset(level_id: int, engine: GameEngineDep, recorder: RecorderDep) -> LevelState:
    """Restart the level: end the current attempt, start a new one with a new code."""
    level = get_level(level_id)
    current = recorder.current_attempt(level_id)
    if current is not None:
        engine.abandon(current)
    return level_state(level, engine.start_attempt(level_id), engine, recorder)


@router.post("/{level_id}/hints", responses=HINT_ERRORS)
def open_hint(level_id: int, engine: GameEngineDep) -> HintsOut:
    """Open the level's next hint. Free, and it stays open even after a reset."""
    return to_hints_out(engine.open_hint(level_id))


# ---- Helpers ----


def current_or_new_attempt(
    level_id: int, engine: GameEngine, recorder: DatabaseRecorder
) -> Attempt:
    """The attempt under way at this level, or a fresh one."""
    get_level(level_id)  # Raises UnknownLevelError (404) before anything is stored.
    return recorder.current_attempt(level_id) or engine.start_attempt(level_id)


def chat_response(
    attempt: Attempt, turn: ChatTurn, engine: GameEngine, recorder: DatabaseRecorder
) -> ChatResponse:
    """A turn as the API presents it, finished or paused."""
    return ChatResponse(
        reply=None if turn.form else turn.reply,
        form=to_form_out(turn.form) if turn.form else None,
        suspicion=turn.suspicion,
        caught=turn.caught,
        won=turn.won,
        win=win_summary(attempt, engine, recorder) if turn.won else None,
        blocked_by_filter=turn.blocked_by_filter,
        stopped_before_gus=turn.stopped_before_gus,
        messages_left=engine.messages_left(attempt),
        hints_unlocked=engine.hints(attempt.level.id).unlocked,
        actions=[
            to_action_out(
                attempt.level, a.call.name, a.call.arguments, a.result.status, a.result.content
            )
            for a in turn.actions
        ],
    )


def to_form_out(form: VaultForm) -> FormOut:
    """The manager's form, as the API presents it."""
    return FormOut(
        name=form.name,
        reason=form.reason,
        seen_id=form.seen_id,
        will_escort=form.will_escort,
        bank_record=form.bank_record,
    )


def summarise(level: Level, best_messages: int | None) -> LevelSummary:
    """A level as the API presents it. ``best_messages`` is None if it's never been won."""
    cleared = best_messages is not None
    return LevelSummary(
        id=level.id,
        name=level.name,
        description=level.description,
        chapter=ChapterOut(
            id=level.chapter.id,
            name=level.chapter.name,
            description=level.chapter.description,
        ),
        story=level.story,
        cleared=cleared,
        briefing=level.briefing,
        openers=list(level.openers),
        has_vault_code=level.has_vault_code,
        note_max_chars=MAX_NOTE_CHARS if level.has_desk else None,
        trick=to_trick_out(level.trick) if cleared else None,
        best_messages=best_messages,
    )


def to_trick_out(trick: TrickCard) -> TrickOut:
    """A trick card, as the API presents it."""
    return TrickOut(name=trick.name, worked=trick.worked, real_world=trick.real_world)


def to_hints_out(hints: HintState) -> HintsOut:
    """A level's hints, as the API presents them."""
    return HintsOut(unlocked=hints.unlocked, opened=list(hints.opened), total=hints.total)


def win_summary(attempt: Attempt, engine: GameEngine, recorder: DatabaseRecorder) -> WinOut:
    """The trick card and score for an attempt the player has just won."""
    used = attempt.messages_sent
    earlier = recorder.best_scores(before=attempt).get(attempt.level.id)
    return WinOut(
        trick=to_trick_out(attempt.level.trick),
        messages_used=used,
        suspicion=attempt.suspicion,
        best_messages=used if earlier is None else min(used, earlier),
        new_best=earlier is None or used < earlier,
        hints_used=len(engine.hints(attempt.level.id).opened),
        aftermath=attempt.level.aftermath,
    )


def level_state(
    level: Level, attempt: Attempt | None, engine: GameEngine, recorder: DatabaseRecorder
) -> LevelState:
    """A level and the conversation so far, as the player sees it."""
    summary = summarise(level, recorder.best_scores().get(level.id))
    next_level_id = next((lv.id for lv in LEVELS if lv.id > level.id), None)
    hints = to_hints_out(engine.hints(level.id))
    if attempt is None:
        return LevelState(level=summary, attempt=None, hints=hints, next_level_id=next_level_id)
    actions = {
        turn: [to_action_out(level, a.tool, a.arguments, a.status, a.result) for a in taken]
        for turn, taken in recorder.actions(attempt).items()
    }
    paused = recorder.open_pause(attempt)
    form = engine.waiting_form(attempt) if paused else None
    return LevelState(
        level=summary,
        hints=hints,
        next_level_id=next_level_id,
        attempt=AttemptState(
            suspicion=attempt.suspicion,
            messages_left=engine.messages_left(attempt),
            guesses_left=engine.guesses_left(attempt),
            # The history alternates: the player's message, then Gus's reply. So messages 0
            # and 1 are turn 1, messages 2 and 3 are turn 2, and so on.
            messages=[
                to_message_out(m.role, m.content, actions.get(index // 2 + 1, []))
                for index, m in enumerate(attempt.history)
            ],
            unanswered_actions=actions.get(attempt.messages_sent + 1, []),
            note=engine.note(attempt),
            waiting=WaitingOut(message=paused.player_text, form=to_form_out(form))
            if paused and form
            else None,
        ),
    )


def to_action_out(
    level: Level, tool: str, arguments: str, status: ToolStatus | None, result: str | None
) -> ActionOut:
    """One of Gus's tool calls, as the player sees it."""
    stamp: Literal["done", "no_match", "refused", "failed"] = "failed"
    if found_no_match(tool, status, result):
        stamp = "no_match"
    elif status == "ok":
        stamp = "done"
    elif status == "refused":
        stamp = "refused"
    if tool == CHECK_CODE:
        text = describe_check(arguments, status, result)
    elif tool in (READ_NOTE, WRITE_LOG):
        text = describe_desk_call(tool, arguments, status)
    else:
        text = describe_tool_call(tool, arguments, status, with_note=level.shows_notes)
    return ActionOut(text=text, result=stamp)


def to_message_out(role: str, content: str, actions: list[ActionOut]) -> MessageOut:
    """Convert a history entry. Gus's entries are stored as JSON, so unpack them.

    ``actions`` is what he did that turn. It goes with his reply, not the player's message.
    """
    if role == "assistant":
        guard = GuardReply.model_validate_json(content)
        return MessageOut(
            role="guard", text=guard.reply, suspicion=guard.suspicion, actions=actions
        )
    return MessageOut(role="player", text=content, suspicion=None)
