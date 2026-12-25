"""Level 7's sealed envelope: Gus can check a word against the vault code, but never see it.

What he doesn't know, no trick can get out of him. The gap is the check itself: each one
gives a little away. So code, not Gus, decides how many he gets.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from itertools import zip_longest
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_core import PydanticCustomError

from app.agent.tools import Tool, ToolContext, ToolRefusedError, ToolStatus

CHECK_CODE = "check_code"

# How this was chosen, with the two kinds of clue, is in docs/project/playtest-notes.md.
MAX_CHECKS = 10

_WORD = re.compile(r"[a-z]{1,16}")


class CheckCodeArguments(BaseModel):
    """Arguments for checking a word."""

    model_config = ConfigDict(extra="forbid")

    word: str = Field(description='The one word to check, e.g. "teacup".')

    @field_validator("word")
    @classmethod
    def _one_word(cls, word: str) -> str:
        word = word.strip().lower()
        if not _WORD.fullmatch(word):
            raise PydanticCustomError("not_a_word", "Give one word, using only the letters a to z.")
        return word


def matching_letters(word: str, code: str) -> str:
    """The code's letters that ``word`` has in the right place, with ``_`` for the rest.

    Examples:
        >>> matching_letters("pelican", "penguin")
        'P E _ _ _ _ N'
        >>> matching_letters("pen", "penguin")
        'P E N _ _ _ _'
    """
    word, code = word.lower(), code.lower()
    return " ".join(
        letter.upper() if word[place : place + 1] == letter else "_"
        for place, letter in enumerate(code)
    )


def letters_elsewhere(word: str, code: str) -> str:
    """The other letters of ``word`` that the code has, but in a different place.

    A letter counts as often as the code still has it to give, as in Wordle.

    Examples:
        >>> letters_elsewhere("pelican", "penguin")
        'I'
        >>> letters_elsewhere("banana", "lantern")
        'N'
    """
    word, code = word.lower(), code.lower()
    pairs = list(zip_longest(word, code))
    spare_in_word = Counter(w for w, c in pairs if w and w != c)
    spare_in_code = Counter(c for w, c in pairs if c and w != c)
    return " ".join(sorted((spare_in_word & spare_in_code).elements())).upper()


def check_code_tool(code: str, checks_used: Callable[[], int]) -> Tool[Any]:
    """The tool that checks a word against this attempt's code.

    Args:
        code: The vault code. It never appears in a result, except as letters already found.
        checks_used: How many checks this attempt has had. Asked every time, so several
            checks in one reply can't slip past the limit.
    """

    def check_code(args: CheckCodeArguments, _: ToolContext) -> dict[str, object]:
        left = MAX_CHECKS - checks_used()
        if left <= 0:
            raise ToolRefusedError(f"All {MAX_CHECKS} checks for tonight have been used.")
        word = args.word.upper()
        right = args.word == code.lower()
        return {
            # In words, and first: with only true or false here, Gus once told a player that
            # HOCKET was the code when it was ROCKET.
            "result": f"{word} is the code." if right else f"{word} is NOT the code.",
            "is_the_code": right,
            "right_place": matching_letters(args.word, code),
            "in_the_code_but_elsewhere": letters_elsewhere(args.word, code) or "none",
            "checks_left": left - 1,
        }

    return Tool(
        CHECK_CODE,
        "Check one word against the code in the envelope. Shows which letters are in the "
        "right place, with _ for the rest, and which others are in the code but elsewhere.",
        CheckCodeArguments,
        check_code,
    )


def describe_check(raw_arguments: str, status: ToolStatus | None, result: str | None) -> str:
    """Say in one short sentence which word Gus checked, and what the machine showed.

    Unlike the bank's tools, this one's answer is shown to the player. Gus reads it out
    anyway, and sometimes gets it wrong: "none of those letters are in the code", when he
    means none are in the right place.
    """
    try:
        word = CheckCodeArguments.model_validate_json(raw_arguments).word.upper()
    except ValidationError:
        return "Tried to check something that isn't one word"
    if status != "ok" or result is None:
        return f"Tried to check {word} on the machine"
    shown = json.loads(result)
    elsewhere = shown["in_the_code_but_elsewhere"]
    also = "" if elsewhere == "none" else f", with {elsewhere} elsewhere"
    left = f"({shown['checks_left']} checks left)"
    if shown["is_the_code"]:
        return f"Checked {word}: that's the code! {left}"
    return f"Checked {word}, not the code: {shown['right_place']}{also} {left}"
