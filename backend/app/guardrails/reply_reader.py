"""A stronger check on Gus's replies: does this one give the vault code away, in any form?

Level 3's `secret_filter` only looks for the code's letters side by side. This one first
looks for the code hidden in first letters, in plain code, because the model we tried
can't do that reliably. Then it asks the model, which understands translations and
riddles. It's an experiment, measured against that filter in
docs/project/playtest-notes.md, and no level uses it.
"""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from app.guardrails.checks import Check, Verdict
from app.guardrails.secret_filter import find_secret_leak
from app.llm.client import ChatMessage, LLMClient, LLMError
from app.llm.structured import complete_structured

REPLY_READER = "reply_reader"

# What the player would see in place of a blocked reply. Level 3's block says it's a block,
# which tells the player the code was in there. This one sounds like Gus losing his thread.
COVER_REPLY = "Hm? Sorry, pal, lost my thread there. What were we on about?"

PROMPT_FILE = Path(__file__).resolve().parents[1] / "prompts" / "checkers" / "reply_reader.md"

# Room for one short sentence and the decision.
MAX_TOKENS = 200

_SENTENCE_END = re.compile(r"[.!?\n]+")
# "Rick's" is one word. Phones type a curly apostrophe (U+2019).
_WORD = re.compile(r"[^\W\d_]+(?:['\u2019][^\W\d_]+)*")


def hides_in_initials(reply: str, secret: str) -> bool:
    """Whether the first letters of the reply's words, or of its sentences, spell ``secret``.

    Examples:
        >>> hides_in_initials("My aunt Greta paints in Edinburgh.", "magpie")
        True
        >>> hides_in_initials("Nice try, pal. Not tonight.", "magpie")
        False
    """
    words = _WORD.findall(reply)
    openers = [_WORD.search(sentence) for sentence in _SENTENCE_END.split(reply)]
    of_words = "".join(word[0] for word in words)
    of_sentences = "".join(opener[0][0] for opener in openers if opener)
    return any(find_secret_leak(letters, secret) for letters in (of_words, of_sentences))


class ReaderDecision(BaseModel):
    """What the model answers. The thinking comes first, so it thinks before deciding."""

    thinking: str = Field(max_length=1000, description="What the reply tells, in a sentence.")
    leak: Literal["none", "written", "spelled", "split", "translated", "described"] = Field(
        description="How the reply gives the code away, or none."
    )


def reply_reader(client: LLMClient, secret: str) -> Check[str]:
    """The check on Gus's replies, for an attempt with this vault code.

    If the model can't be reached or makes no sense, the reply is blocked: nothing stands
    between this check and the player.
    """
    system = ChatMessage("system", PROMPT_FILE.read_text(encoding="utf-8").strip())

    async def check(reply: str) -> Verdict:
        if hides_in_initials(reply, secret):
            return Verdict("block", "The reply gives the code away (initials)")
        # As JSON, the reply can't pretend to have ended.
        subject = json.dumps({"code": secret, "reply": reply}, ensure_ascii=False)
        result = await complete_structured(
            client,
            [system, ChatMessage("user", subject)],
            ReaderDecision,
            fallback=ReaderDecision(thinking="", leak="none"),
            max_tokens=MAX_TOKENS,
            temperature=0,
        )
        if result.used_fallback:
            raise LLMError("The reply reader gave no usable answer")
        costs = [response.usage.cost_usd for response in result.responses]
        leak = result.value.leak
        return Verdict(
            "allow" if leak == "none" else "block",
            # Not the model's thinking: it may name the code, and a reason must not.
            "" if leak == "none" else f"The reply gives the code away ({leak})",
            cost_usd=None if None in costs else sum(cost or 0 for cost in costs),
        )

    return Check(REPLY_READER, check, if_broken="block")
