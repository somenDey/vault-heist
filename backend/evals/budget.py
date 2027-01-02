"""Counts what a run spends, and stops it at a limit."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import BaseModel

from app.llm.client import ChatMessage, LLMClient, LLMResponse, ToolChoice, ToolSpec


class SpendingError(Exception):
    """The run must stop: the limit is reached, or a call's price isn't known."""


@dataclass
class Budget:
    """What a run has spent, shared by every model in it."""

    limit_usd: float
    spent_usd: float = 0.0

    @property
    def is_spent(self) -> bool:
        """Whether the limit is reached."""
        return self.spent_usd >= self.limit_usd


@dataclass(frozen=True)
class MeteredClient:
    """An `LLMClient` that adds the price of each call to a budget.

    The price is known only after a call, so a run can go over its limit by one call
    for each game being played.
    """

    client: LLMClient
    budget: Budget

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
        response_schema: type[BaseModel] | None = None,
        tools: Sequence[ToolSpec] = (),
        tool_choice: ToolChoice = "auto",
    ) -> LLMResponse:
        """Pass the call on, unless the budget is spent. See `LLMClient.complete`.

        Raises:
            SpendingError: If the limit is reached, or the model's price isn't known.
        """
        if self.budget.is_spent:
            raise SpendingError(f"The limit of ${self.budget.limit_usd:.2f} is reached.")
        response = await self.client.complete(
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
            response_schema=response_schema,
            tools=tools,
            tool_choice=tool_choice,
        )
        if response.usage.cost_usd is None:
            raise SpendingError(
                f"The price of {response.model} isn't known, so the limit can't work."
            )
        self.budget.spent_usd += response.usage.cost_usd
        return response
