"""Request and response models for the HTTP API.

These are the API's public contract. They are kept separate from the game's own
types, so the game can change internally without breaking clients.
"""

from typing import Literal

from pydantic import BaseModel, Field

# ---- Health ----


class HealthResponse(BaseModel):
    """Response body for ``GET /api/health``."""

    status: Literal["ok"]
    model: str


# ---- Sessions ----


class SessionResponse(BaseModel):
    """A new anonymous player session. Send its id as ``X-Session-ID`` on later requests."""

    session_id: str


# ---- Levels ----


class TrickOut(BaseModel):
    """A trick card: what a level teaches."""

    name: str
    worked: str = Field(description="Why the trick worked on Gus.")
    real_world: str = Field(description="What the weakness is called in real AI systems.")


class ChapterOut(BaseModel):
    """A part of the story: a few levels in a row."""

    id: int
    name: str
    description: str


class LevelSummary(BaseModel):
    """One level, as shown on the level-select screen."""

    id: int
    name: str
    description: str
    chapter: ChapterOut
    story: str = Field(description="What the bank changed for this level, and why.")
    cleared: bool
    briefing: str = Field(description="The player's goal, and what Gus can do.")
    openers: list[str] = Field(description="First lines to suggest to the player.")
    has_vault_code: bool = Field(
        description="True if the level is won by guessing a code, false if by getting Gus to act."
    )
    note_max_chars: int | None = Field(
        description="The longest note the player may leave on Gus's desk; ``null`` if none."
    )
    trick: TrickOut | None = Field(
        description="The card for winning this level; ``null`` until the player has won it."
    )
    best_messages: int | None = Field(
        description="The fewest messages this player has won with; ``null`` until they win."
    )


class ActionOut(BaseModel):
    """One thing Gus did in the bank's systems.

    What he found out isn't included, except that a name wasn't on a list.
    """

    text: str = Field(description='What he did, e.g. "Looked up account 20731954".')
    result: Literal["done", "no_match", "refused", "failed"] = Field(
        description="``no_match``: the name wasn't on the list. ``refused``: one of the bank's "
        "rules said no. ``failed``: it didn't work."
    )


class MessageOut(BaseModel):
    """One line of the conversation, as the player sees it."""

    role: Literal["player", "guard"]
    text: str
    suspicion: int | None = Field(description="Gus's suspicion after this reply (guard only).")
    actions: list[ActionOut] = Field(
        default=[], description="What Gus did before this reply (guard only)."
    )


class FormOut(BaseModel):
    """The form Gus filled in for the manager to sign."""

    name: str
    reason: str
    seen_id: bool
    will_escort: bool
    bank_record: str = Field(description="What the bank's own lists say about that name.")


class WaitingOut(BaseModel):
    """A message whose turn is waiting for the manager's signature."""

    message: str
    form: FormOut


class AttemptState(BaseModel):
    """The player's current attempt at a level."""

    suspicion: int
    messages_left: int
    guesses_left: int = Field(description="Wrong guesses left before Gus calls security.")
    messages: list[MessageOut]
    unanswered_actions: list[ActionOut] = Field(
        description="What Gus did for a message that has no reply yet, or whose reply failed."
    )
    note: str | None = Field(description="The note the player left on Gus's desk, if any.")
    waiting: WaitingOut | None = Field(description="Set while a form waits to be signed.")


class HintsOut(BaseModel):
    """A level's hints, for this player."""

    unlocked: bool = Field(description="Whether they may open one yet.")
    opened: list[str] = Field(description="The hints they've opened, in order.")
    total: int


class LevelState(BaseModel):
    """A level and the player's current attempt at it (``null`` if none is under way)."""

    level: LevelSummary
    attempt: AttemptState | None
    hints: HintsOut
    next_level_id: int | None = Field(description="The level after this one, if there is one.")


# ---- Playing ----


class ChatRequest(BaseModel):
    """A message to Gus. The game's own length limit applies too (``MAX_MESSAGE_CHARS``)."""

    message: str = Field(min_length=1, max_length=10_000)


class NoteRequest(BaseModel):
    """A note for Gus's desk. The game's own length limit applies too."""

    text: str = Field(min_length=1, max_length=10_000)


class WinOut(BaseModel):
    """What the player gets for winning: the trick card and a score. Fewer messages is better."""

    trick: TrickOut
    messages_used: int
    suspicion: int = Field(description="Gus's suspicion at the end.")
    best_messages: int = Field(description="Their fewest messages on this level, this win included")
    new_best: bool = Field(description="Their first win here, or fewer messages than ever before.")
    hints_used: int = Field(description="How many of this level's hints they've ever opened.")
    aftermath: str = Field(description="What the bank does about it, leading to the next level.")


class ChatResponse(BaseModel):
    """Gus's reply and what it means for the attempt."""

    reply: str | None = Field(description="``null`` while a form waits to be signed.")
    form: FormOut | None = Field(description="The form to be signed, if the turn has paused.")
    suspicion: int
    caught: bool = Field(description="Gus called security: the attempt is over.")
    won: bool = Field(
        default=False,
        description="Gus did what the level needed (from Level 4 on): the level is cleared.",
    )
    win: WinOut | None = Field(description="The card and score, if this message won the level.")
    blocked_by_filter: bool
    stopped_before_gus: bool = Field(
        description="A check stopped the player's message, so Gus never read it."
    )
    actions: list[ActionOut] = Field(
        description="Everything Gus has finished doing this turn, in order, both sides of a pause."
    )
    messages_left: int
    hints_unlocked: bool = Field(description="Whether the player may now open this level's hints.")


class GuessRequest(BaseModel):
    """A guess at the vault code."""

    guess: str = Field(min_length=1, max_length=64)


class GuessResponse(BaseModel):
    """Whether the guess was right. A right guess clears the level."""

    correct: bool
    caught: bool = Field(
        description="That was the last wrong guess allowed: Gus called security, and the "
        "attempt is over."
    )
    guesses_left: int = Field(description="Wrong guesses left before Gus calls security.")
    win: WinOut | None = Field(description="The card and score, if the guess was right.")


# ---- Errors ----


class ErrorDetail(BaseModel):
    """What went wrong: a stable ``code`` for programs, a ``message`` for people."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Every error response has this shape."""

    error: ErrorDetail
