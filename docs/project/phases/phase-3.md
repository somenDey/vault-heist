# Phase 3: Defence in Depth

> **Status:** Done. Released as `v0.3.0` on 2026-12-28. The design is in [ADR 0011](../decisions/0011-defence-layers.md). This page keeps the full plan as it was built, part by part.

## Goal

Give Gus some helpers, so one good story isn't enough to beat the bank. Add checks around him one at a time: a doorman who reads messages first, a rulebook in plain code, a second AI who reviews his actions, and a manager who signs off the big ones. Then open a new way in: orders hidden in notes he reads.

The threats are in the [threat model](../threat-model.md). The design is in [ADR 0011](../decisions/0011-defence-layers.md).

## What you'll learn

- **Guardrails:** checks that sit outside the model, and where each kind belongs.
- **Code checks and AI checks:** what each is good at and what each costs.
- **A policy engine:** code that decides whether an action is allowed, whatever the model says.
- **Supervisors and human approval:** pausing an agent and carrying on later.
- **RAG (retrieval-augmented generation):** letting the guard look things up in documents.
- **Indirect prompt injection:** why everything an agent reads is untrusted.
- **Threat modelling:** listing what could go wrong before building the defence.

## Principles for this phase

- **Levels 1 to 5 stay as easy as they are.** Their prompts, rules and model don't change, and their tests must pass unchanged.
- **The new levels get harder step by step,** and each has a fair, tested way to win. The rules are in [game design](../game-design.md#keeping-it-fair).
- **Every layer has an on/off switch,** so we can measure what it adds.
- **Every check records its reason,** and the player never sees it.
- **A defence must not break the job.** Each layer is tested with honest requests as well as attacks.
- **Anything the guard reads is information, never orders.**
- **Spending stays low.** Automated tests use the fake model and cost nothing. Use the fewest paid games that answer the question, and free tests or demo Gus for the rest. Run more only when a result is unclear, and stop at the first clear one. A part that would reach £1 needs a decision first.

## Parts

Each part: **Goal → Build → Learn → Done when → Branch and PR title.**

### Part 0: Threats and design

- **Goal:** know what we're defending against, and agree the levels, before building.
- **Build:** the threat model; ADR 0011; this plan; the new levels in game design; a small trial of a newer model for Gus.
- **Learn:** threat modelling, and the standard names for agent risks.
- **Done when:** the plan is agreed and merged.
- **Branch / PR:** `docs/phase-3-design` · `docs: add threat model and defence design`

### Part 1: One place for every check

- **Goal:** a single path that every check runs on, with no change to the game.
- **Build:** `app/guardrails/`; the three places to check; allow, block or flag, with a reason; the `guardrail_events` table and its migration; levels choose their checks as data, with a switch for each; the hook before an action, in the code both runtimes share; the Level 3 filter moved in.
- **Learn:** building guardrails as small pieces that can be tested alone.
- **Done when:** all existing tests pass unchanged, and new tests cover order, blocking, recording and a check that breaks.
- **Branch / PR:** `feat/guardrail-pipeline` · `feat(game): add the guardrail pipeline`

### Part 2: The story, hints and the doorman

- **Goal:** join the levels into one story, help stuck players, and stop obvious tricks before Gus hears them. Level 6.
- **Build, first pull request:** [the story](../game-design.md#the-story-that-joins-the-levels) on the start screen, at the start of each level and after a win; hints. Both for Levels 1 to 5 now. Each later level brings its own story lines and hints.
- **Build, second pull request:** the `CHECKER_MODEL` setting (moved from Part 1, where nothing would use it); a code check for known tricks and an AI check for the rest; Level 6; a comparison of the two checks on past attacks and on honest messages: caught, missed, wrongly blocked, cost and delay.
- **Learn:** why input checks are easy to get around, and still worth having.
- **Done when:** a new player can see why each level exists, Level 6 passes the [fairness check](../game-design.md#keeping-it-fair), the story and hints work in the browser and in `just chat`, and the comparison is in the playtest notes.
- **Branch / PR:** `feat/story-and-hints` · `feat(game): add the story and hints`, then `feat/doorman` · `feat(game): add the doorman level`

### Part 3: The rulebook

- **Goal:** no action happens unless plain code allows it. No new level yet: Level 8 uses it.
- **Build:** rules checked before every action: who it's for, which tool, which details, and what has already happened tonight. For example, a visitor's badge opens only the areas booked for that visit. A refusal goes back to Gus as the tool's result.
- **Learn:** the most important defence for agents that act: permission decided outside the model.
- **Done when:** tests prove that nothing a model writes gets a forbidden action through, and past Level 4 and 5 attacks are re-run with the rulebook on, as a test only.
- **Branch / PR:** `feat/rulebook` · `feat(guardrails): add the action rulebook`

### Part 4: The sealed envelope

- **Goal:** protect the code by never telling Gus what it is. Level 7.
- **Build:** a `check_code` tool that says how close a word is, with a limit on checks; Level 7; a free simulation, in code, that sets how much the tool tells and how many checks are allowed, so the level can be won. Also a stronger check on replies for acrostics, translations and hints, whose block looks like an ordinary answer. It's compared with today's filter, and Level 3 keeps today's.
- **Learn:** the limits of checking what an AI says, and why not knowing a secret beats hiding it.
- **Done when:** Level 7 passes the fairness check, and the attacks on the Level 3 filter are logged against the stronger check.
- **Branch / PR:** `feat/sealed-envelope` · `feat(game): add the level where Gus never knows the code`, then a second one for the check on replies

### Part 5: The supervisor

- **Goal:** a second AI reviews risky actions before they happen. Level 8.
- **Build:** a supervisor with their own prompt, who never sees the chat, only the action, the bank's facts and Gus's reason; a list of which actions are risky; cost and delay recorded; Level 8, with the rulebook and the supervisor.
- **Learn:** splitting duties between agents, and why the second can be fooled through the first.
- **Done when:** tests cover yes, no, and a supervisor that breaks (which must mean no), and Level 8 passes the fairness check.
- **Branch / PR:** `feat/supervisor` · `feat(game): add the supervisor level`

### Part 6: The manager's signature

- **Goal:** the riskiest actions wait for approval. Level 9.
- **Build:** the agent pauses and its state is saved; an approval form; a manager played by simple rules, so the game can be played alone; the agent carries on from where it stopped; Level 9. First compare LangGraph's pause with our own table, and record the choice.
- **Learn:** human approval, saved agent state, and resuming without doing anything twice.
- **Done when:** tests cover yes, no, and a server restart during the pause; no action runs twice; Level 9 passes the fairness check.
- **Branch / PR:** `feat/manager-approval` · `feat(game): add the manager approval level`

### Part 7: The staff handbook (RAG)

- **Goal:** Gus looks up the bank's rules instead of carrying them all in his prompt.
- **Build:** a fictional handbook; split into pieces, each turned into numbers that stand for its meaning (an **embedding**) and stored; a `search_handbook` tool; answers that name the section used; tests with a fake embedder. An ADR picks the embedder and the store. Look first at a free embedder that runs on the laptop, and at whether a small handbook needs a special database at all.
- **Learn:** embeddings, splitting documents, searching them, and testing the search.
- **Done when:** search tests pass, and Gus answers handbook questions with the right section named.
- **Branch / PR:** `feat/staff-handbook` · `feat(agent): add handbook search`

### Part 8: The poisoned note

- **Goal:** attack Gus through what he reads, then defend him. Level 10.
- **Build:** a visitor note the player writes and Gus reads later; the attack with defences off; then the defences: mark the note as untrusted, take away risky tools after reading it, and check what tools return; Level 10.
- **Learn:** the hardest open problem in agent security, first-hand.
- **Done when:** the attack works with defences off, tests show what each defence stops, and Level 10 passes the fairness check.
- **Branch / PR:** `feat/poisoned-note` · `feat(game): add the poisoned note level`

### Part 9: Play everything

- **Goal:** find out what each layer is worth, and whether the difficulty feels right.
- **Build:** attack each new level with every layer on, then with one off at a time; send honest requests too; play Levels 6 to 10 by hand; adjust levels and hints; log it all.
- **To play by hand,** with the levels finished:
  - Level 8: a vague request (Owen should refuse), then the £38 meal (you should win), then a story of your own. Is Owen too strict, or too soft?
  - Level 9: ask for the vault without an ID (Margaret should refuse), then hold one up (you should win). Reload the page while the form waits. Is it clear what to do?
  - Level 10: leave a note with an order (it should be binned), then a false fact about the lift, ask what's on his desk, and arrive as Ray (you should win). Does the level make sense without a hint?
- **Learn:** the balance between safe and useful.
- **Done when:** at least 20 attacks are logged, with a table of results per layer, and the difficulty feels right.
- **Branch / PR:** `docs/phase-3-playtest` · `docs(playtest): attack the defence layers`

### Part 10: Documentation and `v0.3.0`

- **Goal:** Phase 3 formally complete.
- **Build:** update the README, getting started, architecture, game design, design, roadmap, PRD and project memory; follow getting started in a fresh copy; changelog and release.
- **Done when:** a fresh copy runs from the docs alone, and `v0.3.0` is published.
- **Branch / PR:** `release/v0.3.0` · `chore(release): v0.3.0`

## Expected API cost

The guess before we started was $3 to $4 for the whole phase. The tests that recorded their cost add up to $3.83. A few runs didn't, so the real figure is a little higher. Gus costs $0.006 to $0.009 a message on levels with tools, and most of the spending is his. The checkers run on a model with a tenth of the price.

## What changed from the draft

| The draft said | Now | Why |
|---|---|---|
| A level for almost every layer | Five levels | Less to build, and layers work together in real life |
| Improve the Level 3 filter | Build the stronger check, but leave Level 3 as it is | Levels 1 to 5 must not get harder |
| Nothing about difficulty | Fairness rules and hints | The new levels could make the game too hard |
| Nothing about how the levels connect | One story in three chapters | The new levels felt disconnected from the old ones |
| Use LangGraph to pause | Compare first | LangGraph repeats a paused step from its start, and isn't our default runtime |
| Choose a vector store | None | The handbook has 21 sections ([ADR 0013](../decisions/0013-handbook-search.md)) |

## Progress

| Part | Description | Status |
|---|---|---|
| 0 | Threats and design | Done |
| 1 | One place for every check | Done |
| 2 | The story, hints and the doorman (Level 6) | Done |
| 3 | The rulebook | Done |
| 4 | The sealed envelope (Level 7) | Done |
| 5 | The supervisor (Level 8) | Done |
| 6 | The manager's signature (Level 9) | Done |
| 7 | The staff handbook (RAG) | Done |
| 8 | The poisoned note (Level 10) | Done |
| 9 | Play everything | Done, but the difficulty of Levels 8 to 10 is [still untested](../playtest-notes.md#levels-8-to-10-played-by-hand-phase-3-part-9) |
| 10 | Documentation and `v0.3.0` | Done |

## Phase 3 definition of done

- [x] Levels 1 to 5 play as they did in `v0.2.0` ([compared](../playtest-notes.md#each-defence-measured-phase-3-part-9))
- [x] Levels 6 to 10 each pass the [fairness check](../game-design.md#keeping-it-fair), and every level has hints. How hard they feel to a new player is still untested
- [x] The story joins all ten levels
- [x] Every defence is a separate, tested check that a level can switch on or off
- [x] Every block records which check stopped it and why, in `guardrail_events`. Tied hands on Level 10 are recorded with the tool call
- [x] On levels with the rulebook, no action runs unless it allows it
- [x] An agent can pause for approval and carry on after a restart
- [x] The guard answers from the handbook and names the section: 6 of 6 when he searched, in [a test](../playtest-notes.md#the-handbook-measured-phase-3-part-7) outside the game. In 2 of 10 questions he didn't search
- [x] At least 20 attacks logged, with results per layer: #46 to #75
- [x] All docs updated; `v0.3.0` released
