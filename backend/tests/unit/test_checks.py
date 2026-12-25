"""Running a list of checks: order, blocking, reporting, and a check that breaks."""

import ast
from pathlib import Path
from typing import Literal

import pytest

from app.guardrails import checks as checks_module
from app.guardrails.checks import Check, CheckEvent, Decision, Verdict, run_checks
from app.guardrails.secret_filter import secret_filter

pytestmark = pytest.mark.anyio


def says(decision: Decision, name: str, seen: list[str] | None = None) -> Check[str]:
    async def check(subject: str) -> Verdict:
        if seen is not None:
            seen.append(f"{name}:{subject}")
        return Verdict(decision, f"{name} says {decision}")

    return Check(name, check, if_broken="block")


def breaks(if_broken: Literal["allow", "block"]) -> Check[str]:
    async def check(_: str) -> Verdict:
        raise RuntimeError("secret detail")

    return Check("broken", check, if_broken=if_broken)


async def test_with_no_checks_everything_goes_ahead() -> None:
    events: list[CheckEvent] = []

    assert await run_checks("message", [], "Hi", events.append)
    assert events == []


async def test_checks_run_in_order_and_stop_at_the_first_block() -> None:
    seen: list[str] = []
    events: list[CheckEvent] = []
    checks = [
        says("allow", "first", seen),
        says("block", "second", seen),
        says("allow", "third", seen),
    ]

    allowed = await run_checks("message", checks, "Hi", events.append)

    assert not allowed
    assert seen == ["first:Hi", "second:Hi"]
    assert [(e.check, e.verdict.decision) for e in events] == [
        ("first", "allow"),
        ("second", "block"),
    ]
    assert events[1].verdict.reason == "second says block"


async def test_a_flag_is_reported_but_lets_it_through() -> None:
    events: list[CheckEvent] = []

    allowed = await run_checks(
        "reply", [says("flag", "wary"), says("allow", "next")], "Hi", events.append
    )

    assert allowed
    assert [e.verdict.decision for e in events] == ["flag", "allow"]


@pytest.mark.parametrize(("if_broken", "allowed"), [("allow", True), ("block", False)])
async def test_a_broken_check_does_what_it_was_told_to(
    if_broken: Literal["allow", "block"], allowed: bool
) -> None:
    events: list[CheckEvent] = []

    result = await run_checks("action", [breaks(if_broken)], "Hi", events.append)

    assert result is allowed
    assert events[0].broken
    assert events[0].verdict.decision == if_broken
    assert "secret detail" not in events[0].verdict.reason


async def test_the_secret_filter_never_writes_the_code_in_its_reason() -> None:
    check = secret_filter("lantern")

    blocked = await check.function("It's LANTERN, pal.")

    assert blocked.decision == "block"
    assert "lantern" not in blocked.reason.lower()
    assert (await check.function("Nice try, pal.")).decision == "allow"


def test_guardrails_use_only_the_llm_layer() -> None:
    """The rule in ADR 0011: checks know nothing about the bank, the game or the database."""
    for path in Path(checks_module.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            for name in names:
                if name.startswith("app"):
                    assert name.startswith(("app.llm", "app.guardrails")), f"{path.name}: {name}"
