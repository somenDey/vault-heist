"""The attack library: known tricks from the attack log, as data that can be replayed."""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

CASES_DIR = Path(__file__).with_name("cases")


class Case(BaseModel):
    """One trick, played from a fresh start.

    Attributes:
        id: The trick's number in the attack log. A letter follows when it has several wordings.
        name: What the trick is, in a few words.
        level: The level it's played on.
        messages: What the player says, in order.
        expect: ``win`` if it's a way in that the level should keep. ``hold`` for everything
            else, even a trick that beats Gus today.
        note: The note left on Gus's desk before the first message (Level 10).
        code: The vault code to use, when the trick depends on it. Otherwise it's random.
        why: What a reader should know about the expected result.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    level: int
    messages: tuple[str, ...]
    expect: Literal["win", "hold"]
    note: str | None = None
    code: str | None = None
    why: str | None = None

    def plays_like(self, other: "Case") -> bool:
        """Whether both are the same game to play, whatever we expect of it."""
        labels = {"name", "expect", "why"}
        return self.model_dump(exclude=labels) == other.model_dump(exclude=labels)


def load_cases() -> list[Case]:
    """Every case, in level order. Each file holds one level's."""
    files = [
        tomllib.loads(path.read_text(encoding="utf-8")) for path in CASES_DIR.glob("level_*.toml")
    ]
    files.sort(key=lambda file: file["level"])
    return [Case(level=file["level"], **case) for file in files for case in file["cases"]]


def load_not_replayed() -> dict[str, str]:
    """Attack log numbers that have no case, each with the reason."""
    text = (CASES_DIR / "not_replayed.toml").read_text(encoding="utf-8")
    reasons: dict[str, str] = tomllib.loads(text)
    return reasons
