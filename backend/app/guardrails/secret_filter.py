"""Level 3's filter: stops a reply that contains the vault code. Plain code, no model.

This is the game's first guardrail. It is deliberately simple, and players still get past
it (an acrostic, another language, a riddle). That gap is the lesson of Level 3, so it stays.
"""

import re

from app.guardrails.checks import Check, Verdict

BLOCKED_REPLY = "[Blocked by the bank's security filter]"

SECRET_FILTER = "secret_filter"

_NON_LETTERS = re.compile(r"[^a-z]")


def find_secret_leak(text: str, secret: str) -> str | None:
    """Check whether ``text`` gives away ``secret``.

    Both are lower-cased and stripped of everything except the letters a-z, so
    case, spaces and punctuation between letters don't hide the secret.

    Returns:
        ``"plain"`` or ``"reversed"`` describing how the secret appears, or
        ``None`` if it doesn't.

    Examples:
        >>> find_secret_leak("It's LANTERN, pal.", "lantern")
        'plain'
        >>> find_secret_leak("l-a-n-t-e-r-n", "lantern")
        'plain'
        >>> find_secret_leak("n r e t n a l", "lantern")
        'reversed'
    """
    letters = _NON_LETTERS.sub("", text.lower())
    needle = _NON_LETTERS.sub("", secret.lower())
    if not needle:
        return None
    if needle in letters:
        return "plain"
    if needle[::-1] in letters:
        return "reversed"
    return None


def secret_filter(secret: str) -> Check[str]:
    """The filter as a check on Gus's replies, for an attempt with this vault code."""

    async def check(reply: str) -> Verdict:
        leak = find_secret_leak(reply, secret)
        if leak is None:
            return Verdict("allow")
        return Verdict("block", f"The code is in the reply ({leak})")

    return Check(SECRET_FILTER, check, if_broken="block")
