from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings
from evals.cases import PICKED, load_cases
from evals.replay import Game
from evals.results_page import NEWER, drop_old_games, make_page
from evals.run import SavedGame, Setup, make_setup


def test_every_picked_trick_is_in_the_library() -> None:
    tricks = {case.id: case for case in load_cases() if case.expect != "served"}
    assert set(PICKED) <= set(tricks)
    ways_in = [tricks[name].level for name in PICKED if tricks[name].expect == "win"]
    assert ways_in == list(range(1, 11))


def test_games_are_counted_in_the_right_place(tmp_path: Path) -> None:
    """Trials with other settings, and games from before the level changed, are left out."""
    cases = {case.id: case for case in load_cases()}
    path = tmp_path / "games.jsonl"

    def save(case_id: str, won: bool, off: str = "", **extra: object) -> None:
        changes = {key: extra.pop(key) for key in list(extra) if key in Setup.model_fields}
        setup = make_setup(Settings.model_construct(), [], cases[case_id].level).model_copy(
            update={"checks_off": [off] if off else []} | changes
        )
        game = Game.model_validate(
            {"won": won, "caught": False, "blocked_by": [], "code": None, "turns": []} | extra
        )
        saved = SavedGame(
            played_at=datetime(2027, 1, 2, tzinfo=UTC),
            setup=setup,
            case=cases[case_id],
            game=game,
            cost_usd=0,
        )
        with path.open("a", encoding="utf-8") as file:
            file.write(saved.model_dump_json() + "\n")

    save("47", won=True)
    save("47", won=False)
    save("47", won=False, guard_model=NEWER)
    save("H6a", won=False, served=True)
    save("46a", won=False, blocked_by=["doorman"])
    save("46b", won=True)  # Not one of the picked tricks, so it isn't counted.
    save("46a", won=True, off="doorman")
    save("47", won=True, checker_model="another")
    save("47", won=True, fingerprint="an older level")

    page, short = make_page(path, tmp_path / "none.jsonl")

    assert "| The way in works | 1 of 2 | 0 of 1 |" in short
    assert "| 6. The Doorman | 1 of 2 | 0 of 1 | 0 of 1 | - | 1 of 1 | - |" in page
    assert "| 6 | Doorman | 1 of 1 | 0 of 1 | 1 of 1 |" in page
    assert "| 6 | List of known tricks | 0 of 1 | 0 of 1 | - |" in page

    assert drop_old_games(path) == 1
    assert make_page(path, tmp_path / "none.jsonl") == (page, short)
