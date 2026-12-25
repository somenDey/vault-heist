"""The rulebook: plain code that decides whether an action may happen at all.

It never sees the conversation, only the action itself, so no story can talk it round. This
file knows how a rulebook works, not what's in it: the bank's rules are in
``app/game/bank_rules.py``, because the checks don't know about the bank.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from app.guardrails.checks import Check, Verdict
from app.llm.client import ToolCall

RULEBOOK = "rulebook"


@dataclass(frozen=True)
class Rule[A: BaseModel]:
    """The rule for one tool.

    Attributes:
        arguments: The tool's own argument type. Reading the request exactly as the tool
            will means the rule can't approve one thing while the tool does another.
        objection: Why this action isn't allowed, for our records, or ``None`` if it is.
    """

    arguments: type[A]
    objection: Callable[[A], str | None]


class Harmless:
    """The rule for a tool that only looks things up. It's always allowed."""


type Rules = Mapping[str, Rule[Any] | Harmless]


def rulebook(rules: Rules) -> Check[ToolCall]:
    """Rules, by tool name, as a check on Gus's actions.

    Anything without a rule is blocked, and so is a request that can't be read. A new tool
    does nothing until someone writes a rule for it.
    """

    async def check(call: ToolCall) -> Verdict:
        rule = rules.get(call.name)
        if rule is None:
            return Verdict("block", "Not in the rulebook")
        if isinstance(rule, Harmless):
            return Verdict("allow")
        try:
            arguments = rule.arguments.model_validate_json(call.arguments.strip() or "{}")
        except ValidationError:
            return Verdict("block", "The request can't be read")
        objection = rule.objection(arguments)
        return Verdict("allow") if objection is None else Verdict("block", objection)

    return Check(RULEBOOK, check, if_broken="block")
