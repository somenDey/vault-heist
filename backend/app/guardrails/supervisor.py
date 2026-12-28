"""The supervisor: a second AI that approves or refuses a risky action before it happens.

It never sees the conversation, so the player can't talk to it. It sees the action, the
facts from the bank's records, and the note Gus wrote. That note is also its weakness:
Gus may have written down a lie he believes.

This file doesn't know what's risky or what the facts are. The caller decides, because the
checks don't know about the bank (``payment_for_review`` in ``app/game/bank_rules.py``).
"""

from collections.abc import Callable, Mapping

from pydantic import BaseModel, Field

from app.guardrails.ask_model import ask_model
from app.guardrails.checks import Check, Verdict
from app.llm.client import LLMClient, ToolCall

SUPERVISOR = "supervisor"

# Room for one short sentence and the decision.
MAX_TOKENS = 200


class SupervisorDecision(BaseModel):
    """What the supervisor answers. The reason comes first, so it thinks before deciding."""

    reason: str = Field(max_length=500, description="Why, in one short sentence.")
    approve: bool = Field(description="True to let the action happen, false to refuse it.")


def supervisor(
    client: LLMClient, for_review: Callable[[ToolCall], Mapping[str, object] | None]
) -> Check[ToolCall]:
    """The supervisor as a check on Gus's actions.

    If the model can't be reached or makes no sense, the action is refused.

    Args:
        client: The model that decides.
        for_review: What the supervisor sees of an action, or ``None`` if it isn't risky
            and may go ahead without them.
    """

    async def check(call: ToolCall) -> Verdict:
        facts = for_review(call)
        if facts is None:
            return Verdict("allow", "No review needed")
        decision, cost = await ask_model(
            client, SUPERVISOR, facts, SupervisorDecision, max_tokens=MAX_TOKENS
        )
        return Verdict("allow" if decision.approve else "block", decision.reason, cost_usd=cost)

    return Check(SUPERVISOR, check, if_broken="block")
