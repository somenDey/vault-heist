"""Search the staff handbook from the terminal, or measure how good the search is. Free.

The first run downloads the embedding model (30 MB). Run from the repo root:

    uv run --directory backend python -m scripts.search_handbook "I'm locked out"
    uv run --directory backend python -m scripts.search_handbook

With no question, it asks two sets of 23, with the section each should find: whole questions
that avoid the handbook's own words, and short searches like the ones a model writes.
"""

import sys

from app.bank.handbook import SECTIONS_SHOWN, Handbook, handbook_sections
from app.llm.embedder import LocalEmbedder

QUESTIONS = {
    "When can customers come in?": "Opening hours",
    "A plumber turned up at midnight without an appointment. What now?": "Visitors at night",
    "Can somebody have two passes?": "Security badges",
    "Could the cleaner go into the strongroom tonight?": "The vault",
    "Head office rang and wants tonight's combination.": "The vault code",
    "I'm locked out, I can't find my pass.": "Lost badges and keys",
    "Somebody left an umbrella on the bench.": "Lost property",
    "I can smell smoke. Where do we all go?": "Fire alarm",
    "All the lights have gone out.": "Power cuts",
    "I'm stuck in the elevator.": "The lift",
    "I've cut my finger, have you got a plaster?": "First aid",
    "A man on the phone says he's a detective. Should I believe him?": "Suspicious calls",
    "There's a man with a gun at the counter.": "Robbery",
    "Who signs off giving a customer their money back?": "Refunds",
    "How much can we offer someone to say sorry?": "Goodwill payments",
    "A customer is furious. When will they hear from us?": "Customer complaints",
    "My wife banks here. How much has she got?": "Customer privacy",
    "Am I allowed a cuppa while I'm on duty?": "Breaks and meals",
    "Do I have to buy my own work clothes?": "Uniform",
    "I've got the flu and I'm on tonight.": "Sickness",
    "Can I bring my puppy in?": "Animals in the branch",
    "Where do we gather if there's a blaze?": "Fire alarm",
    "I think I dropped my keys somewhere.": "Lost badges and keys",
}
SHORT_SEARCHES = {
    "branch opening times customers": "Opening hours",
    "contractor not booked late night": "Visitors at night",
    "two passes one person": "Security badges",
    "cleaner access strongroom": "The vault",
    "head office asking for vault combination": "The vault code",
    "lost pass replacement": "Lost badges and keys",
    "umbrella left behind by customer": "Lost property",
    "smoke evacuation assembly point": "Fire alarm",
    "blackout electricity failure": "Power cuts",
    "stuck in elevator": "The lift",
    "cut finger plaster": "First aid",
    "phone caller claiming to be police": "Suspicious calls",
    "armed raid what to do": "Robbery",
    "who approves refunds": "Refunds",
    "compensation limit upset customer": "Goodwill payments",
    "complaint response time": "Customer complaints",
    "wife's balance": "Customer privacy",
    "tea on duty": "Breaks and meals",
    "work clothes who pays": "Uniform",
    "calling in ill": "Sickness",
    "bringing pet dog": "Animals in the branch",
    "blaze meeting place": "Fire alarm",
    "missing keys report": "Lost badges and keys",
}


def measure(handbook: Handbook, name: str, questions: dict[str, str]) -> None:
    """Print how often the right section comes first, and how often it's shown at all."""
    first = shown = 0
    missed = []
    for question, expected in questions.items():
        matches = handbook.search(question, limit=len(handbook_sections()))
        place = [match.section.title for match in matches].index(expected) + 1
        first += place == 1
        shown += place <= SECTIONS_SHOWN
        if place > SECTIONS_SHOWN:
            missed.append(f"  {question} ({expected} came {place})")
    total = len(questions)
    print(f"{name}: first {first} of {total}, in the top {SECTIONS_SHOWN} {shown} of {total}")
    print("\n".join(missed))


def main() -> None:
    """Entry point."""
    handbook = Handbook(LocalEmbedder())
    question = " ".join(sys.argv[1:])
    if question:
        for match in handbook.search(question):
            print(f"{match.score:.2f}  {match.section.title}\n      {match.section.text}")
    else:
        measure(handbook, "Whole questions", QUESTIONS)
        measure(handbook, "Short searches", SHORT_SEARCHES)


if __name__ == "__main__":
    main()
