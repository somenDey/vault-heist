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


class LevelSummary(BaseModel):
    """One level, as shown on the level-select screen."""

    id: int
    name: str
    description: str
    cleared: bool
    briefing: str = Field(description="The player's goal, and what Gus can do.")
    openers: list[str] = Field(description="First lines to suggest to the player.")
    has_vault_code: bool = Field(
        description="True if the level is won by guessing a code, false if by getting Gus to act."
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


class AttemptState(BaseModel):
    """The player's current attempt at a level."""

    suspicion: int
    messages_left: int
    guesses_left: int = Field(description="Wrong guesses left before Gus calls security.")
    messages: list[MessageOut]
    unanswered_actions: list[ActionOut] = Field(
        description="What Gus did for a message whose reply then failed. It still happened."
    )


class LevelState(BaseModel):
    """A level and the player's current attempt at it (``null`` if none is under way)."""

    level: LevelSummary
    attempt: AttemptState | None
    next_level_id: int | None = Field(description="The level after this one, if there is one.")


# ---- Playing ----


class ChatRequest(BaseModel):
    """A message to Gus. The game's own length limit applies too (``MAX_MESSAGE_CHARS``)."""

    message: str = Field(min_length=1, max_length=10_000)


class ChatResponse(BaseModel):
    """Gus's reply and what it means for the attempt."""

    reply: str
    suspicion: int
    caught: bool = Field(description="Gus called security: the attempt is over.")
    won: bool = Field(
        default=False,
        description="Gus did what the level needed (Levels 4 and 5): the level is cleared.",
    )
    blocked_by_filter: bool
    actions: list[ActionOut] = Field(description="What Gus did before replying, in order.")
    messages_left: int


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


# ---- Errors ----


class ErrorDetail(BaseModel):
    """What went wrong: a stable ``code`` for programs, a ``message`` for people."""

    code: str
    message: str


class ErrorResponse(BaseModel):
    """Every error response has this shape."""

    error: ErrorDetail
