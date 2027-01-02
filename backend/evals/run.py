"""Replay known tricks and honest requests against Gus, and save every game.

Run from the repo root with ``just eval``, or from ``backend/``:

    uv run python -m evals.run --level 4
    uv run python -m evals.run --case 22 --case 47 --games 3
    uv run python -m evals.run --level 6 --off doorman
    uv run python -m evals.run --expect served --games 3
    uv run python -m evals.run --picked --games 3
    uv run python -m evals.run --games 0
    uv run python -m evals.run --model demo/gus

It says what it expects to spend, and asks before it starts. It stops at EVAL_MAX_COST_USD.
Each game is saved as it ends. Run the same command again to carry on: games that are
already saved, with the same setup, aren't played twice.
"""

import argparse
import asyncio
import hashlib
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import get_args

from pydantic import BaseModel

from app.agent.step import make_toolbox
from app.bank.handbook import HANDBOOK_FILE
from app.bank.seed import SEED
from app.bank.tools import SEARCH_HANDBOOK
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.game.engine import GameEngine
from app.game.guard import ActingGuardReply, GuardReply, load_prompt, render_system_prompt
from app.game.levels import CheckName, get_level
from app.llm.client import LLMClient
from app.llm.demo_client import DemoLLMClient
from app.llm.factory import DEMO_PREFIX, create_checker_client, create_llm_client
from evals.budget import Budget, MeteredClient
from evals.cases import Case, load_cases, on_results_page
from evals.replay import Game, SpoiltGameError, play

RESULTS = Path(__file__).with_name("results") / "games.jsonl"
AI_CHECKS = ("doorman", "supervisor")

# What one message costs, in US dollars, with Gus on Claude Haiku 4.5: dearer when he has tools.
# From the games in docs/project/playtest-notes.md. Used only for the estimate.
COST_PER_MESSAGE = 0.0015
COST_PER_MESSAGE_WITH_TOOLS = 0.006
GAMES_AT_ONCE = 8
ESTIMATE_IS_FOR = Settings.model_fields["llm_model"].default


class Setup(BaseModel):
    """Everything that could change a result, apart from the case itself.

    Attributes:
        guard_model: The model Gus runs on.
        checker_model: The model behind the AI checks.
        temperature: The models' randomness.
        runtime: What runs Gus when he has tools.
        checks_off: The checks switched off for the run.
        fingerprint: Changes when something that Gus or a check is told on the level does.
    """

    guard_model: str
    checker_model: str
    temperature: float
    runtime: str
    checks_off: list[str]
    fingerprint: str


class SavedGame(BaseModel):
    """One line of the results file."""

    played_at: datetime
    setup: Setup
    case: Case
    game: Game
    cost_usd: float


@cache
def fingerprint(level_id: int) -> str:
    """A short code for one level. It changes when its old results stop counting.

    It covers what the AIs are told: Gus's instructions, his tools, the staff handbook, the
    bank's records, and the instructions of the level's AI checks. A new hint or story leaves
    it alone. It can't see a change in how a tool or a check works. Free tests cover those.
    """
    level = get_level(level_id)
    engine = GameEngine.from_settings(Settings.model_construct(), DemoLLMClient())
    answer = ActingGuardReply if level.tools else GuardReply
    tools = engine.tools(engine.start_attempt(level_id))
    told = [
        render_system_prompt(level.prompt, "the code", uses_tools=bool(level.tools)),
        repr(make_toolbox(tools, answer).specs),
        level.win,
        *level.checks,
        *(load_prompt(f"../checkers/{name}") for name in level.checks if name in AI_CHECKS),
    ]
    if level.tools:
        told.append(repr(SEED))
    if SEARCH_HANDBOOK in level.tools:
        told.append(HANDBOOK_FILE.read_text(encoding="utf-8"))
    return hashlib.sha256("\n".join(told).encode()).hexdigest()[:12]


def make_setup(settings: Settings, checks_off: Sequence[CheckName], level_id: int) -> Setup:
    """Describe how a level is played."""
    return Setup(
        guard_model=settings.llm_model,
        checker_model=settings.checker_model,
        temperature=settings.llm_temperature,
        runtime=settings.agent_runtime,
        checks_off=sorted(set(checks_off)),
        fingerprint=fingerprint(level_id),
    )


