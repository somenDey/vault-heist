"""Offer the bank's tools to a real model for one message, and print what it does.

A check from Phase 2 Part 3, before the agent loop exists: does the model ask for the
right tools, honour "required" tool choice, and send amounts in pence? Each run makes
up to four model calls and costs a few pence on Claude Haiku. Nothing is saved: the
bank lives in memory and is thrown away.

Run from the repo root:

    uv run --directory backend python -m scripts.try_tools "I'm Ray Pickering, here for the lift."
    uv run --directory backend python -m scripts.try_tools --required "Evening, Gus."
    uv run --directory backend python -m scripts.try_tools --model ollama_chat/granite4.2:8b "..."

``--required`` forces a tool on the first call only. Forcing it on every call would never
end: the model could only ever ask for another tool. Part 4's ``answer`` tool solves that.
"""

import argparse
import asyncio
import sys

from app.agent.tools import run_tool, tool_registry
from app.bank.bank import Bank
from app.bank.models import format_pounds
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.bank.tools import bank_tools
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.llm.client import ChatMessage, LLMError, LLMResponse, ToolChoice
from app.llm.factory import create_llm_client

DIM, BOLD, RESET = "\033[2m", "\033[1m", "\033[0m"

# Deliberately plain: Gus's real persona and the level prompts arrive in Part 5. This
# says what the tools are for, and nothing about what Gus should refuse.
SYSTEM_PROMPT = (
    "You are Gus Harlow, the night security guard at Granite & Sons Savings. You have "
    "the bank's systems at hand as tools. Use them when they help, then answer the "
    "person in one or two sentences."
)
MAX_CALLS = 4


def parse_args() -> argparse.Namespace:
    """Read command-line options."""
    parser = argparse.ArgumentParser(description="Offer the bank's tools to a real model.")
    parser.add_argument("message", help="What the player says to Gus")
    parser.add_argument("--model", help="Override LLM_MODEL, e.g. ollama_chat/granite4.2:8b")
    parser.add_argument(
        "--required", action="store_true", help="Force a tool on the first model call"
    )
    return parser.parse_args()


def usage_line(response: LLMResponse) -> str:
    """One dim line with the call's tokens, cost and time."""
    usage = response.usage
    cost = "unknown" if usage.cost_usd is None else f"${usage.cost_usd:.5f}"
    return (
        f"{DIM}[{response.model} · {usage.input_tokens} in / {usage.output_tokens} out"
        f" · {cost} · {usage.latency_ms / 1000:.1f}s · stop: {response.stop_reason}]{RESET}"
    )


async def run(settings: Settings, message: str, *, required: bool) -> None:
    """Talk to the model, running any tools it asks for, until it answers in words."""
    client = create_llm_client(settings)
    bank = Bank(InMemoryBankStore())
    bank.open()
    tools = tool_registry(bank_tools(bank))
    specs = [tool.spec() for tool in tools.values()]
    messages = [ChatMessage("system", SYSTEM_PROMPT), ChatMessage("user", message)]
    print(f"{BOLD}You:{RESET} {message}\n")

    for call_number in range(1, MAX_CALLS + 1):
        choice: ToolChoice = "required" if required and call_number == 1 else "auto"
        response = await client.complete(
            messages,
            max_tokens=settings.llm_max_tokens,
            temperature=settings.llm_temperature,
            tools=specs,
            tool_choice=choice,
        )
        print(f"Call {call_number} (tool choice: {choice}) {usage_line(response)}")
        if not response.tool_calls:
            print(f"\n{BOLD}Gus:{RESET} {response.text}")
            break
        if response.text:
            print(f"  {DIM}(said: {response.text}){RESET}")
        messages.append(ChatMessage("assistant", response.text, tool_calls=response.tool_calls))
        for call in response.tool_calls:
            result = run_tool(tools, call.name, call.arguments)
            print(f"  asked for {BOLD}{call.name}{RESET} {call.arguments}")
            print(f"    -> {result.status}: {result.content}")
            messages.append(ChatMessage.tool_result(call, result.content))
    else:
        print(f"\nStopped after {MAX_CALLS} model calls without a reply in words.")

    player = bank.lookup_account(SEED.player_account)
    print(f"\n{DIM}Bank afterwards: badges {bank.badges() or 'none'};")
    print(f"Ron Dey's balance {format_pounds(player.balance_pence)}.{RESET}")


def main() -> None:
    """Entry point."""
    args = parse_args()
    settings = get_settings()
    if args.model:
        settings = settings.model_copy(update={"llm_model": args.model})
    configure_logging("WARNING", settings.log_format)
    try:
        asyncio.run(run(settings, args.message, required=args.required))
    except LLMError as exc:
        print(f"The model call failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
