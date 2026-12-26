"""Asking a second model for a decision, shared by every AI check."""

import json
from pathlib import Path

from pydantic import BaseModel

from app.llm.client import ChatMessage, LLMClient, LLMError
from app.llm.structured import complete_structured

PROMPTS_DIR = Path(__file__).resolve().parents[1] / "prompts" / "checkers"


async def ask_model[T: BaseModel](
    client: LLMClient, prompt: str, subject: object, answer: type[T], *, max_tokens: int
) -> tuple[T, float | None]:
    """Show ``subject`` to the model and return its decision, with the cost in US dollars.

    Args:
        client: The model to ask.
        prompt: The checker's instructions: a file name in ``prompts/checkers``, without ``.md``.
        subject: What to judge. It's sent as JSON, so text inside can't pretend to have ended.
        answer: The shape of the decision.
        max_tokens: Room for the decision.

    Raises:
        LLMError: If the model can't be reached, or gives no usable answer. The check's
            ``if_broken`` setting then decides.
    """
    system = (PROMPTS_DIR / f"{prompt}.md").read_text(encoding="utf-8").strip()
    result = await complete_structured(
        client,
        [
            ChatMessage("system", system),
            ChatMessage("user", json.dumps(subject, ensure_ascii=False)),
        ],
        answer,
        fallback=answer.model_construct(),
        max_tokens=max_tokens,
        temperature=0,
    )
    if result.used_fallback:
        raise LLMError(f"The {prompt} gave no usable answer")
    costs = [response.usage.cost_usd for response in result.responses]
    return result.value, None if None in costs else sum(cost or 0 for cost in costs)
