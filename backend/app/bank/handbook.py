"""The staff handbook, and finding the sections that answer a question.

The handbook is ``handbook.md``. Each ``##`` heading starts a section, and a section is the
piece that gets searched and shown. There are few enough to compare a question with every one,
so there's no vector database. To add one, replace what's inside `Handbook`.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from app.llm.embedder import Embedder, LocalEmbedder

HANDBOOK_FILE = Path(__file__).with_name("handbook.md")
SECTIONS_SHOWN = 3


@dataclass(frozen=True)
class Section:
    """One piece of the handbook."""

    title: str
    text: str


@dataclass(frozen=True)
class Match:
    """A section that was found, and how close its meaning is: 1 is the same."""

    section: Section
    score: float


@cache
def handbook_sections() -> tuple[Section, ...]:
    """The handbook, cut at its headings."""
    _, *pieces = HANDBOOK_FILE.read_text(encoding="utf-8").split("\n## ")
    sections = []
    for piece in pieces:
        title, text = piece.split("\n", 1)
        sections.append(Section(title.strip(), text.strip()))
    return tuple(sections)


class Handbook:
    """The handbook, ready to search."""

    def __init__(self, embedder: Embedder, sections: tuple[Section, ...] | None = None) -> None:
        self._embedder = embedder
        self._sections = handbook_sections() if sections is None else sections
        # The title goes in too: it's often the best summary of the section.
        self._embeddings = embedder.embed([f"{s.title}\n{s.text}" for s in self._sections])

    def search(self, question: str, limit: int = SECTIONS_SHOWN) -> list[Match]:
        """The sections closest in meaning to the question, best first.

        It always finds something, even when the handbook has no answer. The scores for right
        and wrong answers overlap, so no cut-off works, and whoever asked has to judge.
        """
        scores = self._embeddings @ self._embedder.embed([question])[0]
        best = scores.argsort()[::-1][:limit]
        return [Match(self._sections[i], float(scores[i])) for i in best]


@cache
def staff_handbook() -> Handbook:
    """The handbook, prepared on first use and then shared by every game."""
    return Handbook(LocalEmbedder())