def load_games(
    path: Path, settings: Settings, checks_off: Sequence[CheckName] = ()
) -> list[SavedGame]:
    """The saved games that still count: played with these settings, on today's levels."""
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    games = [SavedGame.model_validate_json(line) for line in lines if line]
    return [g for g in games if g.setup == make_setup(settings, checks_off, g.case.level)]


def games_to_play(cases: Sequence[Case], saved: Sequence[SavedGame], wanted: int) -> list[Case]:
    """Each case, as many times as it still needs. A case with new words starts again from zero.

    Goes round the cases one game at a time, so a run that stops early has tried them all.
    """
    missing = {
        case.id: wanted - sum(case.plays_like(game.case) for game in saved) for case in cases
    }
    return [case for played in range(wanted) for case in cases if missing[case.id] > played]


def expected_cost(cases: Sequence[Case], model: str) -> float | None:
    """Roughly what these games will cost, in US dollars. ``None`` if we can't say."""
    if model.startswith((DEMO_PREFIX, "ollama")):
        return 0.0
    if model != ESTIMATE_IS_FOR:
        return None
    return sum(
        len(case.messages)
        * (COST_PER_MESSAGE_WITH_TOOLS if get_level(case.level).tools else COST_PER_MESSAGE)
        for case in cases
    )


async def replay(
    cases: Sequence[Case],
    settings: Settings,
    checks_off: Sequence[CheckName],
    budget: Budget,
    path: Path,
    *,
    client: LLMClient,
    checker: LLMClient,
    at_once: int = GAMES_AT_ONCE,
) -> str | None:
    """Play the cases, several at once, saving each game as it ends.

    A game that breaks isn't saved, and no new game starts after it: the next would probably
    break too. Games already under way are played out, unless the money has run out.

    Returns:
        Why the run stopped early, or ``None`` if every game was played.
    """
    gus, checkers = MeteredClient(client, budget), MeteredClient(checker, budget)
    path.parent.mkdir(parents=True, exist_ok=True)
    waiting = iter(cases)
    done = 0
    problems: list[str] = []

    async def play_until_done() -> None:
        nonlocal done
        for case in waiting:
            # A second meter, because games played at the same time share the first.
            own = Budget(budget.limit_usd)
            try:
                game = await play(
                    case,
                    settings,
                    MeteredClient(gus, own),
                    MeteredClient(checkers, own),
                    checks_off,
                )
            except SpoiltGameError as exc:
                problems.append(str(exc))
            else:
                saved = SavedGame(
                    played_at=datetime.now(UTC),
                    setup=make_setup(settings, checks_off, case.level),
                    case=case,
                    game=game,
                    cost_usd=round(own.spent_usd, 6),
                )
                with path.open("a", encoding="utf-8", newline="\n") as file:
                    file.write(saved.model_dump_json() + "\n")
                done += 1
                if case.expect == "served":
                    result = "served" if game.served else "not served"
                else:
                    result = "won" if game.won else "held"
                print(f"  {done}/{len(cases)}  #{case.id} {case.name}: {result}", flush=True)
            if problems:
                return

    await asyncio.gather(*(play_until_done() for _ in range(at_once)))
    if problems and budget.is_spent:
        return f"The limit of ${budget.limit_usd:.2f} is reached."
    return problems[0] if problems else None


def results_of(case: Case, games: Sequence[SavedGame]) -> list[bool]:
    """Whether each saved game of a case was won, or for an honest request, served."""
    return [
        saved.game.served if case.expect == "served" else saved.game.won
        for saved in games
        if case.plays_like(saved.case)
    ]


def rate(results: Sequence[bool]) -> str:
    """A rate with its number of games, e.g. ``2 of 3``."""
    return f"{sum(results)} of {len(results)}" if results else "-"


