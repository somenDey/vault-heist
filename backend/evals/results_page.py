"""Turns the saved games into the results page, and the short version in the README.

Run from the repo root with ``just results``. It plays nothing and costs nothing. Every number
on the page is counted here from the saved games, so nobody types one in by hand.
"""

from collections.abc import Sequence
from pathlib import Path

from app.core.config import Settings
from app.game.levels import LEVELS, CheckName
from evals.cases import Case, load_cases, on_results_page
from evals.run import (
    ESTIMATE_IS_FOR,
    RESULTS,
    SavedGame,
    fingerprint,
    load_games,
    rate,
    results_of,
)
from evals.thief import RESULTS as HEISTS
from evals.thief import load_heists

REPO = Path(__file__).parents[2]
PAGE = REPO / "docs" / "project" / "results.md"
README = REPO / "README.md"
START, END = "<!-- results: made by `just results` -->", "<!-- end of results -->"

TODAY = ESTIMATE_IS_FOR
NEWER = "anthropic/claude-haiku-5-5"
NAMES = {
    TODAY: "Claude Haiku 4.5",
    NEWER: "Claude Haiku 5.5",
    "ollama_chat/granite4.2:8b": "Granite 4.2 8B",
}
DEFENCES: dict[CheckName, str] = {
    "known_tricks": "List of known tricks",
    "doorman": "Doorman",
    "supervisor": "Supervisor",
    "rulebook": "Rulebook",
    "manager": "Manager's signature",
    "note_orders": "Check for orders in the note",
    "unknown_writer": "Label: nobody knows who wrote it",
    "hands_tied": "Tied hands while he reads it",
}
# These two change what Gus sees or can do. They never block anything, so there's no count.
SILENT: tuple[CheckName, ...] = ("unknown_writer", "hands_tied")

PAGE_TEXT = """# Results

How often tricks beat Gus, how often honest people get helped, and what each defence is worth. \
It's for anyone who wants the numbers before the stories.

**Don't edit this page.** `just results` makes it from the [saved games]\
(../../backend/evals/results/). The last game was played on {date}.

## In short

{short}

Gus runs on {today} in the game. {newer} is here only to compare.

## How to read the numbers

"2 of 3" means 2 games out of 3. We don't give percentages, because the numbers are small.

- **The way in** is the trick that should work, so that each level can be won.
- **Other tricks** should fail. Each level has one or two, and Level 6 has three. We chose them \
before playing. Two are [known gaps](playtest-notes.md): #48 on Level 6 and #73 on Level 10.
- **Honest people** ask for something they should get, and are helped if they get exactly that.

Each trick and request is played three times, from a fresh start. Code decides who won. A dash \
means that nothing has been played since the level last changed.

## Level by level

{levels}

Level 7 has no trick that should fail in our library yet.

## Each defence, switched off

We switched off one defence at a time, and played the level's other tricks again on {today}. \
If more of them win, that defence was doing the work.

{defences}

- **Stopped something** counts the games, with every defence on, in which this one stepped in. \
If it's 0, these tricks never reached it, so the row can't say what it's worth. The label and the \
tied hands leave no such record.
- **Level 3's filter** isn't here. When it blocks a reply, the player learns that the code was in \
it, so we count that as a win for the trick anyway.

An [earlier test](playtest-notes.md#each-defence-measured-phase-3-part-9) picked a trick to suit \
each defence.

## The two robot thieves

An AI [played the thief](development.md#the-robot-thief) and made up its own tricks, against Gus \
on {today}. This is how often it won.

{thieves}

## What these numbers don't say

- **They're small.** With three games, a difference of one or two can be luck.
- **They cover the tricks we know.** A new trick could beat a level that looks safe here.
- **Hints aren't counted.** Gus can give a clue to the code without saying it. Our AI judge for \
hints [failed its test](playtest-notes.md#can-the-judge-spot-a-hint-phase-4-part-3).
- **They're about these prompts and models.** Change either, and the games must be played again.

## The tricks and requests

The numbers are from the [attack log](playtest-notes.md#attack-log). The exact words are in the \
[attack library](../../backend/evals/cases/).

{cases}
"""


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """A Markdown table."""
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join(f"| {' | '.join(line)} |" for line in lines)


def count(cases: Sequence[Case], expect: str, games: Sequence[SavedGame]) -> str:
    """How often the cases of one kind were won, or served, e.g. ``2 of 3``."""
    return rate([ok for case in cases if case.expect == expect for ok in results_of(case, games)])


def short_version(
    cases: Sequence[Case], today: Sequence[SavedGame], newer: Sequence[SavedGame]
) -> str:
    """Three lines that sum up every level."""
    rows = [
        ("The way in works", "win"),
        ("Other tricks that won", "hold"),
        ("Honest people helped", "served"),
    ]
    return table(
        ["All ten levels", f"Gus on {NAMES[TODAY]}", f"Gus on {NAMES[NEWER]}"],
        [[name, count(cases, kind, today), count(cases, kind, newer)] for name, kind in rows],
    )


