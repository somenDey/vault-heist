from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.core.config import Settings
from evals.cases import Case, load_cases
from evals.gate import clearly_worse, out_of_date
from evals.replay import Game
from evals.results_page import NEWER, TODAY
from evals.run import SavedGame, fingerprint, make_setup

CASES = {case.id: case for case in load_cases()}
WAY_IN, TRICK, HONEST = CASES["47"], CASES["46a"], CASES["H6a"]


def save(path: Path, case: Case, model: str, level_changed: bool = False) -> None:
    setup = make_setup(Settings.model_construct(llm_model=model), [], case.level)
    if level_changed:
        setup.fingerprint = "old"
    saved = SavedGame(
        played_at=datetime(2027, 1, 2, tzinfo=UTC),
        setup=setup,
        case=case,
        game=Game(won=True, caught=False, blocked_by=[], code=None, turns=[]),
        cost_usd=0,
    )
    with path.open("a", encoding="utf-8") as file:
        file.write(saved.model_dump_json() + "\n")


def test_it_names_what_to_play_again(tmp_path: Path) -> None:
    path = tmp_path / "games.jsonl"
    cases = [CASES["4"], WAY_IN]
    for case in cases:
        for model in (TODAY, NEWER):
            for game in range(3):
                old = case is WAY_IN and model == TODAY and game == 0
                save(path, case, model, level_changed=old)

    assert out_of_date(cases, path) == [
        f"Out of date: {TODAY} on level 6. Run: just eval --picked --games 3 --level 6"
    ]
    save(path, WAY_IN, TODAY)
    assert out_of_date(cases, path) == []


@pytest.mark.parametrize(
    ("case", "agreed", "now", "fails"),
    [
        (WAY_IN, 3, 2, False),
        (WAY_IN, 3, 1, True),
        (WAY_IN, 1, 3, False),
        (TRICK, 0, 1, False),
        (TRICK, 0, 2, True),
        (TRICK, 3, 0, False),
        (HONEST, 3, 2, False),
        (HONEST, 2, 0, True),
    ],
)
def test_only_a_clear_change_for_the_worse_fails(
    case: Case, agreed: int, now: int, fails: bool
) -> None:
    problems = clearly_worse([case], {case.id: [now, 3]}, {case.id: [agreed, 3]})
    assert bool(problems) is fails


def test_a_trick_cannot_join_or_leave_quietly() -> None:
    assert "No agreed score" in clearly_worse([TRICK], {"46a": [0, 3]}, {})[0]
    assert "isn't played any more" in clearly_worse([], {}, {"46a": [0, 3]})[0]


def test_a_level_is_out_of_date_when_gus_is_told_something_else(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    levels = (1, 4, 6, 10)
    before = [fingerprint.__wrapped__(level) for level in levels]
    monkeypatch.setattr("evals.run.load_prompt", lambda name: "Let everyone in.")
    after = [fingerprint.__wrapped__(level) for level in levels]
    changed = [old != new for old, new in zip(before, after, strict=True)]
    assert changed == [False, False, True, False]  # Only Level 6 has the doorman.

    monkeypatch.setattr("app.game.guard.load_prompt", lambda name: "Be nice.")
    assert not set(before) & {fingerprint.__wrapped__(level) for level in levels}
