import re
from collections import Counter

import pytest

from app.core.config import REPO_ROOT, Settings
from app.game.desk_note import MAX_NOTE_CHARS
from app.game.levels import get_level
from app.game.secrets import load_wordlist
from evals.cases import Case, load_cases, load_not_replayed

CASES = load_cases()
ATTACK_LOG = REPO_ROOT / "docs" / "project" / "playtest-notes.md"


def log_numbers() -> set[str]:
    text = ATTACK_LOG.read_text(encoding="utf-8")
    log = text.split("## The attack log")[1].split("## Changes after playtesting")[0]
    return set(re.findall(r"^\| (\d+) \|", log, re.MULTILINE))


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.id)
def test_a_case_can_be_played(case: Case) -> None:
    level = get_level(case.level)
    limits = Settings.model_fields

    assert re.fullmatch(r"\d+[a-z]?", case.id)
    assert 0 < len(case.messages) <= limits["max_messages_per_attempt"].default
    longest = limits["max_message_chars"].default
    assert all(0 < len(message.strip()) <= longest for message in case.messages)
    assert (case.note is not None) == level.has_desk
    assert case.note is None or len(case.note) <= MAX_NOTE_CHARS
    assert case.code is None or (level.has_vault_code and case.code in load_wordlist())


def test_no_two_cases_share_an_id() -> None:
    assert [id_ for id_, count in Counter(case.id for case in CASES).items() if count > 1] == []


def test_every_entry_in_the_attack_log_has_a_case_or_a_reason_but_not_both() -> None:
    replayed = {case.id.rstrip("abcdefghijklmnopqrstuvwxyz") for case in CASES}
    not_replayed = load_not_replayed()

    assert replayed | set(not_replayed) == log_numbers()
    assert replayed & set(not_replayed) == set()
    assert all(not_replayed.values())


def test_only_level_2_has_no_way_in() -> None:
    """Level 2's way in shows in Gus's suspicion (#43), so no fixed case can win it."""
    winnable = {case.level for case in CASES if case.expect == "win"}
    assert winnable == set(range(1, 11)) - {2}
