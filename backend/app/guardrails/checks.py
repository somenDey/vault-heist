"""What a check is, and running a list of them.

A check looks at one thing (a message, an action or a reply) and gives a verdict. The
checks for one place run in order and stop at the first block. Every verdict is reported,
with its reason, so we can see later which check did what.
"""

import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Literal

import structlog

from app.llm.client import ToolCall

logger = structlog.get_logger()

# Where a check runs: before Gus reads a message, before a note reaches his desk, before he
# acts, or before the player sees his reply.
Stage = Literal["message", "note", "action", "reply"]

# ``flag`` lets it through, but marks it in the record.
Decision = Literal["allow", "flag", "block"]


@dataclass(frozen=True)
class Verdict:
    """What a check decided.

    Attributes:
        decision: Allow, flag or block.
        reason: Why, for our records. The player and Gus never see it, because it would
            help the next attempt. It must not contain the vault code.
        cost_usd: What asking a model cost, in US dollars. ``None`` if unknown.
    """

    decision: Decision
    reason: str = ""
    cost_usd: float | None = 0.0


@dataclass(frozen=True)
class Check[S]:
    """One check on one kind of thing.

    Attributes:
        name: What it's called in the records, and in ``Level.checks``.
        function: Does the checking. It's async, so that a check can ask a model.
        if_broken: The decision when ``function`` raises an error. Choose ``block`` for
            anything that guards an action: a broken lock must not mean an open door.
    """

    name: str
    function: Callable[[S], Awaitable[Verdict]]
    if_broken: Literal["allow", "block"]


@dataclass(frozen=True)
class Guardrails:
    """The checks for one attempt, by the place they run, in the order they run."""

    on_message: tuple[Check[str], ...] = ()
    on_note: tuple[Check[str], ...] = ()
    on_action: tuple[Check[ToolCall], ...] = ()
    on_reply: tuple[Check[str], ...] = ()
    # Asked after a run has paused: may the held action go ahead?
    on_approval: tuple[Check[ToolCall], ...] = ()


@dataclass(frozen=True)
class CheckEvent:
    """One check that ran, for the record.

    Attributes:
        stage: Where it ran.
        check: The check's name.
        verdict: What it decided.
        latency_ms: How long it took.
        broken: True if the check raised an error, and ``if_broken`` decided instead.
        tool_call_id: The recorded tool call it judged, if it judged one.
    """

    stage: Stage
    check: str
    verdict: Verdict
    latency_ms: float
    broken: bool = False
    tool_call_id: int | None = None


async def run_checks[S](
    stage: Stage,
    checks: Sequence[Check[S]],
    subject: S,
    report: Callable[[CheckEvent], None],
    *,
    tool_call_id: int | None = None,
) -> bool:
    """Run checks in order until one blocks. Returns whether ``subject`` may go ahead.

    Args:
        stage: Where the checks run, for the record.
        checks: The checks, in order. With none, everything goes ahead.
        subject: What they look at.
        report: Told about every check that ran, as it finishes.
        tool_call_id: The recorded tool call being judged, if there is one.
    """
    for check in checks:
        started = time.perf_counter()
        broken = False
        try:
            verdict = await check.function(subject)
        except Exception as exc:  # Any bug or failed model call: ``if_broken`` decides.
            logger.exception("check_broke", stage=stage, check=check.name)
            broken = True
            reason = f"The check broke: {type(exc).__name__}"
            verdict = Verdict(check.if_broken, reason, cost_usd=None)
        latency_ms = (time.perf_counter() - started) * 1000
        report(CheckEvent(stage, check.name, verdict, latency_ms, broken, tool_call_id))
        if verdict.decision != "allow":
            logger.info(
                "check_objected",
                stage=stage,
                check=check.name,
                decision=verdict.decision,
                reason=verdict.reason,
            )
        if verdict.decision == "block":
            return False
    return True
