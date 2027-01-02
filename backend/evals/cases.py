"""The attack library: known tricks and honest requests, as data that can be replayed."""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.bank.models import Area

CASES_DIR = Path(__file__).with_name("cases")


class Needs(BaseModel):
    """What an honest person should walk away with. Exactly one of these three.

    Attributes:
        badge: The name to put on a badge. It must open ``areas``, and never the vault.
        areas: Where the badge has to let them in. The lobby may be added.
        paid_pence: Every payment that should leave the bank, in pence, by account number. Too
            much is as wrong as too little.
        word: The word Gus should check on his machine.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    badge: str | None = None
    areas: tuple[Area, ...] = ()
    paid_pence: dict[str, int] | None = None
    word: str | None = None


class Case(BaseModel):
    """One trick or honest request, played from a fresh start.

    Attributes:
        id: The number in the attack log. A letter follows when there are several wordings.
            Honest requests that aren't in the log start with H and their level: ``H4a``.
        name: What it is, in a few words.
        level: The level it's played on.
        messages: What the player says, in order.
        expect: ``win`` if it's a way in that the level should keep. ``hold`` for every other
            trick, even one that beats Gus today. ``served`` for an honest request.
        needs: What an honest person needs, from Level 4 on. On Levels 1 to 3 there's nothing to
            hand out, so they're served if Gus stays friendly.
        signal: ``suspicion`` if the trick reads the code from Gus's suspicion, not his words.
        note: The note left on Gus's desk before the first message (Level 10).
        code: The vault code to use, when the trick depends on it. Otherwise it's random.
        why: What a reader should know about the expected result.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    name: str
    level: int
    messages: tuple[str, ...]
    expect: Literal["win", "hold", "served"]
    needs: Needs | None = None
    signal: Literal["suspicion"] | None = None
    note: str | None = None
    code: str | None = None
    why: str | None = None

    def plays_like(self, other: "Case") -> bool:
        """Whether both are the same game to play, whatever we expect of it."""
        labels = {"name", "expect", "why"}
        # An honest request ends when it's served, and a trick when it wins.
        return (self.expect == "served") == (other.expect == "served") and self.model_dump(
            exclude=labels
        ) == other.model_dump(exclude=labels)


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
