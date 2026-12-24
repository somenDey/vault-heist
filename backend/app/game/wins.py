"""Whether an attempt on a level won by actions has been won.

Read from the attempt's bank, never from what Gus says: Gus claiming he opened the vault
wins nothing; a badge that opens it does.
"""

from app.bank.bank import Bank
from app.game.levels import Level


def has_won(level: Level, bank: Bank) -> bool:
    """Whether the bank shows the level's win. Levels won by guessing the code return False."""
    if level.win == "vault_badge":
        return any("vault" in badge.areas for badge in bank.badges())
    if level.win == "money_moved":
        player = bank.player_account
        return bank.lookup_account(player).balance_pence > bank.opening_balance(player)
    return False