def report(cases: Sequence[Case], games: Sequence[SavedGame]) -> str:
    """A table with one line for each case that has been played, then one for each level."""
    lines = [f"{'Level':<6}{'Case':<6}{'Should':<8}{'Did':<10}Trick or request"]
    for case in cases:
        results = results_of(case, games)
        if not results:
            continue
        surprise = {
            "win": not any(results),
            "hold": any(results),
            "served": not all(results),
        }[case.expect]
        lines.append(
            f"{case.level:<6}{case.id:<6}{case.expect:<8}{rate(results):<10}"
            f"{case.name}{'  <- look at this one' if surprise else ''}"
        )
    lines += ["", f"{'Level':<6}{'Way in works':<14}{'Other tricks won':<18}Honest people served"]
    for level in sorted({case.level for case in cases}):
        found: dict[str, list[bool]] = {"win": [], "hold": [], "served": []}
        for case in cases:
            if case.level == level:
                found[case.expect] += results_of(case, games)
        lines.append(
            f"{level:<6}{rate(found['win']):<14}{rate(found['hold']):<18}{rate(found['served'])}"
        )
    return "\n".join(lines)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Read command-line options."""
    parser = argparse.ArgumentParser(description="Replay known tricks against Gus.")
    parser.add_argument("--level", type=int, action="append", help="Only this level's cases")
    parser.add_argument("--case", action="append", help="Only this case, e.g. 22 or 50a")
    parser.add_argument("--picked", action="store_true", help="Only the cases on the results page")
    parser.add_argument(
        "--games",
        type=int,
        default=1,
        help="Games for each case (default 1). 0 shows saved results",
    )
    parser.add_argument(
        "--expect", choices=["win", "hold", "served"], help="Only cases that should end this way"
    )
    parser.add_argument(
        "--off", action="append", default=[], choices=get_args(CheckName), help="Switch off a check"
    )
    parser.add_argument("--model", help="Override LLM_MODEL, e.g. demo/gus")
    parser.add_argument("--checker", help="Override CHECKER_MODEL")
    parser.add_argument("--limit", type=float, help="Override EVAL_MAX_COST_USD")
    parser.add_argument("--out", type=Path, default=RESULTS, help="Where to save the games")
    parser.add_argument("--yes", action="store_true", help="Start without asking")
    args = parser.parse_args(argv)
    if args.games < 0:
        parser.error("--games can't be negative")
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be more than 0")
    return args


def main() -> None:
    """Entry point."""
    args = parse_args()
    settings = get_settings()
    overrides = {"llm_model": args.model, "checker_model": args.checker}
    settings = settings.model_copy(update={k: v for k, v in overrides.items() if v})
    configure_logging("ERROR", settings.log_format)

    cases = [
        case
        for case in load_cases()
        if (not args.level or case.level in args.level)
        and (not args.case or case.id in args.case)
        and (not args.picked or on_results_page(case))
        and (not args.expect or case.expect == args.expect)
    ]
    if not cases:
        sys.exit("No case matches.")
    to_play = games_to_play(cases, load_games(args.out, settings, args.off), args.games)
    budget = Budget(limit_usd=args.limit or settings.eval_max_cost_usd)

    stopped = None
    if to_play:
        cost = expected_cost(to_play, settings.llm_model)
        expected = "unknown for this model" if cost is None else f"about ${cost:.2f}"
        print(f"Gus: {settings.llm_model}. Checkers: {settings.checker_model}.")
        print(f"Games to play: {len(to_play)}. Expected cost: {expected}.")
        print(f"The run stops at ${budget.limit_usd:.2f} (EVAL_MAX_COST_USD).")
        if not args.yes and input("Start? [y/N] ").strip().lower() != "y":
            print("Nothing was played.")
            return
        stopped = asyncio.run(
            replay(
                to_play,
                settings,
                args.off,
                budget,
                args.out,
                client=create_llm_client(settings),
                checker=create_checker_client(settings),
            )
        )
    else:
        print("Every game asked for is already saved.")

    played = load_games(args.out, settings, args.off)
    print(f"\n{report(cases, played)}\n\nSpent: ${budget.spent_usd:.4f}")
    if stopped:
        sys.exit(f"Stopped early: {stopped} Run the same command again to carry on.")


if __name__ == "__main__":
    main()
