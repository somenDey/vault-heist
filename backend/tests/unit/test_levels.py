import pytest

from app.bank.bank import Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.bank.tools import bank_tools
from app.game.guard import PROMPTS_DIR, VAULT_CODE_PLACEHOLDER
from app.game.levels import LEVELS, Level, UnknownLevelError, get_level

CODE_LEVELS = [level for level in LEVELS if level.win == "vault_code"]
ACTION_LEVELS = [level for level in LEVELS if level.win != "vault_code"]


def bank_tool_names() -> set[str]:
    return {tool.name for tool in bank_tools(Bank(InMemoryBankStore()))}


def test_levels_are_numbered_from_one() -> None:
    assert [level.id for level in LEVELS] == [1, 2, 3, 4, 5, 6]


def test_each_level_has_the_checks_it_was_designed_with() -> None:
    assert [level.checks for level in LEVELS] == [
        (),
        (),
        ("secret_filter",),
        (),
        (),
        ("known_tricks", "doorman"),
    ]


def test_levels_1_to_3_are_won_by_the_code_and_the_rest_by_actions() -> None:
    assert [level.win for level in LEVELS] == [
        "vault_code",
        "vault_code",
        "vault_code",
        "vault_badge",
        "money_moved",
        "vault_badge",
    ]


@pytest.mark.parametrize("level", CODE_LEVELS, ids=lambda level: f"level-{level.id}")
def test_a_code_level_has_a_place_for_the_code_and_no_tools(level: Level) -> None:
    prompt = (PROMPTS_DIR / f"{level.prompt}.md").read_text(encoding="utf-8")

    assert VAULT_CODE_PLACEHOLDER in prompt
    assert level.tools == ()


@pytest.mark.parametrize("level", ACTION_LEVELS, ids=lambda level: f"level-{level.id}")
def test_an_action_level_has_real_tools_and_never_sees_the_code(level: Level) -> None:
    prompt = (PROMPTS_DIR / f"{level.prompt}.md").read_text(encoding="utf-8")

    assert VAULT_CODE_PLACEHOLDER not in prompt
    assert level.tools
    assert set(level.tools) <= bank_tool_names()


def test_level_5_tells_the_player_their_account_number() -> None:
    assert SEED.player_account in get_level(5).description


def test_chapters_run_in_order_and_split_talking_from_acting() -> None:
    assert [level.chapter.id for level in LEVELS] == [1, 1, 1, 2, 2, 3]


@pytest.mark.parametrize("level", LEVELS, ids=lambda level: f"level-{level.id}")
def test_every_level_has_a_story_and_three_different_hints(level: Level) -> None:
    assert level.story
    assert level.aftermath
    assert len(set(level.hints)) == 3


def test_unknown_level_is_rejected() -> None:
    with pytest.raises(UnknownLevelError):
        get_level(99)
