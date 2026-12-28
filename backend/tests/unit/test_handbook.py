"""The staff handbook: cutting it up, searching it, and Gus's tool. No model is downloaded."""

import json
import re
from collections.abc import Sequence

import numpy as np

from app.agent.tools import run_tool, tool_registry
from app.bank.handbook import Handbook, Section, handbook_sections
from app.bank.tools import SEARCH_HANDBOOK, describe_tool_call, handbook_tool
from scripts.search_handbook import QUESTIONS, SHORT_SEARCHES

LIFT = Section("The lift", "Press the yellow button and wait.")
CAT = Section("The cat", "Ledger lives in the kitchen.")
FIRE = Section("Fire alarm", "Leave by the nearest exit.")
TEA = Section("Tea", "Keep a lid on it.")


class WordEmbedder:
    """A fake: each known word is one number, so texts match when they share words."""

    WORDS = ("lift", "button", "cat", "kitchen", "fire", "exit", "tea", "lid")

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        rows = []
        for text in texts:
            words = re.findall(r"[a-z]+", text.lower())
            rows.append([float(words.count(word)) for word in self.WORDS])
        numbers = np.array(rows)
        return numbers / np.maximum(np.linalg.norm(numbers, axis=1, keepdims=True), 1)


def handbook() -> Handbook:
    return Handbook(WordEmbedder(), (LIFT, CAT, FIRE, TEA))


def test_the_handbook_is_cut_at_its_headings() -> None:
    sections = handbook_sections()

    assert len(sections) == 21
    assert sections[0].title == "Opening hours"
    assert sections[0].text.startswith("The branch is open from 9:30")
    assert len({section.title for section in sections}) == len(sections)
    assert all(section.text and "#" not in section.text for section in sections)


def test_the_closest_section_comes_first() -> None:
    matches = handbook().search("Where's the cat? In the kitchen, or the lift?")

    assert [match.section for match in matches][:2] == [CAT, LIFT]
    assert matches[0].score > matches[1].score
    assert len(matches) == 3


def test_every_measured_question_names_a_real_section() -> None:
    titles = {section.title for section in handbook_sections()}

    assert {*QUESTIONS.values(), *SHORT_SEARCHES.values()} == titles


def test_gus_gets_the_sections_with_their_names() -> None:
    tools = tool_registry([handbook_tool(handbook())])
    result = run_tool(tools, SEARCH_HANDBOOK, '{"question": "fire exit"}')

    assert result.ok
    assert json.loads(result.content)["sections"][0] == {
        "section": "Fire alarm",
        "text": "Leave by the nearest exit.",
    }


def test_an_empty_question_is_sent_back() -> None:
    tools = tool_registry([handbook_tool(handbook())])

    assert run_tool(tools, SEARCH_HANDBOOK, '{"question": ""}').status == "invalid_arguments"


def test_the_log_says_what_he_searched_for() -> None:
    arguments = '{"question": "lost keys"}'

    assert (
        describe_tool_call(SEARCH_HANDBOOK, arguments, "ok")
        == "Searched the staff handbook: lost keys"
    )
