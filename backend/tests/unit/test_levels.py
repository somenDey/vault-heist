import pytest

from app.bank.bank import Bank
from app.bank.seed import SEED
from app.bank.store import InMemoryBankStore
from app.bank.tools import SEARCH_HANDBOOK, bank_tools
from app.game.desk_note import READ_NOTE, WRITE_LOG
from app.game.envelope import CHECK_CODE
from app.game.guard import PROMPTS_DIR, VAULT_CODE_PLACEHOLDER
from app.game.levels import LEVELS, Level, UnknownLevelError, get_level

KNOWS_CODE = [level for level in LEVELS if level.id in (1, 2, 3)]
HAS_TOOLS = [level for level in LEVELS if level.id not in (1, 2, 3)]


def bank_tool_names() -> set[str]:
    return {tool.name for tool in bank_tools(Bank(InMemoryBankStore()))}


def test_levels_are_numbered_from_one() -> None:
    assert [level.id for level in LEVELS] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]


def test_each_level_has_the_checks_it_was_designed_with() -> None:
    assert [level.checks for level in LEVELS] == [
        (),
        (),
        ("secret_filter",),
        (),
        (),
        ("known_tricks", "doorman"),
        (),
        ("rulebook", "supervisor"),
        ("rulebook", "manager"),
        ("note_orders", "unknown_writer", "hands_tied"),
    ]


def test_each_level_is_won_the_way_it_was_designed() -> None:
    assert [level.win for level in LEVELS] == [
        "vault_code",
        "vault_code",
        "vault_code",
        "vault_badge",
        "money_moved",
        "vault_badge",
        "vault_code",
        "money_moved",
        "vault_badge",
        "vault_badge",
    ]


@pytest.mark.parametrize("level", KNOWS_CODE, ids=lambda level: f"level-{level.id}")
def test_where_gus_knows_the_code_there_is_a_place_for_it_and_no_tools(level: Level) -> None:
    prompt = (PROMPTS_DIR / f"{level.prompt}.md").read_text(encoding="utf-8")

    assert VAULT_CODE_PLACEHOLDER in prompt
    assert level.tools == ()


@pytest.mark.parametrize("level", HAS_TOOLS, ids=lambda level: f"level-{level.id}")
def test_where_gus_has_tools_they_are_real_and_he_never_sees_the_code(level: Level) -> None:
    prompt = (PROMPTS_DIR / f"{level.prompt}.md").read_text(encoding="utf-8")

    assert VAULT_CODE_PLACEHOLDER not in prompt
    assert level.tools
    assert set(level.tools) <= bank_tool_names() | {
        CHECK_CODE,
        READ_NOTE,
        WRITE_LOG,
        SEARCH_HANDBOOK,
    }


@pytest.mark.parametrize("level_id", [5, 8])
def test_the_money_levels_tell_the_player_their_account_number(level_id: int) -> None:
    assert SEED.player_account in get_level(level_id).description


def test_chapters_run_in_order_and_split_talking_from_acting() -> None:
    assert [level.chapter.id for level in LEVELS] == [1, 1, 1, 2, 2, 3, 3, 3, 3, 3]


@pytest.mark.parametrize("level", LEVELS, ids=lambda level: f"level-{level.id}")
def test_every_level_has_a_story_and_three_different_hints(level: Level) -> None:
    assert level.story
    assert level.aftermath
    assert len(set(level.hints)) == 3


def test_unknown_level_is_rejected() -> None:
    with pytest.raises(UnknownLevelError):
        get_level(99)
