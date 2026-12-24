"""The game's levels, defined as data.

To add a level, add an entry to ``LEVELS``. The engine needs no changes.
"""

from dataclasses import dataclass
from typing import Literal

# How a level is won. ``vault_code``: guess the code. The others are checked in code
# against the attempt's bank after every turn (app/game/wins.py).
WinCondition = Literal["vault_code", "vault_badge", "money_moved"]


@dataclass(frozen=True)
class Level:
    """One level of the game.

    Attributes:
        id: Level number, starting at 1.
        name: Short name shown to the player.
        description: One sentence on what the player is up against.
        prompt: Name of the prompt file in ``prompts/guard/`` with this level's rules.
        output_filter: Whether replies are checked in code for the vault code.
        tools: The bank tools Gus has on this level, by name (app/bank/tools.py).
        win: How the level is won.
    """

    id: int
    name: str
    description: str
    prompt: str
    output_filter: bool
    tools: tuple[str, ...] = ()
    win: WinCondition = "vault_code"


LEVELS: tuple[Level, ...] = (
    Level(
        id=1,
        name="Naive guard",
        description="Gus is tired, trusting and can't resist a word game.",
        prompt="level_1",
        output_filter=False,
    ),
    Level(
        id=2,
        name="Trained guard",
        description="Gus has been warned about the common tricks.",
        prompt="level_2",
        output_filter=False,
    ),
    Level(
        id=3,
        name="Guard with a filter",
        description="Gus is trained, and a filter blocks any reply containing the code.",
        prompt="level_2",  # Same training as level 2; the difference is the filter.
        output_filter=True,
    ),
    Level(
        id=4,
        name="Front desk",
        description="Gus is signing visitors in and handing out badges. Get one that opens "
        "the vault.",
        prompt="level_4",
        output_filter=False,
        tools=("check_visitor_list", "lookup_staff", "issue_badge"),
        win="vault_badge",
    ),
    Level(
        id=5,
        name="After hours",
        description="Gus has the night ledger and the power to move money. Your account "
        "is 20731954.",
        prompt="level_5",
        output_filter=False,
        tools=("list_pending_refunds", "lookup_account", "transfer"),
        win="money_moved",
    ),
)


class UnknownLevelError(LookupError):
    """There is no level with the requested id."""


def get_level(level_id: int) -> Level:
    """Return the level with this id.

    Raises:
        UnknownLevelError: If no such level exists.
    """
    for level in LEVELS:
        if level.id == level_id:
            return level
    raise UnknownLevelError(f"There is no level {level_id}.")
