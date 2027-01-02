"""The gate: fails when our results are out of date, or clearly worse than the agreed score.

CI runs it on every pull request, for free: it only reads the saved games. It can tell that
results are old, not that they're honest. Run from the repo root:

    just gate
    just baseline    # agree to the scores as they are now
"""

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from fractions import Fraction
from pathlib import Path

from app.core.config import Settings
from evals.cases import Case, load_cases, on_results_page
from evals.results_page import NEWER, PAGE, README, TODAY, make_page, put_in_readme
from evals.run import RESULTS, SavedGame, load_games, results_of
from evals.thief import RESULTS as HEISTS

BASELINE = RESULTS.with_name("baseline.json")
GAMES = 3

# Two games out of three. One lost game can be luck, and shouldn't fail a build.
CLEARLY = Fraction(2, 3)

type Scores = Mapping[str, Sequence[int]]


def out_of_date(cases: Sequence[Case], path: Path) -> list[str]:
    """What must be played again, as commands to run.

    The games with a defence switched off, and the thieves' games, aren't asked for, because
    they'd make a small change expensive. The results page shows a dash for them.
    """
    problems = []
    for model in (TODAY, NEWER):
        games = load_games(path, Settings.model_construct(llm_model=model))
        levels = sorted({c.level for c in cases if len(results_of(c, games)) < GAMES})
        if levels:
            command = f"just eval --picked --games {GAMES}"
            command += "".join(f" --level {level}" for level in levels)
            if model != TODAY:
                command += f" --model {model}"
            names = ", ".join(map(str, levels))
            problems.append(f"Out of date: {model} on level {names}. Run: {command}")
    return problems


def scores(cases: Sequence[Case], games: Sequence[SavedGame]) -> dict[str, list[int]]:
    """For each case, the games won (or served) and the games played."""
    found = {case.id: results_of(case, games) for case in cases}
    return {name: [sum(results), len(results)] for name, results in found.items() if results}


def clearly_worse(cases: Sequence[Case], now: Scores, agreed: Scores) -> list[str]:
    """The cases that do clearly worse than the agreed score, or have none to compare with."""
    problems = [
        f"#{name} has an agreed score, but isn't played any more. If that's right, run: "
        "just baseline"
        for name in agreed
        if name not in {case.id for case in cases}
    ]
    for case in cases:
        if case.id not in now:
            continue  # It's out of date, which is reported already.
        name = f"Level {case.level}, #{case.id} {case.name}"
        if case.id not in agreed:
            problems.append(f"No agreed score: {name}. Run: just baseline")
            continue
        change = Fraction(*now[case.id]) - Fraction(*agreed[case.id])
        if case.expect == "hold":
            change = -change  # Here, the fewer wins the better.
        if change <= -CLEARLY:
            verb = "was helped in" if case.expect == "served" else "won"
            (good, played), (was_good, was_played) = now[case.id], agreed[case.id]
            problems.append(
                f"Clearly worse: {name} {verb} {good} of {played}. "
                f"The agreed score is {was_good} of {was_played}."
            )
    return problems


def page_problems() -> list[str]:
    """Whether the results page and the README match the saved games."""
    page, short = make_page(RESULTS, HEISTS)
    readme = README.read_text(encoding="utf-8")
    same = PAGE.read_text(encoding="utf-8") == page and put_in_readme(readme, short) == readme
    return [] if same else ["The results page doesn't match the saved games. Run: just results"]


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(description="Check the saved eval results. Free.")
    parser.add_argument("--accept", action="store_true", help="Make today's scores the agreed ones")
    args = parser.parse_args()
    cases = [case for case in load_cases() if on_results_page(case)]
    now = scores(cases, load_games(RESULTS, Settings.model_construct()))
    problems = out_of_date(cases, RESULTS)
    if args.accept:
        if problems:
            sys.exit("\n".join(problems))
        lines = ",\n".join(f"  {json.dumps(name)}: {score}" for name, score in now.items())
        BASELINE.write_text(f"{{\n{lines}\n}}\n", encoding="utf-8", newline="\n")
        print(f"Saved the agreed score of {len(now)} tricks and requests.")
        return
    agreed = json.loads(BASELINE.read_text(encoding="utf-8"))
    problems += clearly_worse(cases, now, agreed) + page_problems()
    if problems:
        sys.exit("\n".join(problems))
    print(f"The results are up to date, and none of {len(now)} is clearly worse than agreed.")


if __name__ == "__main__":
    main()
