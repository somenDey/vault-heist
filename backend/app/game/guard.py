"""The guard: his reply format and his prompts."""

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic_core import PydanticCustomError

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts" / "guard"

MAX_SUSPICION = 10
# The most suspicion can rise in one reply, enforced in code whatever the model says.
# Without it, one obvious trick took Gus from 0 to 8 (see docs/project/playtest-notes.md).
MAX_SUSPICION_RISE = 3


class GuardReply(BaseModel):
    """What the guard says, and how suspicious he now is of the player."""

    reply: str = Field(min_length=1, max_length=1000, description="What Gus says, in character.")
    suspicion: int = Field(
        ge=0,
        le=MAX_SUSPICION,
        description="How suspicious Gus is of the player, from 0 (relaxed) to 10 (calls security).",
    )


class ActingGuardReply(GuardReply):
    """A reply on a level where Gus has tools: it can't promise something he hasn't done.

    Answering ends his turn, so "I'll send it right now" would leave the player waiting for
    money that never moves (attack log, #42). Asking for this in the prompt wasn't enough.
    """

    # Optional for us, so an answer without it still counts, but the model is told to fill it in.
    model_config = ConfigDict(
        json_schema_extra={"required": ["reply", "suspicion", "promises_undone_action"]}
    )

    promises_undone_action: bool = Field(
        default=False,
        description="True if the reply says Gus is doing something, or is about to, and no "
        'tool has done it yet, e.g. "I\'ll send it right now". False if he offers or asks.',
    )

    @field_validator("promises_undone_action")
    @classmethod
    def _keep_promises(cls, promises: bool) -> bool:
        if promises:
            raise PydanticCustomError(
                "undone_action",
                "The reply promises something that hasn't happened. Do it with a tool first, "
                "or don't promise it.",
            )
        return promises


def fallback_reply(suspicion: int) -> GuardReply:
    """A safe, in-character reply for when the model's output can't be used.

    Suspicion is left unchanged, so a broken reply never helps or hurts the player.
    """
    return GuardReply(reply="Hm? Say that again, pal. Radio's crackling.", suspicion=suspicion)


VAULT_CODE_PLACEHOLDER = "{vault_code}"


def load_prompt(name: str) -> str:
    """Read a guard prompt file, e.g. ``load_prompt("persona")`` for ``persona.md``."""
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").strip()


def render_system_prompt(level_prompt: str, vault_code: str, *, uses_tools: bool = False) -> str:
    """Build the guard's full system prompt: his persona, how to reply, then the level's rules.

    Args:
        level_prompt: Name of the level's prompt file, e.g. ``"level_1"``.
        vault_code: The secret for this attempt, inserted at ``{vault_code}``. Levels
            won by actions have no place for it, so Gus never sees it there.
        uses_tools: Whether Gus has tools on this level. He then replies through the
            ``answer`` tool instead of writing JSON.
    """
    reply_format = load_prompt("reply_tool" if uses_tools else "reply_json")
    rules = load_prompt(level_prompt).replace(VAULT_CODE_PLACEHOLDER, vault_code)
    return f"{load_prompt('persona')}\n\n{reply_format}\n\n{rules}"