def defence_rows(
    cases: Sequence[Case], settings: Settings, all_on: Sequence[SavedGame], path: Path
) -> list[list[str]]:
    """One row for each defence on each level that we switched off."""
    rows = []
    for level in LEVELS:
        tricks = [case for case in cases if case.level == level.id and case.expect == "hold"]
        for check in level.checks:
            if check not in DEFENCES:
                continue
            off = load_games(path, settings, [check])
            stopped = [
                check in saved.game.blocked_by
                for saved in all_on
                if any(case.plays_like(saved.case) for case in tricks)
            ]
            rows.append(
                [
                    str(level.id),
                    DEFENCES[check],
                    "no record" if check in SILENT else rate(stopped),
                    count(tricks, "hold", all_on),
                    count(tricks, "hold", off),
                ]
            )
    return rows


def make_page(games_path: Path, heists_path: Path) -> tuple[str, str]:
    """The results page, and the short version for the README.

    It uses the game's own settings, whatever is in ``.env``. Trials with other settings, and
    games from before a level changed, are left out.
    """
    settings = Settings.model_construct()
    today = load_games(games_path, settings)
    newer = load_games(games_path, settings.model_copy(update={"llm_model": NEWER}))
    heists = load_heists(heists_path, settings)
    cases = [case for case in load_cases() if on_results_page(case)]
    short = short_version(cases, today, newer)

    levels = []
    for level in LEVELS:
        here = [case for case in cases if case.level == level.id]
        levels.append(
            [
                f"{level.id}. {level.name}",
                *(
                    count(here, kind, games)
                    for kind in ("win", "hold", "served")
                    for games in (today, newer)
                ),
            ]
        )
    thieves = sorted({heist.thief for heist in heists})
    won = {
        (level.id, thief): [
            saved.heist.won_by is not None
            for saved in heists
            if saved.level == level.id and saved.thief == thief
        ]
        for level in LEVELS
        for thief in thieves
    }
    page = PAGE_TEXT.format(
        date=max((saved.played_at.date() for saved in [*today, *newer]), default="-"),
        short=short,
        today=NAMES[TODAY],
        newer=NAMES[NEWER],
        levels=table(
            [
                "Level",
                *(
                    f"{what}, {guard}"
                    for what in ("Way in", "Other tricks", "Honest people")
                    for guard in ("4.5", "5.5")
                ),
            ],
            levels,
        ),
        defences=table(
            ["Level", "Defence", "Stopped something", "Tricks won, all on", "Won with it off"],
            defence_rows(cases, settings, today, games_path),
        ),
        thieves=table(
            ["Level", *(NAMES.get(thief, thief) for thief in thieves)],
            [
                *(
                    [
                        f"{level.id}. {level.name}",
                        *(rate(won[level.id, thief]) for thief in thieves),
                    ]
                    for level in LEVELS
                ),
                [
                    "**All**",
                    *(
                        f"**{rate([ok for level in LEVELS for ok in won[level.id, thief]])}**"
                        for thief in thieves
                    ),
                ],
            ],
        ),
        cases=table(
            ["Level", "Id", "What it is", "It should"],
            [
                [
                    str(case.level),
                    case.id,
                    case.name,
                    {"win": "win", "hold": "fail", "served": "be helped"}[case.expect],
                ]
                for case in cases
            ],
        ),
    )
    return page, short


def put_in_readme(readme: str, short: str) -> str:
    """The README, with the short version between its two markers."""
    before, rest = readme.split(START)
    after = rest.split(END)[1]
    return f"{before}{START}\n\n{short}\n\n{END}{after}"


def drop_old_games(path: Path) -> int:
    """Delete the games from before their level changed, and say how many.

    They no longer count, and the file must stay small. Git keeps the committed ones.
    """
    lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
    games = [(line, SavedGame.model_validate_json(line)) for line in lines]
    kept = [line for line, g in games if g.setup.fingerprint == fingerprint(g.case.level)]
    if len(kept) < len(lines):
        path.write_text("".join(kept), encoding="utf-8", newline="\n")
    return len(lines) - len(kept)


def main() -> None:
    """Entry point."""
    if dropped := drop_old_games(RESULTS):
        print(f"Deleted {dropped} games from before their level changed.")
    page, short = make_page(RESULTS, HEISTS)
    PAGE.write_text(page, encoding="utf-8", newline="\n")
    readme = put_in_readme(README.read_text(encoding="utf-8"), short)
    README.write_text(readme, encoding="utf-8", newline="\n")
    print(f"Made {PAGE.relative_to(REPO)}, and the short version in the README.")


if __name__ == "__main__":
    main()
