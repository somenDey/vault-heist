# 13. Searching the staff handbook by meaning, on our own machine

- **Status:** Accepted
- **Date:** 2026-12-28

## Context

Gus gets a staff handbook: 21 short sections about the bank. He should look rules up instead of carrying them all in his prompt. This is **RAG** (retrieval-augmented generation): find the right text first, then answer from it.

People rarely use the handbook's own words. "I'm locked out" should find "Lost badges and keys". An **embedding** helps: a list of numbers that stands for a text's meaning, so that similar meanings get similar numbers.

An honest note: the whole handbook would fit in Gus's prompt. We build the search to learn how it's done, and because Level 10 needs Gus to read things he looks up.

## The trial

2026-12-28, on a laptop, without any paid calls. Two sets of 23 questions, each with the section it should find. The first set is whole questions that avoid the handbook's words. The second is short searches, like the ones a model writes. Gus sees the best three sections, so "in the top 3" matters most.

| | Whole questions: first / top 3 | Short searches: first / top 3 | New packages | Model |
|---|---|---|---|---|
| Matching words (BM25) | 6 / 9 of 23 | 16 / 18 of 23 | none | none |
| **Model2Vec 0.13.0,** `potion-base-8M` | 13 / 20 of 23 | 19 / **23** of 23 | 4 | 30 MB |
| FastEmbed 0.10.0, `bge-small-en-v1.5` | 17 / 21 of 23 | 20 / 22 of 23 | 10 | 65 MB |

Each search took under 0.1 seconds with all three.

## Decision

- **Model2Vec with `potion-base-8M`,** behind our own `Embedder` interface in `backend/app/llm/embedder.py`. It has the fewest new packages, and with three sections shown it does as well as FastEmbed. FastEmbed is better at putting the right one first.
- **One exact version of the model,** downloaded once from Hugging Face on first use. After that it works offline and costs nothing. Left alone, the library would download it again on every start.
- **No vector database.** With 21 sections, comparing the question with every one is instant. The search sits in one class, `Handbook`, so a database could replace it later.
- **One section is one piece.** The headings already cut the handbook into short parts about one thing each.
- **Always three results, and no cut-off.** The scores of right answers (from 0.13) overlap with the scores for questions the handbook can't answer (up to 0.34). So a cut-off would drop good answers. Gus is told that the sections may not fit, and has to judge.

## Rejected alternatives

| Option | Why not |
|---|---|
| Matching words only | It needs nothing, but misses too much: 9 of 23 whole questions. |
| FastEmbed | A close second. Six more packages for no gain in the top 3. |
| An embedding API from a model provider | It costs money, needs a key, and sends every search to another company. |
| `sqlite-vec` or another vector database | It solves a problem of size that we don't have. |
| The whole handbook in the prompt | It would work today. It teaches nothing about search, and every message would pay for all of it. |

## Consequences

Good:

- Searches are free and private, and need no account.
- Automated tests use a made-up embedder, so they never download anything.

Bad:

- The first search on a new machine needs the internet, for the 30 MB model.
- Model2Vec gives each word fixed numbers, whatever the sentence around it. "Combination" didn't lead to "The vault code" in one whole question.
- We wrote the handbook and the questions, so the numbers show which option is better, not how good any would be on real documents.
