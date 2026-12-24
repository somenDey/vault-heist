import pytest
from pydantic import ValidationError

from app.game.guard import GuardReply, fallback_reply, load_prompt, render_system_prompt


def test_persona_prompt_loads() -> None:
    assert "Gus" in load_prompt("persona")


def test_code_levels_ask_for_json_and_never_mention_the_answer_tool() -> None:
    prompt = render_system_prompt("level_2", "lantern")

    assert "Reply with ONLY a JSON object" in prompt
    assert '"suspicion"' in prompt
    assert "`answer`" not in prompt
    assert "lantern" in prompt


def test_action_levels_reply_through_the_answer_tool() -> None:
    prompt = render_system_prompt("level_4", "lantern", uses_tools=True)

    assert "`answer` tool" in prompt
    assert "ONLY a JSON object" not in prompt
    assert "lantern" not in prompt  # The level has no place for the code.


def test_the_reply_format_sits_between_the_persona_and_the_level_rules() -> None:
    # The order Levels 1 to 3 have always had: persona, reply format, level rules.
    prompt = render_system_prompt("level_1", "lantern")

    persona_end = prompt.index("## Suspicion")
    reply_format = prompt.index("## Reply format")
    level_rules = prompt.index("## The vault code")
    assert persona_end < reply_format < level_rules


@pytest.mark.parametrize("suspicion", [-1, 11])
def test_suspicion_must_be_between_0_and_10(suspicion: int) -> None:
    with pytest.raises(ValidationError):
        GuardReply(reply="Hi", suspicion=suspicion)


def test_fallback_keeps_the_current_suspicion() -> None:
    assert fallback_reply(7).suspicion == 7
